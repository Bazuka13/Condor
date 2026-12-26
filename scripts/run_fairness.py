"""Run the fairness experiments of docs/FAIRNESS_EXPERIMENTS.md (pre-registered in 1169278).

  routes      CANDOR (every k from one search), SABRE and t|ket> on one set. Every route is checked.
  timing      one pass of routing times: one process, one thread, every pair. Nothing else running.
  equal-time  SABRE and t|ket> with as much effort as fits in CANDOR's time. Needs the three passes.
  check-k     compares the k values read from one search with separate runs, every tenth circuit.

Writes results/fairness/<set>_<router>.csv, <set>_timing.csv, <set>_equal_time.csv. The fresh set is
routed once: `routes --set fresh` stops if its results exist or if the development results are not
committed. Needs pytket. Usage: python scripts/run_fairness.py routes --set development --arms beta
"""
from __future__ import annotations

import argparse, csv, dataclasses, heapq, json, os, subprocess, sys, time
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import lru_cache
from statistics import median
for name in ("OMP_NUM_THREADS", "RAYON_NUM_THREADS"):        # one thread per router (section 4)
    os.environ[name] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import candor.astar as astar  # noqa: E402
from candor.baselines import greedy_finish_node  # noqa: E402
from candor.circuit import DependencyDAG, prepare_circuit  # noqa: E402
from candor.depth import depth_metrics  # noqa: E402
from candor.pipeline import FROZEN_V0_2, build_routed_circuit, route  # noqa: E402
from candor.placement import greedy_placement, scored_placement  # noqa: E402
from candor.problem import evaluate  # noqa: E402
from candor.qiskit_bench import qiskit_sabre_decay_route, qiskit_sabre_own_layout_route, sabre_reverse_traversal_layout  # noqa: E402
from candor.tket_bench import tket_route  # noqa: E402
from candor.verify import check_physical_circuit, check_routing, check_unitary_tracked, circuit_operator  # noqa: E402
from scripts import expanded_set as development, fresh_set as fresh  # noqa: E402
from scripts.week3_common import device, n_2q_gates, write_csv  # noqa: E402

OUT = "results/fairness"
SETS = {"development": (development.expanded_set, development.committed_rows, development.check_against_committed, (0, 1)),
        "fresh": (fresh.fresh_set, fresh.committed_rows, fresh.check_against_committed, fresh.CALIBRATION_SEEDS)}
KS, TRIALS, LOOKAHEADS = (1, 5, 20, 100), (1, 5, 20, 100), (1, 5, 10, 20, 100)
PORTFOLIO = [10] + [v for v in range(1, 101) if v != 10]            # t|ket>'s order in section 6
FROZEN = {k: v for k, v in FROZEN_V0_2.items() if k not in ("beta", "placement", "handover")}
METHOD = {10.0: "A*-noise+comm", 0.0: "A*-hop+comm"}                # the second is beta = 0
# arm -> (router, settings). Placements: G greedy, S SABRE's, F fidelity-scored, U the same without errors, T0/T1 t|ket>'s.
ARMS = {
    "beta": [("candor", dict(placement="G", beta=10.0)), ("candor", dict(placement="G", beta=0.0))],
    "effort": [("sabre", dict(placement="G", trials=t)) for t in TRIALS] + [("tket", dict(placement="G", lookahead=v)) for v in LOOKAHEADS],
    "placement": [("candor", dict(placement=p, beta=FROZEN_V0_2["beta"])) for p in ("S", "F", "U", "T1", "T0")]
                 + [("sabre", dict(placement="S", trials=5)), ("sabre-basic", dict(placement="S", trials=5))],
}


@lru_cache(maxsize=None)
def circuits(which):
    return SETS[which][0]()


def place(kind, circuit, hw):
    if kind in ("T0", "T1"):        # t|ket> leaves some qubits open and places them while routing: take the completed layout
        return tket_route(circuit, hw, noise_aware_placement=kind == "T1")[0].l2p_init
    dag = DependencyDAG(circuit, commutative=True)
    return {"G": lambda: greedy_placement(dag, hw), "S": lambda: sabre_reverse_traversal_layout(circuit, hw, seed=42),
            "F": lambda: scored_placement(dag, hw), "U": lambda: scored_placement(dag, hw, use_errors=False)}[kind]()


