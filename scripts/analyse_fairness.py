"""Analyse the fairness experiments as docs/FAIRNESS_EXPERIMENTS.md sections 4 to 10 fix it.

Reads results/fairness/<set>_{candor,sabre,tket,timing,equal_time}.csv. Writes to results/fairness/:
  <set>_comparisons.csv  every comparison: SWAPs, ESP and depth, by row class, family and width.
                         "SWAPs of A minus SWAPs of B": negative means that A adds fewer.
  <set>_effort.csv       the effort grid: mean SWAPs and routing time of every setting
  selection_bias.csv     fresh minus development, for the comparisons that carry the headline
  <set>_effort_curve.png SWAP difference against routing time (scripts/plot_fairness.py)

Row classes are fixed by the frozen search (beta = 10, CANDOR's placement) on each set.
Usage: python scripts/analyse_fairness.py development [fresh]
"""
from __future__ import annotations

import csv, os, random, sys
from functools import lru_cache
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402

from scripts.analyse_sabre_matrix import BOOTSTRAP_RESAMPLES, BOOTSTRAP_SEED  # noqa: E402
from scripts.run_fairness import KS, LOOKAHEADS, OUT, TRIALS, times_of  # noqa: E402
from scripts.week3_common import write_csv  # noqa: E402

FROZEN, SABRE, TKET = ("candor", "G", "10.0", "k=100"), ("sabre", "G", "", "trials=5"), ("tket", "G", "", "lookahead=10")
OLD = ("candor", "G", "10.0", "old fallback")


@lru_cache(maxsize=None)
def draws(n):
    """The cluster indices `bootstrap_ci` draws for n clusters, as one array."""
    rng = random.Random(BOOTSTRAP_SEED)
    return np.array([[rng.randrange(n) for _ in range(n)] for _ in range(BOOTSTRAP_RESAMPLES)])


