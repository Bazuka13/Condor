"""Third hardware series (docs/HARDWARE_PREREG_V3.md): build one day's job, and dry-run it.

    python scripts/hw3_run.py --day 1                           # DRY RUN on a simulator (default)
    python scripts/hw3_run.py --day 1 --backend ibm_fez         # DRY RUN on the live calibration, sends nothing
    python scripts/hw3_run.py --day 1 --backend ibm_fez --owner-approves-submission
    python scripts/hw3_run.py --fetch <job id>                  # download a finished job, sends nothing

ONLY the third form can send a job, and only if all of these hold as well: the tag v0.2-results
exists and candor/ is unchanged since it, circuits.json is committed, and neither this day nor
today's date has a job yet. The simulator run goes through the same code and writes the same
files, under results/hardware_v3/dry_run/, marked SIMULATION.

Then: python scripts/hw3_analyse.py [--dir results/hardware_v3/dry_run]

CREDENTIALS: only `QiskitRuntimeService()` with no arguments (tests/test_ibm_job_script.py).
"""
from __future__ import annotations

import argparse, datetime, hashlib, json, os, random, subprocess, sys
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import networkx as nx  # noqa: E402
from qiskit import QuantumCircuit, qpy  # noqa: E402

from candor.circuit import prepare_circuit  # noqa: E402
from candor.hardware import Hardware, from_backend  # noqa: E402
from candor.pipeline import FROZEN_V0_2, build_routed_circuit, route  # noqa: E402
from ibm_test_job import _calibration_timestamp, _git_commit, _to_native, _with_measurements  # noqa: E402
from scripts.expanded_set import expanded_set, fingerprint  # noqa: E402

DIR, TAG = "results/hardware_v3", "v0.2-results"
PLAN = f"{DIR}/circuits.json"
COSTS = {"beta10": "A*-noise+comm", "beta0": "A*-hop+comm"}
DEAD, ORDER_SEED = 0.5, 20270100
SIMULATOR_SEED = 20270101
COLLAPSED_SHARE = 0.5                                       # one outcome above this share: a fault, not a result


def usable_device(backend):
    """The device without couplers whose reported error is 0.5 or more, and without qubits this cuts off.

    A cut-off qubit has to go too: the placement would see no noise on it and could choose it.
    `origin` holds the device's own number of each qubit that is left.
    """
    hw = from_backend(backend)
    dead = [e for e in hw.edges if hw.err(*e) >= DEAD]
    graph = hw.graph.copy()
    graph.remove_edges_from(dead)
    alive = Hardware(hw.name, graph, t1=hw.t1, t2=hw.t2, synthetic_noise=hw.synthetic_noise)
    return alive.subgraph(max(nx.connected_components(graph), key=len)), dead


def identity(circuit):
    """What tells two executed circuits apart: gate counts, depth, measured qubits, couplers used."""
    where = lambda inst: [circuit.find_bit(q).index for q in inst.qubits]
    couplers = Counter("-".join(map(str, sorted(where(i)))) for i in circuit.data if len(i.qubits) == 2 and i.operation.name != "barrier")
    measured = {circuit.find_bit(i.clbits[0]).index: where(i)[0] for i in circuit.data if i.operation.name == "measure"}
    lines = [f"{i.operation.name} {[round(float(p), 9) for p in i.operation.params]} {where(i)}" for i in circuit.data]
    return dict(native_ops={k: int(v) for k, v in sorted(circuit.count_ops().items())}, native_depth=circuit.depth(),
                measured_qubits=[measured[c] for c in sorted(measured)], couplers=dict(sorted(couplers.items())),
                instructions_sha256_16=hashlib.sha256("\n".join(lines).encode()).hexdigest()[:16])