class Candidates:
    """Stands in for `astar.complete_greedily`: the same candidates in the same order, keeping the
    best route after 1, 5, 20 and 100 of them, and the moment each was known."""

    def __init__(self, old_rule):
        self.old_rule, self.best, self.at, self.old = old_rule, {}, {}, None

    def __call__(self, problem, open_heap, policy):
        ranked = [(-problem.gates_done(e[3]), e[3].g, e[2], e[3]) for e in open_heap]
        heapq.heapify(ranked)
        seen, best = set(), None
        while ranked and len(seen) < max(KS):
            node = heapq.heappop(ranked)[3]
            if (node.l2p, node.done) in seen:
                continue
            seen.add((node.l2p, node.done))
            end = greedy_finish_node(problem, node)
            score = (bool(end.frontier), end.g)
            if best is None or score < best[0]:
                best = (score, node, end)
            if len(seen) in KS:
                self.best[len(seen)], self.at[len(seen)] = best[1:], time.perf_counter()
        for k in KS:                                          # fewer open states than k
            self.best.setdefault(k, best[1:]), self.at.setdefault(k, time.perf_counter())
        self.end = time.perf_counter()
        if self.old_rule:
            self.old = library_completion(problem, open_heap, "lowest-h")[1]
        return self.best[100]


library_completion = astar.complete_greedily


def candor_search(circuit, hw, layout, beta, old_rule=True):
    taken = Candidates(old_rule)
    astar.complete_greedily = taken
    try:
        res, info = route(circuit, hw, method=METHOD[beta], beta=10.0, initial_layout=layout, handover="best-finish", verify=False, **FROZEN)
    finally:
        astar.complete_greedily = library_completion
    return res, info, taken


@lru_cache(maxsize=1)
def reference(which, index):
    return circuit_operator(prepare_circuit(circuits(which)[index]["build"]()))


def check(circuit, routed, hw, res, label, expected):
    """Every route: only existing couplers, and the same full operator as the original circuit."""
    check_physical_circuit(routed, hw, label=label)
    status = check_unitary_tracked(circuit, routed, res.l2p_init, res.l2p_final, expected=expected)
    if not status.verified:
        raise AssertionError(f"{label}: {status.reason}")
    return dict(physical_check="passed", unitary_check=status.label)


def candor_rows(circuit, hw, layout, beta, expected, grid):
    """One row per k and one for the old fallback, or, without `grid`, the frozen k = 100 only."""
    res, info, taken = candor_search(circuit, hw, layout, beta, old_rule=grid)
    problem, checked, out = info["problem"], {}, []
    settings = [f"k={k}" for k in (KS if grid else KS[-1:])] + ["old fallback"] * grid
    ends = {s: (taken.old if s == "old fallback" else taken.best[int(s[2:])][1]) if res.fallback else None for s in settings}
    for setting, end in ends.items():
        ops = res.ops if end is None else problem.trace_ops(end)
        if tuple(ops) not in checked:
            m = evaluate(info["hw"], info["dag"], res.l2p_init, ops, beta=10.0)
            one = dataclasses.replace(res, ops=ops, swaps=m["swaps"], swap_cost=m["swap_cost"], esp=m["esp"], l2p_final=m["l2p_final"])
            check_routing(problem, one.l2p_init, ops)
            routed = build_routed_circuit(one, info)
            checked[tuple(ops)] = dict(swaps=one.swaps, esp=round(one.esp, 10), noise_cost=round(one.swap_cost, 6), **depth_metrics(routed),
                                       **check(info["circ"], routed, info["hw"], one, "CANDOR", expected))
        out.append(dict(setting=setting, fallback=bool(res.fallback), expanded=res.nodes_expanded, **checked[tuple(ops)]))
    return out


def baseline(router, circuit, hw, layout, effort):
    if router == "tket":
        return tket_route(circuit, hw, initial_layout=list(layout), lookahead=effort)
    if router == "sabre-basic":                               # configuration (c): Qiskit's own level-0 heuristic
        return qiskit_sabre_own_layout_route(circuit, hw)
    return qiskit_sabre_decay_route(circuit, hw, initial_layout=list(layout), trials=effort)


