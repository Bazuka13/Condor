"""Write docs/FAIRNESS_TABLES.md: every table of the fairness experiments, straight from results/fairness/.

No number in that file is typed by hand. tests/test_fairness_tables.py fails if it differs from the result files, or if one of
the summary rows is missing from the README, the report or the freeze document.

Usage: python scripts/fairness_tables.py
"""
from __future__ import annotations

import csv, os
from functools import lru_cache

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT, MINUS = "docs/FAIRNESS_TABLES.md", "\N{MINUS SIGN}"
SETS = ("development", "fresh")
KS, TRIALS, LOOKAHEADS = (1, 5, 20, 100), (1, 5, 20, 100), (1, 5, 10, 20, 100)
ALL, QAOA, RANDOM, TEN = ("all", "ALL", "all", ""), ("all", "qaoa", "all", ""), ("all", "random", "all", ""), ("all", "random", "10", "")
CLASSES = (("All pairs", ALL), ("Search finished", ("finished", "ALL", "all", "")), ("Fallback", ("fallback", "ALL", "all", "")),
           ("QAOA", QAOA), ("Random", RANDOM), ("Random, 10 qubits", TEN))
OWN = "CANDOR from its own placement - SABRE from its own placement"
SUMMARY = (("Same placement, SABRE at its 5 trials (**headline**)", "CANDOR - SABRE", ALL),
           ("Same placement, same time per circuit", "CANDOR - SABRE, same time per pair", ALL),
           ("Same placement, 5 candidates each", "CANDOR k=5 - SABRE trials=5", ALL),
           ("**Each from its own placement**", OWN, ALL),
           ("Each from its own placement, SABRE with Qiskit's level-0 heuristic", OWN + " (basic)", ALL),
           ("Both from SABRE's placement", "CANDOR - SABRE, both from SABRE's placement", ALL),
           ("Random circuits, same placement", "CANDOR - SABRE", RANDOM),
           ("Random circuits with 10 qubits, same placement", "CANDOR - SABRE", TEN))