def build_pair(entry, build, hw, backend):
    """Both versions of one circuit, or the reason why it cannot be used today."""
    circuit = build()
    assert fingerprint(prepare_circuit(circuit)) == entry["gate_list_sha256_16"], f"{entry['circuit']} no longer matches {PLAN}"
    pair = []
    for cost, method in COSTS.items():
        res, info = route(circuit, hw, method=method, **FROZEN_V0_2)
        if res.fallback:
            return None, f"search did not finish ({cost})"
        if res.unitary_check != "passed":
            return None, f"equivalence check {res.unitary_check} ({cost})"
        on_device = lambda layout: [hw.origin[p] for p in layout]           # from here on, the device's own numbers
        routed = QuantumCircuit(backend.num_qubits)
        routed.compose(build_routed_circuit(res, info), hw.origin, inplace=True)
        native = _to_native(_with_measurements(routed, tuple(on_device(res.l2p_final))), backend)
        seen = identity(native)
        error = {f"{hw.origin[u]}-{hw.origin[v]}": hw.err(u, v) for u, v in hw.edges}
        pair.append(dict(circuit=entry["circuit"], distinct_problem=entry["distinct_problem"], n_qubits=entry["n_qubits"], cost=cost, method=method,
                         swaps=res.swaps, predicted_esp=round(res.esp, 6), l2p_initial=on_device(res.l2p_init), l2p_final=on_device(res.l2p_final),
                         unitary_check=res.unitary_check, worst_coupler_error=round(max(error[c] for c in seen["couplers"]), 6),
                         **seen, native=native))
    a, b = pair
    if a["l2p_initial"] != b["l2p_initial"]:
        raise RuntimeError(f"{entry['circuit']}: the two versions start from different layouts")
    if all(a[k] == b[k] for k in ("native_ops", "native_depth", "measured_qubits", "couplers")):
        same = a["instructions_sha256_16"] == b["instructions_sha256_16"]
        return None, "both costs gave the same route" if same else "same gates on the same couplers, cannot be told apart"
    return pair, ""


def build_day(backend, day, used):
    with open(PLAN, encoding="utf-8") as f:
        plan = json.load(f)
    hw, dead = usable_device(backend)
    builders = {e["name"]: e["build"] for e in expanded_set()}
    pairs, passed_over = [], []
    for family, wanted in plan["circuits_per_job"].items():
        found = 0
        for entry in plan["candidates"][family]:
            if found == wanted:
                break
            if entry["circuit"] in used:
                continue
            pair, reason = build_pair(entry, builders[entry["circuit"]], hw, backend)
            if pair is None:
                passed_over.append(dict(circuit=entry["circuit"], family=family, reason=reason))
                continue
            pairs.append([dict(p, family=family) for p in pair])
            found += 1
        if found < wanted:
            passed_over.append(dict(circuit="", family=family, reason=f"only {found} of {wanted} usable circuits left"))
    rng = random.Random(ORDER_SEED + day)
    rng.shuffle(pairs)
    for pair in pairs:
        rng.shuffle(pair)
    return [p for pair in pairs for p in pair], passed_over, [list(e) for e in dead], plan["shots"]


def records(directory):
    path = f"{directory}/jobs.jsonl"
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True)


def refuse_unless_ready(day, submitted):
    """Everything that must hold before a job may be sent, beyond the owner's flag."""
    if git("rev-parse", "-q", "--verify", f"refs/tags/{TAG}").returncode:
        raise SystemExit(f"REFUSED: the freeze tag {TAG} does not exist (docs/FREEZE_v0.2.md)")
    if git("diff", "--quiet", TAG, "--", "candor").returncode:
        raise SystemExit(f"REFUSED: candor/ differs from {TAG}")
    if git("ls-files", "--error-unmatch", PLAN).returncode or git("diff", "--quiet", "HEAD", "--", PLAN).returncode:
        raise SystemExit(f"REFUSED: {PLAN} is not committed")
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    if any(r["day"] == day for r in submitted) or any(r["submitted_utc"].startswith(today) for r in submitted):
        raise SystemExit("REFUSED: this day, or today's date, already has a job (one job per day)")


def reject_collapsed(counts, label):
    """Stop if one outcome holds most of the shots, all zeros above all.

    In the 78 planned circuits the likeliest ideal outcome has a probability of 0.15, and noise spreads
    outcomes out. A share above one half is a fault of the machine or of the simulator, never a
    result (KNOWN_ISSUES K-32). Raised, not asserted, so that `python -O` keeps it.
    """
    for i, c in enumerate(counts):
        if not c or sum(c.values()) == 0:
            raise SystemExit(f"REJECTED: {label} pub {i} has no counts")
        outcome, n = max(c.items(), key=lambda kv: kv[1])
        if n > COLLAPSED_SHARE * sum(c.values()):
            raise SystemExit(f"REJECTED: {label} pub {i} reads {outcome} in {n} of {sum(c.values())} shots. "
                             "The raw counts are kept, and nothing may be scored from this job")


def save_results(directory, job_id, circuits, result, source):
    """The executed circuits and their counts, in the same form for hardware and simulator."""
    with open(f"{directory}/{job_id}_executed.qpy", "wb") as f:
        qpy.dump(circuits, f)
    counts = []
    for r in result:
        register = next(iter(r.data.keys()))
        counts.append(dict(sorted((k, int(v)) for k, v in getattr(r.data, register).get_counts().items())))
    with open(f"{directory}/{job_id}_counts.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(dict(job_id=job_id, source=source, bit_order="rightmost character is classical bit 0, which holds logical qubit 0",
                       counts=counts), f, indent=1)
        f.write("\n")
    print(f"wrote {job_id}_executed.qpy and {job_id}_counts.json to {directory} ({source})")
    reject_collapsed(counts, job_id)                          # after saving: paid counts are never thrown away