def baseline_row(router, circuit, hw, layout, effort, expected, run=None):
    res, info = run or baseline(router, circuit, hw, layout, effort)
    assert tuple(res.l2p_init) == tuple(layout), f"{router} did not keep the placement"
    return dict(swaps=res.swaps, esp=round(res.esp, 10), noise_cost=round(res.swap_cost, 6), **depth_metrics(info["routed_qc"]),
                **check(circuit, info["routed_qc"], hw, res, router, expected))


def describe(which, index, cal, entry, circuit):
    n2q = n_2q_gates(entry["build"]())
    return dict(set=which, circuit=entry["name"], family=entry["family"], n_qubits=entry["n"], calibration=cal, group=SETS[which][1]()[index]["group"],
                n_2q=n2q, trivial=n2q == 0)


def job(which, wanted, index, cal):
    """Every requested (router, settings) on one circuit and one calibration sample."""
    entry, hw, out, layouts = circuits(which)[index], device(cal), [], {}
    circuit, expected = prepare_circuit(entry["build"]()), reference(which, index)
    described = describe(which, index, cal, entry, circuit)
    for router, settings in wanted:
        kind = settings["placement"]
        layout = layouts[kind] = layouts.get(kind) or place(kind, circuit, hw)
        common, tail = dict(described, router=router, placement=kind), dict(layout=",".join(map(str, layout)))
        if router == "candor":
            out += [dict(common, beta=settings["beta"], **r, **tail) for r in candor_rows(circuit, hw, layout, settings["beta"], expected, grid=kind == "G")]
        else:
            effort = settings.get("trials", settings.get("lookahead"))
            out.append(dict(common, setting=f"{'lookahead' if router == 'tket' else 'trials'}={effort}",
                            **baseline_row(router, circuit, hw, layout, effort, expected), **tail))
    return out


def committed(path):
    run = lambda *a: subprocess.run(["git", *a], capture_output=True).returncode == 0
    return run("ls-files", "--error-unmatch", path) and run("diff", "--quiet", "HEAD", "--", path)


def routes(which, arms, workers):
    SETS[which][2]()                                          # the circuits still match their seed list
    if which == "fresh":
        if any(os.path.exists(f"{OUT}/fresh_{r}.csv") for r in ("candor", "sabre", "tket")):
            raise SystemExit("REFUSED: the fresh test set has already been used (section 3)")
        for needed in ("docs/FAIRNESS_EXPERIMENTS.md", "candor/pipeline.py", *(f"{OUT}/development_{r}.csv" for r in ("candor", "sabre", "tket", "timing", "equal_time"))):
            if not committed(needed):
                raise SystemExit(f"REFUSED: {needed} is not committed. The fresh set comes last (section 10)")
        arms = list(ARMS)
    os.makedirs(OUT, exist_ok=True)
    wanted = [a for arm in arms for a in ARMS[arm]]
    todo = [(which, wanted, i, cal) for cal in SETS[which][3] for i in range(len(circuits(which)))]
    partial, done, t0 = f"{OUT}/{which}_{'_'.join(arms)}_partial.jsonl", {}, time.perf_counter()
    key = lambda t: f"{t[2]},{t[3]}"
    if os.path.exists(partial):                               # finished circuits survive an interrupted run
        with open(partial, encoding="utf-8") as f:
            done = {k: rows for k, rows in map(json.loads, f)}
    left = [t for t in todo if key(t) not in done]
    with open(partial, "a", encoding="utf-8") as f, ProcessPoolExecutor(workers) as pool:
        waiting = {pool.submit(job, *t): t for t in left}
        for n, future in enumerate(as_completed(waiting), 1):
            if future.exception():
                pool.shutdown(wait=False, cancel_futures=True)
            done[key(waiting[future])] = future.result()
            f.write(json.dumps([key(waiting[future]), future.result()]) + "\n"); f.flush()
            if n % 50 == 0:
                print(f"  {n}/{len(left)} after {time.perf_counter() - t0:.0f} s", flush=True)
    every = [r for t in todo for r in done[key(t)] if r["router"] != "candor" or r["placement"] == "G" or r["setting"] == "k=100"]
    for router, names in (("candor", ("candor",)), ("sabre", ("sabre", "sabre-basic")), ("tket", ("tket",))):
        path, new = f"{OUT}/{which}_{router}.csv", [r for r in every if r["router"] in names]
        if not new:
            continue
        same = lambda r: tuple(str(r.get(c, "")) for c in ("router", "placement", "beta", "setting"))
        old = []
        if os.path.exists(path):
            replaced = {same(r) for r in new}
            with open(path, newline="", encoding="utf-8") as g:
                old = [r for r in csv.DictReader(g) if same(r) not in replaced]
        write_csv(path, old + new)
        print(f"{path}: {len(old) + len(new)} rows, {len(new)} new, all checked")
    os.remove(partial)
    print(f"done after {time.perf_counter() - t0:.0f} s")


