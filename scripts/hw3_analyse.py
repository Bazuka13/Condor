"""Analyse the third hardware series exactly as docs/HARDWARE_PREREG_V3.md sections 5 to 7 fix it.

Written before any job was sent. It reads files only: no account, no network, nothing submitted.

    python scripts/hw3_analyse.py                                    # real counts
    python scripts/hw3_analyse.py --dir results/hardware_v3/dry_run  # simulated counts

Input, per job in <dir>/jobs.jsonl: <job>_executed.qpy and <job>_counts.json.
Output, in the same directory, every row marked HARDWARE or SIMULATION:
  pubs.csv      measured fidelity of every pub, its predicted ESP and the gap between them
  pairs.csv     beta 10 minus beta 0 for every circuit
  summary.json  the pre-registered outcome for QAOA, the random contrast, and the circuits passed over

Each pub is identified from the circuit that was executed, not from its position alone. Any failed
check stops the analysis before a score is computed.
"""
from __future__ import annotations

import argparse, json, os, sys
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np  # noqa: E402
from qiskit import qpy  # noqa: E402
from qiskit.quantum_info import hellinger_fidelity  # noqa: E402
from scipy import stats  # noqa: E402

from analyse_ibm_job import CheckFailed, _boot_fidelities, _ceiling, _measured_map, _noiseless_distribution  # noqa: E402
from hw3_circuits import ideal_distribution, uniform_fidelity  # noqa: E402
from hw3_run import DIR, identity, reject_collapsed  # noqa: E402
from scripts.expanded_set import expanded_set  # noqa: E402
from scripts.week3_common import write_csv  # noqa: E402

SHOT_SEED, GRAPH_SEED, RESAMPLES = 20261218, 20270101, 2000
LIMIT = 0.02
FINGERPRINT = ("native_ops", "native_depth", "measured_qubits", "couplers")


def check_pub(i, circuit, pubs, ideal):
    """Section 5's checks: which pub this is, which qubit each bit reads, and the noiseless output."""
    seen, expected = identity(circuit), pubs[i]
    matches = [(p["circuit"], p["cost"]) for p in pubs if all(p[k] == seen[k] for k in FINGERPRINT)]
    if matches != [(expected["circuit"], expected["cost"])]:
        raise CheckFailed(f"pub {i}: the executed circuit matches {matches}, expected {(expected['circuit'], expected['cost'])}")
    measured = _measured_map(circuit)
    if measured != dict(enumerate(expected["l2p_final"])):
        raise CheckFailed(f"pub {i}: measurements read {measured}, expected {expected['l2p_final']}")
    noiseless = hellinger_fidelity(_noiseless_distribution(circuit, measured), ideal)
    if noiseless < 1 - 1e-9:
        raise CheckFailed(f"pub {i}: without noise the executed circuit scores {noiseless} against its ideal output")
    return noiseless


def family_interval(pairs):
    """Mean difference with the wider of a paired t-interval and a bootstrap over distinct problems."""
    d = np.array([p["measured_difference"] for p in pairs])
    mean = float(d.mean())
    if len(d) < 2:
        return dict(pairs=len(d), mean=mean, low=None, high=None, interval="not defined for one pair")
    half = float(stats.t.ppf(0.975, len(d) - 1) * d.std(ddof=1) / len(d) ** 0.5)
    groups = {}
    for p in pairs:
        groups.setdefault(p["distinct_problem"], []).append(p["measured_difference"])
    groups, rng = [np.array(g) for _, g in sorted(groups.items())], np.random.default_rng(GRAPH_SEED)
    means = [np.concatenate([groups[j] for j in rng.integers(len(groups), size=len(groups))]).mean() for _ in range(RESAMPLES)]
    boot = tuple(float(x) for x in np.percentile(means, (2.5, 97.5)))
    t = (mean - half, mean + half)
    low, high = max((t, boot), key=lambda i: i[1] - i[0])
    return dict(pairs=len(d), distinct_problems=len(groups), mean=mean, low=low, high=high, interval="paired t" if (low, high) == t else "bootstrap over problems",
                t_interval=t, bootstrap_interval=boot)