def fetch(job_id):
    record = next(r for r in records(DIR) if r["job_id"] == job_id)
    from qiskit_ibm_runtime import QiskitRuntimeService
    job = QiskitRuntimeService().job(job_id)                    # the ONLY credential path
    if str(job.status()) not in ("DONE", "JobStatus.DONE"):
        raise SystemExit(f"job status is {job.status()}, not DONE")
    circuits = [p[0] if isinstance(p, (tuple, list)) else getattr(p, "circuit", p) for p in job.inputs["pubs"]]
    assert len(circuits) == len(record["pubs"])
    save_results(DIR, job_id, circuits, job.result(), "HARDWARE")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--day", type=int, choices=(1, 2, 3))
    ap.add_argument("--backend", help="live backend; without it the dry run uses a simulator")
    ap.add_argument("--owner-approves-submission", action="store_true", help="send the job; the owner passes this, once per job")
    ap.add_argument("--fetch", metavar="JOB_ID")
    args = ap.parse_args()
    if args.fetch:
        return fetch(args.fetch)
    if args.day is None:
        ap.error("--day is required")
    send = args.owner_approves_submission
    if send and not args.backend:
        ap.error("--owner-approves-submission requires --backend")

    submitted = records(DIR)
    if send:
        refuse_unless_ready(args.day, submitted)
    if args.backend:
        from qiskit_ibm_runtime import QiskitRuntimeService
        backend = QiskitRuntimeService().backend(args.backend)  # the ONLY credential path
    else:
        from qiskit_ibm_runtime.fake_provider import FakeFez
        backend = FakeFez()
    simulated = not args.backend
    directory = f"{DIR}/dry_run" if simulated else DIR
    os.makedirs(directory, exist_ok=True)
    earlier = [r for r in records(directory) if r["day"] != args.day] if simulated else submitted
    used = {p["circuit"] for r in earlier for p in r["pubs"]}

    pubs, passed_over, dead, shots = build_day(backend, args.day, used)
    calibration = _calibration_timestamp(backend)
    print(f"backend {backend.name}, calibration {calibration}, day {args.day}, {len(pubs)} pubs x {shots} shots, couplers left out: {dead}")
    for i, p in enumerate(pubs):
        print(f"  pub {i:2d} {p['circuit']:14s} {p['cost']:6s} swaps {p['swaps']:2d}  predicted ESP {p['predicted_esp']:.4f}  "
              f"depth {p['native_depth']:3d}  cz {p['native_ops'].get('cz', 0):3d}  worst coupler {p['worst_coupler_error']:.4f}")
    for s in passed_over:
        print(f"  passed over: {s['circuit']} ({s['family']}): {s['reason']}")

    if not simulated and not send:
        print("DRY RUN on the live calibration: nothing was sent and nothing was written.")
        return
    record = dict(job_id="", day=args.day, source="SIMULATION" if simulated else "HARDWARE", backend=backend.name, shots=shots,
                  submitted_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), calibration_timestamp=calibration, order_seed=ORDER_SEED + args.day,
                  router=dict(FROZEN_V0_2), couplers_left_out=dead, git_commit=_git_commit(), passed_over=passed_over,
                  pubs=[{k: v for k, v in p.items() if k != "native"} for p in pubs])
    from qiskit_ibm_runtime import SamplerV2
    sampler, circuits = SamplerV2(mode=backend), [p["native"] for p in pubs]
    send_job = lambda batch: sampler.run(batch, shots=shots)
    if simulated:
        # One circuit per call. qiskit-aer returns wrong counts for a small circuit that follows a
        # large one in the same call (KNOWN_ISSUES K-32, scripts/aer_batch_fault.py).
        sampler.options.simulator.seed_simulator = SIMULATOR_SEED + args.day
        result = [send_job([c]).result()[0] for c in circuits]
        record["job_id"] = f"dryrun-day{args.day}"
    else:
        record["job_id"] = send_job(circuits).job_id()
    kept = [r for r in records(directory) if r["day"] != args.day] if simulated else submitted
    with open(f"{directory}/jobs.jsonl", "w", encoding="utf-8", newline="\n") as f:
        f.writelines(json.dumps(r) + "\n" for r in kept + [record])
    if simulated:
        save_results(directory, record["job_id"], circuits, result, "SIMULATION")
        print("DRY RUN on a simulator: no account was used and nothing was sent to IBM.")
    else:
        print(f"SENT job {record['job_id']} to {backend.name}; recorded in {directory}/jobs.jsonl")


if __name__ == "__main__":
    main()