def timing(which):
    SETS[which][2]()
    path, rows = f"{OUT}/{which}_timing.csv", []
    earlier = list(csv.DictReader(open(path, newline="", encoding="utf-8"))) if os.path.exists(path) else []
    number = 1 + max((int(r["pass"]) for r in earlier), default=0)
    devices, t0 = {c: device(c) for c in SETS[which][3]}, time.perf_counter()
    calls = [("candor", None)] + [("sabre", t) for t in TRIALS] + [("tket", v) for v in LOOKAHEADS]
    pairs = [(i, cal) for cal in SETS[which][3] for i in range(len(circuits(which)))]
    for turn, (i, cal) in enumerate(pairs[:1] + pairs):       # the first one warms up and is not kept
        entry, hw = circuits(which)[i], devices[cal]
        circuit = prepare_circuit(entry["build"]())
        layout, shift = greedy_placement(DependencyDAG(circuit, commutative=True), hw), turn % len(calls)
        for router, effort in calls[shift:] + calls[:shift]:  # no router always goes first
            if router == "candor":
                res, _, taken = candor_search(circuit, hw, layout, FROZEN_V0_2["beta"], old_rule=False)
                times = {f"k={k}": res.runtime - (taken.end - taken.at[k] if res.fallback else 0.0) for k in KS}
            else:
                times = {f"{'lookahead' if router == 'tket' else 'trials'}={effort}": baseline(router, circuit, hw, layout, effort)[0].runtime}
            if turn:
                rows += [dict({"pass": number}, circuit=entry["name"], calibration=cal, router=router, setting=s, seconds=round(v, 6)) for s, v in times.items()]
        if turn % 100 == 0 and turn:
            print(f"  {turn}/{len(pairs)} after {time.perf_counter() - t0:.0f} s", flush=True)
    write_csv(path, earlier + rows)
    print(f"pass {number} done after {time.perf_counter() - t0:.0f} s")