def outcome(low, high):
    """Section 7. The first three answer the question; the fourth does not."""
    if low is None:
        return "INCONCLUSIVE: one pair has no interval"
    if low > 0:
        return "THE COST HELPS: the interval is entirely above 0"
    if high < 0:
        return "THE COST HURTS: the interval is entirely below 0"
    if low >= -LIMIT and high <= LIMIT:
        return f"NULL, WITH A LIMIT: no detectable difference, and any effect is smaller than {LIMIT}"
    return f"INCONCLUSIVE: the interval contains 0 and reaches beyond {LIMIT}"


def analyse(directory):
    with open(f"{directory}/jobs.jsonl", encoding="utf-8") as f:
        jobs = sorted(map(json.loads, f), key=lambda r: r["day"])
    if len({j["source"] for j in jobs}) != 1:
        raise CheckFailed("hardware and simulated jobs are mixed in one directory")
    source = jobs[0]["source"]
    builders = {e["name"]: e["build"] for e in expanded_set()}
    rng = np.random.default_rng(SHOT_SEED)
    rows, pairs = [], []
    for job in jobs:
        with open(f"{directory}/{job['job_id']}_executed.qpy", "rb") as f:
            circuits = qpy.load(f)
        with open(f"{directory}/{job['job_id']}_counts.json", encoding="utf-8") as f:
            stored = json.load(f)
        pubs = job["pubs"]
        if stored["source"] != source or not len(circuits) == len(stored["counts"]) == len(pubs):
            raise CheckFailed(f"{job['job_id']}: files do not belong together")
        reject_collapsed(stored["counts"], job["job_id"])
        ideals = {p["circuit"]: ideal_distribution(builders[p["circuit"]]()) for p in pubs}
        checks = [check_pub(i, c, pubs, ideals[pubs[i]["circuit"]]) for i, c in enumerate(circuits)]     # all, before any score
        scored = {}
        for i, (p, counts) in enumerate(zip(pubs, stored["counts"])):
            if sum(counts.values()) != job["shots"]:
                raise CheckFailed(f"{job['job_id']} pub {i}: {sum(counts.values())} shots, expected {job['shots']}")
            ideal = ideals[p["circuit"]]
            fidelity, resampled = hellinger_fidelity(counts, ideal), _boot_fidelities(counts, ideal, rng)
            se = float(resampled.std(ddof=1))
            scored[p["circuit"], p["cost"]] = (fidelity, resampled)
            rows.append(dict(source=source, job_id=job["job_id"], day=job["day"], pub=i, family=p["family"], circuit=p["circuit"], cost=p["cost"], swaps=p["swaps"],
                             native_depth=p["native_depth"], two_qubit_gates=sum(p["couplers"].values()), worst_coupler_error=p["worst_coupler_error"],
                             measured_fidelity=round(fidelity, 6), low=round(fidelity - 1.96 * se, 6), high=round(fidelity + 1.96 * se, 6),
                             random_output_fidelity=round(uniform_fidelity(ideal, p["n_qubits"]), 6), perfect_device_fidelity=round(float(np.median(_ceiling(ideal, job["shots"], rng))), 6), predicted_esp=p["predicted_esp"],
                             measured_minus_predicted=round(fidelity - p["predicted_esp"], 6), noiseless_check=round(checks[i], 9)))
        for name in dict.fromkeys(p["circuit"] for p in pubs):
            ten, zero = (next(p for p in pubs if (p["circuit"], p["cost"]) == (name, c)) for c in ("beta10", "beta0"))
            (f10, b10), (f0, b0) = scored[name, "beta10"], scored[name, "beta0"]
            d, se = f10 - f0, float((b10 - b0).std(ddof=1))
            predicted = ten["predicted_esp"] - zero["predicted_esp"]
            pairs.append(dict(source=source, job_id=job["job_id"], day=job["day"], family=ten["family"], circuit=name, distinct_problem=ten["distinct_problem"],
                              n_qubits=ten["n_qubits"], swaps_beta10=ten["swaps"], swaps_beta0=zero["swaps"], measured_beta10=round(f10, 6), measured_beta0=round(f0, 6),
                              measured_difference=round(d, 6), low=round(d - 1.96 * se, 6), high=round(d + 1.96 * se, 6), shot_noise_se=round(se, 6),
                              predicted_difference=round(predicted, 6), same_sign=bool(d * predicted > 0)))

    families = {}
    for family in ("qaoa", "random"):
        mine = [p for p in pairs if p["family"] == family]
        if not mine:
            continue
        gap = lambda cost: float(np.mean([r["measured_minus_predicted"] for r in rows if r["family"] == family and r["cost"] == cost]))
        families[family] = dict(family_interval(mine), wins=sum(p["measured_difference"] > 0 for p in mine), losses=sum(p["measured_difference"] < 0 for p in mine),
                                mean_swap_difference=float(np.mean([p["swaps_beta10"] - p["swaps_beta0"] for p in mine])),
                                mean_predicted_difference=float(np.mean([p["predicted_difference"] for p in mine])), same_sign=sum(p["same_sign"] for p in mine),
                                mean_measured_minus_predicted={c: gap(c) for c in ("beta10", "beta0")})
    passed_over = [dict(day=j["day"], **s) for j in jobs for s in j["passed_over"]]
    summary = dict(source=source, jobs=[j["job_id"] for j in jobs], backend=jobs[0]["backend"], router=jobs[0]["router"], comparison="beta 10 minus beta 0, Hellinger fidelity",
                   outcome_qaoa=outcome(families["qaoa"]["low"], families["qaoa"]["high"]) if "qaoa" in families else "INCONCLUSIVE: no QAOA pair",
                   families=families, passed_over=passed_over, passed_over_by_reason=dict(Counter(f"{s['family']}: {s['reason']}" for s in passed_over)))
    return rows, pairs, summary


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", default=DIR); args = ap.parse_args()
    rows, pairs, summary = analyse(args.dir)
    write_csv(f"{args.dir}/pubs.csv", rows)
    write_csv(f"{args.dir}/pairs.csv", pairs)
    with open(f"{args.dir}/summary.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(summary, f, indent=1)
        f.write("\n")
    print(f"[{summary['source']}] {len(rows)} pubs identified, bit order and noiseless output checked")
    for p in pairs:
        print(f"  day {p['day']} {p['circuit']:14s} beta10 {p['measured_beta10']:.4f}  beta0 {p['measured_beta0']:.4f}  difference {p['measured_difference']:+.4f} "
              f"[{p['low']:+.4f}, {p['high']:+.4f}]  predicted ESP {p['predicted_difference']:+.4f}  swaps {p['swaps_beta10']}/{p['swaps_beta0']}")
    for name, f in summary["families"].items():
        interval = "no interval" if f["low"] is None else f"[{f['low']:+.4f}, {f['high']:+.4f}]"
        print(f"  {name}: mean {f['mean']:+.4f} {interval} over {f['pairs']} pairs; predicted {f['mean_predicted_difference']:+.4f}")
    print("  passed over:", summary["passed_over_by_reason"])
    for r in rows:                                          # a warning only: nothing is dropped
        if r["measured_fidelity"] < r["random_output_fidelity"]:
            print(f"  LOOK AT THE COUNTS: {r['job_id']} pub {r['pub']} ({r['circuit']}, {r['cost']}) scores {r['measured_fidelity']}, below random output")
    print(f"[{summary['source']}] QAOA outcome: {summary['outcome_qaoa']}")


if __name__ == "__main__":
    main()