def estimates(diffs, cluster, stat):
    """Point estimate and the sorted resampled estimates, clustered by `cluster[key]`."""
    names = {c: i for i, c in enumerate(sorted({cluster[k] for k, _ in diffs}))}
    values, member = np.array([v for _, v in diffs], float), np.array([names[cluster[k]] for k, _ in diffs])
    point = float(np.mean(values) if stat == "mean" else np.median(values))
    if len(names) < 2:
        return point, None
    times = np.zeros((BOOTSTRAP_RESAMPLES, len(names)), int)
    np.add.at(times, (np.arange(BOOTSTRAP_RESAMPLES)[:, None], draws(len(names))), 1)
    if stat == "mean":
        sums, sizes = np.bincount(member, values), np.bincount(member)
        return point, np.sort(times @ sums / (times @ sizes))
    order = np.argsort(values, kind="stable")
    seen = np.cumsum(times[:, member[order]], axis=1)          # how many drawn values are at or below each one
    total, ranked = seen[:, -1:], values[order]
    low, high = (np.argmax(seen > (total - 1) // 2, axis=1), np.argmax(seen > total // 2, axis=1))
    return point, np.sort((ranked[low] + ranked[high]) / 2)


def interval(diffs, group, stat="mean"):
    """Point and the wider of the two 95% intervals (by circuit, by distinct problem)."""
    if not diffs:
        return None, None, None
    ends = []
    for cluster in ({k: k[0] for k, _ in diffs}, group):
        point, e = estimates(diffs, cluster, stat)
        if e is None:
            return point, None, None
        ends.append((float(e[int(0.025 * len(e))]), float(e[int(0.975 * len(e))])))
    return (point, *max(reversed(ends), key=lambda x: x[1] - x[0])) if ends[1][1] - ends[1][0] > ends[0][1] - ends[0][0] else (point, *ends[0])


def load(which):
    """(router, placement, beta, setting) -> {(circuit, calibration): row}, plus the equal-time rows."""
    data = {}
    for name in ("candor", "sabre", "tket", "equal_time"):
        path = f"{OUT}/{which}_{name}.csv"
        if not os.path.exists(path):
            continue
        with open(path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["trivial"] == "True":
                    continue
                key = ("equal time", r["router"], r["rule"]) if name == "equal_time" else (r["router"], r["placement"], r.get("beta") or "", r["setting"])
                data.setdefault(key, {})[r["circuit"], int(r["calibration"])] = r
    assert len({frozenset(rows) for rows in data.values()}) == 1, "the configurations cover different rows"
    return data


def comparisons():
    """(question, name, A, B). Every difference is A minus B."""
    c = lambda p, s="k=100", b="10.0": ("candor", p, b, s)
    out = [("headline", "CANDOR - SABRE", FROZEN, SABRE), ("headline", "CANDOR - t|ket>", FROZEN, TKET),
           ("old fallback", "old CANDOR - SABRE", OLD, SABRE), ("old fallback", "old CANDOR - t|ket>", OLD, TKET), ("old fallback", "CANDOR - old CANDOR", FROZEN, OLD)]
    out += [("effort", f"CANDOR k={k} - SABRE trials={t}", c("G", f"k={k}"), ("sabre", "G", "", f"trials={t}")) for k in KS for t in TRIALS]
    out += [("effort", f"CANDOR k={k} - t|ket> lookahead={v}", c("G", f"k={k}"), ("tket", "G", "", f"lookahead={v}")) for k in KS for v in LOOKAHEADS]
    out += [("equal time", f"CANDOR - {name}, {rule}", FROZEN, ("equal time", router, rule))
            for router, name in (("sabre", "SABRE"), ("tket", "t|ket>")) for rule in ("one budget", "same time per pair")]
    out += [("two by two", "CANDOR - SABRE, both from SABRE's placement", c("S"), ("sabre", "S", "", "trials=5")),
            ("two by two", "CANDOR from its own placement - SABRE from its own placement", FROZEN, ("sabre", "S", "", "trials=5")),
            ("two by two", "CANDOR from its own placement - SABRE from its own placement (basic)", FROZEN, ("sabre-basic", "S", "", "trials=5")),
            ("two by two", "SABRE's placement - CANDOR's placement, CANDOR routing", c("S"), FROZEN),
            ("two by two", "SABRE's placement - CANDOR's placement, SABRE routing", ("sabre", "S", "", "trials=5"), SABRE)]
    out += [("placement", f"{a} - {b}", c(a), c(b)) for a, b in (("F", "G"), ("F", "U"), ("U", "G"), ("T1", "T0"), ("T1", "G"), ("T0", "G"), ("F", "T1"))]
    out += [("beta", f"beta 10 - beta 0, {s}", c("G", s), c("G", s, "0.0")) for s in ("k=100", "old fallback")]
    out += [("beta", "beta 0 - SABRE", c("G", b="0.0"), SABRE), ("beta", "beta 0 - t|ket>", c("G", b="0.0"), TKET)]
    return out


def places(rows):
    """(row class, family, width, note) -> keys."""
    fell, out = (lambda k: rows[k]["fallback"] == "True"), {}
    for name, test in (("all", lambda k: True), ("finished", lambda k: not fell(k)), ("fallback", fell)):
        mine = sorted(k for k in rows if test(k))
        out[name, "ALL", "all", ""] = mine
        for family in ("qaoa", "random", "qft"):
            out[name, family, "all", ""] = [k for k in mine if rows[k]["family"] == family]
        for family, width in sorted({(rows[k]["family"], int(rows[k]["n_qubits"])) for k in mine}):
            out[name, family, width, ""] = [k for k in mine if (rows[k]["family"], int(rows[k]["n_qubits"])) == (family, width)]
    calibrations = sorted({k[1] for k in rows})
    for cal in calibrations:
        out["all", "ALL", "all", f"calibration {cal}"] = sorted(k for k in rows if k[1] == cal)
    unseen = lambda k: rows[k].get("group") in UNSEEN
    if any(map(unseen, rows)):
        out["all", "qaoa", "all", "graph not in the development set"] = sorted(k for k in rows if rows[k]["family"] == "qaoa" and unseen(k))
    return {c: keys for c, keys in out.items() if keys}


def unseen_groups():
    with open("results/fresh_set/seed_list.csv", newline="", encoding="utf-8") as f:
        return {r["group"] for r in csv.DictReader(f) if r["family"] == "qaoa" and r["problem_in_development_set"] == "False"}


UNSEEN = unseen_groups()
METRICS = (("swaps", "lower", ("mean", "median")), ("esp", "higher", ("mean", "median")), ("depth", "lower", ("mean",)))


def compare(data, a, b, keys, group):
    row = dict(pairs=len(keys))
    for metric, better, stats in METRICS:
        d = [(k, float(data[a][k][metric]) - float(data[b][k][metric])) for k in keys]
        good = sum((v < 0) == (better == "lower") for _, v in d if v)
        row.update({f"{metric}_wins": good, f"{metric}_ties": sum(v == 0 for _, v in d), f"{metric}_losses": sum(v != 0 for _, v in d) - good})
        for stat in stats:
            row.update({f"{metric}_{stat}{end}": "" if v is None else round(v, 6) for end, v in zip(("", "_low", "_high"), interval(d, group, stat))})
    row.update(finished_a=sum(data[a][k].get("fallback") == "False" for k in keys) if a[0] == "candor" else "",
               finished_b=sum(data[b][k].get("fallback") == "False" for k in keys) if b[0] == "candor" else "")
    return row


def differences(data, keys, group):
    """The two differences of differences the plan names: interaction, and placement against routing."""
    swaps = lambda *c: np.array([float(data[c][k]["swaps"]) for k in keys])
    esp = lambda *c: np.array([float(data[c][k]["esp"]) for k in keys])
    c = lambda p, b="10.0": ("candor", p, b, "k=100")
    out = []
    if c("S") in data:
        d = (swaps(*c("S")) - swaps("sabre", "S", "", "trials=5")) - (swaps(*FROZEN) - swaps(*SABRE))
        out.append(("two by two", "interaction: routing advantage from SABRE's placement minus from CANDOR's", "swaps", d))
    if c("F") in data:
        out.append(("placement", "(F - U) - (beta 10 - beta 0)", "esp", (esp(*c("F")) - esp(*c("U"))) - (esp(*c("G")) - esp(*c("G", "0.0")))))
        out.append(("placement", "(T1 - T0) - (beta 10 - beta 0)", "esp", (esp(*c("T1")) - esp(*c("T0"))) - (esp(*c("G")) - esp(*c("G", "0.0")))))
    return [dict(question=q, comparison=n, pairs=len(keys), **{f"{m}_mean{e}": "" if v is None else round(v, 6) for e, v in zip(("", "_low", "_high"), interval(list(zip(keys, d.tolist())), group))})
            for q, n, m, d in out]


def effort(which, data, group):
    """One row per router setting: SWAPs against SABRE at 5 trials, and the routing time per pair."""
    times, rows = times_of(which), []
    keys = sorted(data[FROZEN])
    for router, settings in (("candor", [f"k={k}" for k in KS]), ("sabre", [f"trials={t}" for t in TRIALS] + ["one budget"]), ("tket", [f"lookahead={v}" for v in LOOKAHEADS] + ["one budget"])):
        for s in settings:
            if s == "one budget":                             # as many trials, or lookahead values, as fill CANDOR's median time
                if ("equal time", router, s) not in data:
                    continue
                table = data["equal time", router, s]
                t = [float(table[k]["seconds_used"]) for k in keys]
            else:
                t, table = [times[router, s][k] for k in keys], data[router, "G", "10.0" if router == "candor" else "", s]
            ends = interval([(k, float(table[k]["swaps"]) - float(data[SABRE][k]["swaps"])) for k in keys], group)
            rows.append(dict(set=which, router=router, setting=s, pairs=len(keys), mean_swaps=round(float(np.mean([float(table[k]["swaps"]) for k in keys])), 4),
                             **{f"minus_sabre5{e}": round(v, 6) for e, v in zip(("", "_low", "_high"), ends)},
                             median_seconds=round(float(np.median(t)), 6), mean_seconds=round(float(np.mean(t)), 6), total_seconds=round(float(np.sum(t)), 3), slowest_seconds=round(max(t), 4)))
    return rows


def check(which, data):
    for config, rows in data.items():
        for k, r in rows.items():
            assert r["physical_check"] == "passed" and r["unitary_check"] == "passed", (config, k)
    if which == "development":                                # against the published rows, cell by cell
        with open("results/freeze_v0.2/config_candor.csv", newline="", encoding="utf-8") as f:
            published = {FROZEN: list(csv.DictReader(f))}
        for name, key in (("sabre", SABRE), ("tket", TKET)):
            with open(f"results/freeze_v0.2/config_{name}.csv", newline="", encoding="utf-8") as f:
                published[key] = list(csv.DictReader(f))
        for name, key in (("lowest-h", OLD), ("most-gates", ("candor", "G", "10.0", "k=1"))):
            with open(f"results/fallback_experiment/config_hop_{name}.csv", newline="", encoding="utf-8") as f:
                published[key] = list(csv.DictReader(f))
        for key, rows in published.items():
            for r in rows:
                if r["trivial"] == "False":
                    mine = data[key][r["circuit"], int(r["calibration"])]
                    assert (mine["swaps"], mine["layout"]) == (r["swaps"], r["layout"]) and abs(float(mine["esp"]) - float(r["esp"])) < 1e-9, (key, r["circuit"])
        print(f"development: {len(published)} published configurations reproduced on every row")


def analyse(which):
    data = load(which)
    check(which, data)
    group, out = {k: r["group"] for k, r in data[FROZEN].items()}, []
    for where, keys in places(data[FROZEN]).items():
        place = dict(zip(("rows", "family", "n_qubits", "note"), where))
        out += [dict(set=which, question=q, comparison=name, **place, **compare(data, a, b, keys, group)) for q, name, a, b in comparisons() if a in data and b in data]
        out += [dict(set=which, **place, **row) for row in differences(data, keys, group)]
    write_csv(f"{OUT}/{which}_comparisons.csv", [{**dict.fromkeys(max(out, key=len)), **r} for r in out])
    if os.path.exists(f"{OUT}/{which}_timing.csv"):
        write_csv(f"{OUT}/{which}_effort.csv", effort(which, data, group))
    return data


def bias(dev, fresh):
    """Fresh minus development. Both sets are resampled, independently."""
    out, sides = [], []
    for data in (dev, fresh):
        sides.append((data, places(data[FROZEN]), {k: r["group"] for k, r in data[FROZEN].items()}))
    for question, name, a, b in comparisons():
        if question not in ("headline", "old fallback", "beta") and "k=5 - SABRE trials=5" not in name:
            continue
        for where in (("all", "ALL", "all", ""), ("all", "qaoa", "all", ""), ("all", "random", "all", ""), ("all", "random", 10, ""), ("finished", "ALL", "all", ""), ("fallback", "ALL", "all", "")):
            row = dict(comparison=name, rows=where[0], family=where[1], n_qubits=where[2])
            for metric in ("swaps", "esp"):
                points, spread = [], []
                for data, cells, group in sides:
                    d = [(k, float(data[a][k][metric]) - float(data[b][k][metric])) for k in cells[where]]
                    found = [estimates(d, cluster, "mean") for cluster in ({k: k[0] for k, _ in d}, group)]
                    points.append(found[0][0]); spread.append([e for _, e in found])
                ends, rng = [], np.random.default_rng(BOOTSTRAP_SEED)
                for i in (0, 1):                              # by circuit, by distinct problem
                    gap = rng.permutation(spread[1][i]) - rng.permutation(spread[0][i])
                    ends.append(tuple(np.percentile(gap, (2.5, 97.5))))
                low, high = max(ends, key=lambda e: e[1] - e[0])
                row.update({f"development_{metric}": round(points[0], 6), f"fresh_{metric}": round(points[1], 6), f"gap_{metric}": round(points[1] - points[0], 6),
                            f"gap_{metric}_low": round(float(low), 6), f"gap_{metric}_high": round(float(high), 6)})
            out.append(row)
    write_csv(f"{OUT}/selection_bias.csv", out)


if __name__ == "__main__":
    tables = [analyse(which) for which in (sys.argv[1:] or ["development"])]
    if len(tables) == 2:
        bias(*tables)