def times_of(which):
    """Median of the passes: (router, setting) -> {(circuit, calibration): seconds}."""
    found = {}
    with open(f"{OUT}/{which}_timing.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            found.setdefault((r["router"], r["setting"]), {}).setdefault((r["circuit"], int(r["calibration"])), []).append(float(r["seconds"]))
    return {c: {k: median(v) for k, v in rows.items()} for c, rows in found.items()}


def sabre_in(circuit, hw, layout, allowed):
    """SABRE with as many trials as fill `allowed` seconds: raised until the run itself takes at least 90% of them.

    Starts at 100 trials (about 2 ms) and scales by the time just measured. Section 11 says why the planned estimate
    from the timings at 1 and 100 trials was replaced before any equal-time run was read.
    """
    trials, run = 100, baseline("sabre", circuit, hw, layout, 100)
    for _ in range(8):
        if run[0].runtime >= 0.9 * allowed:
            break
        trials = max(trials + 1, int(trials * min(allowed / run[0].runtime, 100)))
        run = baseline("sabre", circuit, hw, layout, trials)
    return trials, run[0].runtime, run


def tket_in(circuit, hw, layout, allowed):
    """t|ket> with one lookahead value after another, at least one and then while the next still fits. The best route is kept."""
    spent, best, tried = 0.0, None, 0
    for value in PORTFOLIO:
        if best is not None and spent + spent / tried > allowed:
            break
        run = baseline("tket", circuit, hw, layout, value)
        spent, tried = spent + run[0].runtime, tried + 1
        if best is None or run[0].swaps < best[0].swaps:
            best = run
    return tried, spent, best


def checked(which, i, cal, router, layout, res, routed):
    circuit = prepare_circuit(circuits(which)[i]["build"]())
    return baseline_row(router, circuit, device(cal), layout, None, reference(which, i), (res, dict(routed_qc=routed)))


def equal_time(which, workers):
    """Timed routing first, in this one process. The routes are checked afterwards, by several workers."""
    SETS[which][2]()
    times, listed = times_of(which), SETS[which][1]()
    dev, real = times_of("development")["candor", "k=100"], {(r["circuit"]) for r in development.committed_rows() if int(r["n_2q"]) > 0}
    budget = median(v for (name, _), v in dev.items() if name in real)
    print(f"(a) one budget: {budget:.4f} s, the median of CANDOR's times on the development set")
    out, jobs, t0 = [], [], time.perf_counter()
    for cal in SETS[which][3]:
        hw = device(cal)
        for i, entry in enumerate(circuits(which)):
            circuit = prepare_circuit(entry["build"]())
            layout = greedy_placement(DependencyDAG(circuit, commutative=True), hw)
            for rule, allowed in (("one budget", budget), ("same time per pair", times["candor", "k=100"][entry["name"], cal])):
                for router, spend in (("sabre", sabre_in), ("tket", tket_in)):
                    effort, used, (res, info) = spend(circuit, hw, layout, allowed)
                    out.append(dict(describe(which, i, cal, entry, circuit), rule=rule, seconds_allowed=round(allowed, 6), router=router, effort=effort, seconds_used=round(used, 6)))
                    jobs.append((which, i, cal, router, layout, res, info["routed_qc"]))
            if (i + 1) % 50 == 0:
                print(f"  calibration {cal}: {i + 1}/{len(listed)} after {time.perf_counter() - t0:.0f} s", flush=True)
    print(f"  timed part done after {time.perf_counter() - t0:.0f} s, checking {len(jobs)} routes", flush=True)
    with ProcessPoolExecutor(workers) as pool:
        out = [{**row, **found} for row, found in zip(out, pool.map(checked, *zip(*jobs), chunksize=16))]
    write_csv(f"{OUT}/{which}_equal_time.csv", out)
    for router in ("sabre", "tket"):
        for rule in ("one budget", "same time per pair"):
            share = sorted(r["seconds_used"] / r["seconds_allowed"] for r in out if (r["router"], r["rule"]) == (router, rule))
            print(f"  {router}, {rule}: time used / allowed, median {median(share):.2f}, 5% to 95% {share[len(share) // 20]:.2f} to {share[-len(share) // 20]:.2f}")
    print(f"{len(out)} rows, all checked, after {time.perf_counter() - t0:.0f} s")


def check_k():
    """The time and route of each k read from one search, against running that k on its own."""
    rows, hw = [], device(0)
    for i, entry in enumerate(circuits("development")):
        if i % 10:
            continue
        circuit = prepare_circuit(entry["build"]())
        layout = greedy_placement(DependencyDAG(circuit, commutative=True), hw)
        res, info, taken = candor_search(circuit, hw, layout, 10.0, old_rule=False)
        if not res.fallback:
            continue
        for k in KS:
            astar.BEST_FINISH_K = k
            alone, _ = route(circuit, hw, method=METHOD[10.0], beta=10.0, initial_layout=layout, handover="best-finish", verify=False, **FROZEN)
            assert alone.ops == info["problem"].trace_ops(taken.best[k][1]), (entry["name"], k)
            rows.append(dict(circuit=entry["name"], k=k, seconds_from_one_search=round(res.runtime - (taken.end - taken.at[k]), 4), seconds_on_its_own=round(alone.runtime, 4)))
        astar.BEST_FINISH_K = 100
    write_csv(f"{OUT}/check_k.csv", rows)
    for k in KS:
        mine = [r for r in rows if r["k"] == k]
        print(f"k={k:3d}: {len(mine)} circuits, same route on all; summed time {sum(r['seconds_from_one_search'] for r in mine):.2f} s from one search, "
              f"{sum(r['seconds_on_its_own'] for r in mine):.2f} s on its own")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("part", choices=("routes", "timing", "equal-time", "check-k"))
    ap.add_argument("--set", choices=tuple(SETS), default="development")
    ap.add_argument("--arms", nargs="+", choices=tuple(ARMS), default=list(ARMS))
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()
    {"routes": lambda: routes(args.set, args.arms, args.workers), "timing": lambda: timing(args.set),
     "equal-time": lambda: equal_time(args.set, args.workers), "check-k": check_k}[args.part]()