@lru_cache(maxsize=None)
def rows(name):
    with open(f"{ROOT}/results/fairness/{name}.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def get(which, comparison, cell=ALL):
    found = [r for r in rows(f"{which}_comparisons") if r["comparison"] == comparison and (r["rows"], r["family"], r["n_qubits"], r["note"]) == cell]
    assert len(found) == 1, (which, comparison, cell, len(found))
    return found[0]


def signed(v, places=2):
    return f"{float(v):+.{places}f}".replace("-", MINUS)


def value(r, name="swaps_mean", places=None):
    """Mean or median with its 95% interval."""
    places = places if places is not None else 4 if "esp" in name else 2
    return f"{signed(r[name], places)} [{signed(r[name + '_low'], places)}, {signed(r[name + '_high'], places)}]"


def wtl(r, metric="swaps"):
    return f"{r[metric + '_wins']} / {r[metric + '_ties']} / {r[metric + '_losses']}"


def summary():
    """The comparison with SABRE under every condition. The same rows stand in the README, the report and the freeze document."""
    yield "| CANDOR minus SABRE, added SWAPs per circuit | Fresh test set, 420 pairs | Development set, 418 pairs |"
    yield "|---|---:|---:|"
    for name, comparison, cell in SUMMARY:
        yield f"| {name} | {value(get('fresh', comparison, cell))} | {value(get('development', comparison, cell))} |"


def headline(which="fresh"):
    """CANDOR against both routers, all from CANDOR's placement."""
    yield "| CANDOR's placement for all | Pairs | vs SABRE: W / T / L | mean [95% CI] | vs t\\|ket⟩: W / T / L | mean [95% CI] |"
    yield "|---|:---:|:---:|:---:|:---:|:---:|"
    for name, cell in CLASSES:
        a, b = get(which, "CANDOR - SABRE", cell), get(which, "CANDOR - t|ket>", cell)
        yield f"| {name} | {a['pairs']} | {wtl(a)} | {value(a)} | {wtl(b)} | {value(b)} |"


def bias():
    yield "| Baseline | Rows | Development | Fresh | Gap, fresh minus development |"
    yield "|---|---|---:|---:|---:|"
    for base in ("SABRE", "t|ket>"):
        for name, cell in CLASSES:
            r = next(r for r in rows("selection_bias") if r["comparison"] == f"CANDOR - {base}" and (r["rows"], r["family"], r["n_qubits"]) == cell[:3])
            shown = base.replace("|ket>", "\\|ket⟩")
            yield f"| {shown} | {name} | {signed(r['development_swaps'])} | {signed(r['fresh_swaps'])} | {value(r, 'gap_swaps')} |"


def grid(which, router):
    setting, values = ("trials", TRIALS) if router == "SABRE" else ("lookahead", LOOKAHEADS)
    yield f"| CANDOR k | {router.replace('|ket>', chr(92) + '|ket⟩')} {setting} | Mean [95% CI] | Median [95% CI] | W / T / L |"
    yield "|---:|---:|---:|---:|:---:|"
    for k in KS:
        for v in values:
            r = get(which, f"CANDOR k={k} - {router} {setting}={v}")
            yield f"| {k} | {v} | {value(r)} | {value(r, 'swaps_median')} | {wtl(r)} |"


def times(which):
    yield "| Router | Setting | Mean SWAPs | Minus SABRE at 5 trials | Median time | Mean time |"
    yield "|---|---|---:|---:|---:|---:|"
    for r in rows(f"{which}_effort"):
        name = {"candor": "CANDOR", "sabre": "SABRE", "tket": "t\\|ket⟩"}[r["router"]]
        shown = "0 (reference)" if (r["router"], r["setting"]) == ("sabre", "trials=5") else value(r, "minus_sabre5")
        setting = "as much as fits in CANDOR's median time" if r["setting"] == "one budget" else r["setting"].replace("=", " = ")
        yield f"| {name} | {setting} | {float(r['mean_swaps']):.2f} | {shown} | {1000 * float(r['median_seconds']):.1f} ms | {1000 * float(r['mean_seconds']):.1f} ms |"


def both(comparisons, cells=(("All", ALL), ("QAOA", QAOA), ("Random", RANDOM)), metric="swaps_mean"):
    yield "| Comparison | Rows | Development | Fresh |"
    yield "|---|---|---:|---:|"
    for name, comparison in comparisons:
        for label, cell in cells:
            yield f"| {name} | {label} | {value(get('development', comparison, cell), metric)} | {value(get('fresh', comparison, cell), metric)} |"


EQUAL = tuple((f"{b.replace('|ket>', chr(92) + '|ket⟩')}, {label}", comparison) for b, label, comparison in (
    ("SABRE", "5 candidates each", "CANDOR k=5 - SABRE trials=5"), ("SABRE", "1 candidate each", "CANDOR k=1 - SABRE trials=1"),
    ("t|ket>", "1 candidate each", "CANDOR k=1 - t|ket> lookahead=10"),
    ("SABRE", "one time budget for all circuits", "CANDOR - SABRE, one budget"), ("SABRE", "same time on each circuit", "CANDOR - SABRE, same time per pair"),
    ("t|ket>", "one time budget for all circuits", "CANDOR - t|ket>, one budget"), ("t|ket>", "same time on each circuit", "CANDOR - t|ket>, same time per pair")))
TWO = (("Both from CANDOR's placement", "CANDOR - SABRE"), ("Both from SABRE's placement", "CANDOR - SABRE, both from SABRE's placement"),
       ("Each from its own", OWN), ("Each from its own, SABRE with `basic`", OWN + " (basic)"),
       ("SABRE's placement minus CANDOR's, CANDOR routing", "SABRE's placement - CANDOR's placement, CANDOR routing"),
       ("SABRE's placement minus CANDOR's, SABRE routing", "SABRE's placement - CANDOR's placement, SABRE routing"))
INTERACTION = (("Interaction", "interaction: routing advantage from SABRE's placement minus from CANDOR's"),)
ARMS = (("F − G, scored placement minus the frozen one", "F - G"), ("**F − U, what error data adds to it**", "F - U"), ("U − G, more candidates without error data", "U - G"),
        ("**T1 − T0, t\\|ket⟩ with and without error data**", "T1 - T0"), ("β = 10 minus β = 0, error data in the routing", "beta 10 - beta 0, k=100"))
EFFECTS = (("(F − U) − β effect", "(F - U) - (beta 10 - beta 0)"), ("(T1 − T0) − β effect", "(T1 - T0) - (beta 10 - beta 0)"))


def beta():
    yield "| Set | Rows | Pairs | ESP, median | ESP, mean | ESP W / T / L | SWAPs, mean | Depth, mean | Finished at β = 10 / β = 0 |"
    yield "|---|---|---:|---:|---:|:---:|---:|---:|:---:|"
    for which in SETS:
        for name, cell in CLASSES[:5]:
            r = get(which, "beta 10 - beta 0, k=100", cell)
            yield (f"| {which.capitalize()} | {name} | {r['pairs']} | {value(r, 'esp_median')} | {value(r, 'esp_mean')} | {wtl(r, 'esp')} | {value(r)} | "
                   f"{value(r, 'depth_mean')} | {r['finished_a']} / {r['finished_b']} |")


def text():
    lines = ["# Tables of the fairness experiments", "",
             "*Generated by `scripts/fairness_tables.py` from `results/fairness/`. Do not edit. The rules, the reading and the limits are in*",
             "*[`FAIRNESS_EXPERIMENTS.md`](FAIRNESS_EXPERIMENTS.md).*", "",
             "Everything here is simulation on synthetic calibrations. Differences are CANDOR minus the baseline unless a row says otherwise, so a",
             "negative SWAP difference favours CANDOR. Brackets are 95% intervals. ESP is a success probability predicted by a model."]
    def add(title, *tables):
        lines.extend(["", f"## {title}"])
        for caption, table in tables:
            lines.extend(["", caption, ""] if caption else [""])
            lines.extend(table)
    add("1. Summary: against SABRE under every condition", ("", summary()))
    add("2. Headline, both routers", ("Fresh test set:", headline()), ("Development set:", headline("development")))
    add("3. Selection bias", ("Mean SWAP difference on the set used to choose the configuration, and on the fresh one:", bias()))
    for n, which in ((4, "fresh"), (5, "development")):
        add(f"{n}. Effort grid, {which} set", ("Against SABRE:", grid(which, "SABRE")), ("Against t\\|ket⟩, whose only effort setting is its lookahead:", grid(which, "t|ket>")),
            ("SWAPs and routing time per pair, median of three passes, one thread:", times(which)))
    add("6. Equal candidates and equal time", ("", both(EQUAL, (("All", ALL), ("QAOA", QAOA), ("Random", RANDOM), ("Random, 10 qubits", TEN)))))
    add("7. Placement: the two-by-two", ("Added SWAPs:", both(TWO + INTERACTION)), ("Predicted success (ESP), here positive favours CANDOR:", both(TWO, metric="esp_mean")))
    add("8. Error data at placement and in the routing", ("Predicted success (ESP), positive favours the first arm:", both(ARMS + EFFECTS, metric="esp_mean")), ("Added SWAPs:", both(ARMS)))
    add("9. β = 10 minus β = 0, new fallback", ("", beta()))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    with open(f"{ROOT}/{OUT}", "w", encoding="utf-8", newline="\n") as f:
        f.write(text())
    print(OUT)
