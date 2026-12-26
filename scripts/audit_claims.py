"""Claim audit: rebuild the numeric statements of README.md and docs/PROJECT_REPORT.md from the result files.

Every statement below is written with values computed here from a committed file. The audit passes when that text, with
those numbers, stands in the document (bold marks, code marks and line breaks are ignored). It also lists
every line with a number that no statement covers, so that nothing is skipped silently.

Usage: python scripts/audit_claims.py [--uncovered]        Records: docs/CLAIM_AUDIT.md
"""
from __future__ import annotations

import csv, json, os, re, sys
from collections import Counter
from functools import lru_cache
from statistics import mean, median

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
README, REPORT = "README.md", "docs/PROJECT_REPORT.md"
MINUS = "\N{MINUS SIGN}"
FAILED, PASSED = [], []
CORRECTED = "results/sabre_swap_correction/corrections.csv"


@lru_cache(maxsize=None)
def rows(path):
    with open(os.path.join(ROOT, path), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def pick(path, **where):
    found = [r for r in rows(path) if all(r[k] == str(v) for k, v in where.items())]
    assert len(found) == 1, (path, where, len(found))
    return found[0]


def clean(text):
    return re.sub(r"\s+", " ", re.sub(r"[*`]|\\(?=[|_*])|\N{WARNING SIGN}\N{VARIATION SELECTOR-16}?", "", text))


@lru_cache(maxsize=None)
def document(path):
    """The cleaned text, and for each of its characters the line it came from."""
    text, lines = "", []
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            part = clean(line).strip() + " "
            if part != " ":
                text += part
                lines += [i] * len(part)
    return text, lines


COVERED = {README: set(), REPORT: set()}


def say(where, text, source):
    """`text` must stand in every document of `where`."""
    text = clean(text).strip()
    for path in (where if isinstance(where, tuple) else (where,)):
        body, lines = document(path)
        starts = [m.start() for m in re.finditer(re.escape(text), body)]
        for s in starts:
            COVERED[path].update(lines[s:s + len(text)])
        (PASSED if starts else FAILED).append((path, text, source))


def s(v, places=2):
    """Signed, with a true minus sign."""
    return f"{float(v):+.{places}f}".replace("-", MINUS)


def u(v, places=2):
    """Unsigned value; negative ones carry a minus sign."""
    return f"{float(v):.{places}f}".replace("-", MINUS)


def ci(r, prefix, places=2):
    return f"[{s(r[prefix + '_low'], places)}, {s(r[prefix + '_high'], places)}]"


def number(v):
    return f"{int(float(v))}"


# ----------------------------------------------------------------- the seven-circuit table
def headline_suite():
    path = "results/results.csv"
    get = lambda c, m: pick(path, circuit=c, method=m)
    A, L0, L1 = "A*-noise+comm", "Qiskit-Sabre", "Qiskit-Sabre-L1"
    names = {"qaoa_6": ("QAOA", 6), "qft_6": ("QFT", 6), "ghz_8": ("GHZ", 8), "qaoa_8": ("QAOA", 8), "rand_8": ("Random 2Q", 8), "qaoa_10": ("QAOA", 10), "qft_5": ("QFT (below scope)", 5)}
    for c, (family, n) in names.items():
        a, b, d = (get(c, m) for m in (A, L0, L1))
        w, e = lambda r: number(r["swaps"]), lambda r: u(r["esp"], 3)
        status = "greedy fallback" if a["fallback"] == "True" else "completed A"
        say(REPORT, f"| {c} | {w(a)} | {w(b)} | {w(d)} | {status}", path)
        say(README, f"| {family} | {n} | {status} | {w(a)} {'| ' if a['fallback'] != 'True' else '| '}{w(b)} | {w(d)} |", path)
        mark = " " if a["fallback"] == "True" else ""
        say(REPORT, f"| {c}{mark} | {number(a['depth'])} | {number(b['depth'])} | {number(d['depth'])} | {e(a)} | {e(b)} | {e(d)} |", path)
        if c != "qft_5":
            say(README, f"| {family} | {n} | {number(a['depth'])}{mark} | {number(b['depth'])} | {number(d['depth'])} | {e(a)}{mark} | {e(b)} | {e(d)} |", path)
            short = {"rand_8": "Random-8"}.get(c, f"{family}-{n}")
            say(README, f"| {short}{mark} | {number(a['depth_2q'])} | {number(b['depth_2q'])} | {number(a['depth_2q_cx'])} | {number(b['depth_2q_cx'])} |", path)
    done = [c for c in names if get(c, A)["fallback"] == "False"]
    less = [c for c in done if float(get(c, A)["swaps"]) < float(get(c, L0)["swaps"])]
    assert len(done) == 6 and len(less) == 5 and all(float(get(c, A)["swaps"]) <= float(get(c, L0)["swaps"]) and float(get(c, A)["esp"]) >= float(get(c, L0)["esp"]) for c in done)
    say(REPORT, "fewer or equal SWAPs than SABRE at optimization level 0 on all six non-fallback circuits, five strictly fewer, and has higher or equal estimated success probability on all six", path)
    say(REPORT, "fewer or equal SWAPs on all six completed circuits — five strictly fewer, ghz_8 equal at zero — and has higher or equal ESP on all six", path)
    say(README, "on the five completed A rows (QAOA-6, QFT-6, GHZ-8, QAOA-8, Random-8), CANDOR inserts fewer or equal SWAPs on all five — four strictly fewer, GHZ-8 equal at zero", path)
    q10, r8, q6, q8 = (lambda m, c=c: get(c, m) for c in ("qaoa_10", "rand_8", "qft_6", "qaoa_8"))
    w = lambda r: number(r["swaps"])
    say(REPORT, f"loses on rand_8 ({w(r8(A))} vs {w(r8(L1))}) and qaoa_10 ({w(q10(A))} vs {w(q10(L1))})", path)
    say(README, f"loses on Random-8 ({w(r8(A))} vs {w(r8(L1))}) and QAOA-10 ({w(q10(A))} vs {w(q10(L1))})", path)
    say(README, f"({w(q10(A))} vs {w(q10(L0))} SWAPs, ESP {u(q10(A)['esp'], 3)} vs {u(q10(L0)['esp'], 3)})", path)
    say(README, f"{w(q8(A))} SWAPs against {w(q8(L0))} (fair) and {w(q8(L1))} (default)", path)
    say(README, f"QFT-6 ({number(q6(L1)['depth'])} vs {number(q6(A)['depth'])}), Random-8 ({number(r8(L1)['depth'])} vs {number(r8(A)['depth'])}) and QAOA-10 ({number(q10(L1)['depth'])} vs {number(q10(A)['depth'])}, a fallback row)", path)
    say(README, f"On total depth CANDOR is clearly worse ({number(q6(A)['depth'])} against {number(q6(L0)['depth'])}); on two-qubit depth the two are tied at {number(q6(A)['depth_2q'])}", path)
    say(REPORT, f"on total depth CANDOR is clearly worse ({number(q6(A)['depth'])} against {number(q6(L0)['depth'])}), but on two-qubit depth the two tie at {number(q6(L0)['depth_2q'])}", path)
    say(README, f"actually ahead of SABRE there ({number(get('qft_6', 'A*-hop+comm')['depth_2q'])} against {number(q6(L0)['depth_2q'])})".replace("A*", "A"), path)
    status = Counter(r["unitary_check"] for r in rows(path))
    say(REPORT, f"{status['passed']} passed, {status['not-run']} not-run, {status['skipped']} skipped out of {len(rows(path))} rows", path)
    say(REPORT, f"unitary status, {len(rows(path))} rows, {len({r['method'] for r in rows(path)})} methods", path)
    done = sum(r["ok"] == "True" for r in rows(path) if r["method"] == "Qiskit-Lookahead-L1")
    say(REPORT, f"completing {done} of 7 rows", path)
    say(README, f"{done} of 7 rows completed", path)
    gains = [1 - float(get(c, A)["swaps"]) / float(get(c, "A*-noise")["swaps"]) for c in done_both(path)]
    say(REPORT, f"median {100 * median(gains):.1f}%, up to {100 * max(gains):.0f}% on qaoa_8, where commutation takes the count from {number(get('qaoa_8', 'A*-noise')['swaps'])} SWAPs to {number(get('qaoa_8', A)['swaps'])}", path)
    say(REPORT, f"median {100 * median(gains):.1f}%, and {number(get('qaoa_8', 'A*-noise')['swaps'])} SWAPs down to {number(get('qaoa_8', A)['swaps'])} on qaoa_8", path)
    from candor.pipeline import METHODS
    say(README, "The registry currently holds twelve methods", "candor/pipeline.py")
    assert len(METHODS) == 12


def done_both(path):
    ok = lambda c, m: pick(path, circuit=c, method=m)["fallback"] == "False"
    return [c for c in sorted({r["circuit"] for r in rows(path)}) if ok(c, "A*-noise+comm") and ok(c, "A*-noise") and float(pick(path, circuit=c, method="A*-noise")["swaps"]) > 0]


# ----------------------------------------------------------------- 34 circuits, 66 pairs
def week3():
    path = "results/week3/benchmark_set.corrected.csv"
    table = {(r["circuit"], r["calibration"], r["method"]): r for r in rows(path) if r["trivial"] == "False"}
    A, L0, L1 = "A*-noise+comm", "Qiskit-Sabre", "Qiskit-Sabre-L1"
    pairs = sorted({k[:2] for k in table})
    fell = {k for k in pairs if table[(*k, A)]["fallback"] == "True"}

    def split(keys, metric, better, other=L0):
        d = [float(table[(*k, A)][metric]) - float(table[(*k, other)][metric]) for k in keys]
        win = sum(x * better > 1e-12 for x in d)
        return win, sum(abs(x) <= 1e-12 for x in d), len(d) - win - sum(abs(x) <= 1e-12 for x in d)

    ratio = lambda keys: [float(table[(*k, A)]["swaps"]) / float(table[(*k, L0)]["swaps"]) for k in keys if float(table[(*k, L0)]["swaps"]) > 0]
    done = [k for k in pairs if k not in fell]
    for name, keys, tail in (("A completed", done, f" (n = {len(ratio(done))} defined ratios)"), ("A fell back to greedy", sorted(fell), ""), ("All", pairs, "")):
        w, e = split(keys, "swaps", -1), split(keys, "esp", 1)
        say(REPORT, f"| {name} | {len(keys)} | {w[0]} / {w[1]} / {w[2]} | {e[0]} / {e[1]} / {e[2]} | {median(ratio(keys)):.4f}{tail} |", path)
    a, f, ea, ef = split(done, "swaps", -1), split(fell, "swaps", -1), split(done, "esp", 1), split(fell, "esp", 1)
    say(REPORT, f"| SWAPs vs SABRE | {a[0]} win, {a[1]} tie, {a[2]} loss | {f[0]} win, {f[1]} tie, {f[2]} loss |", path)
    say(REPORT, f"| Predicted ESP vs SABRE | {ea[0]} win, {ea[1]} tie, {ea[2]} loss | {ef[0]} win, {ef[1]} tie, {ef[2]} loss |", path)
    say(REPORT, f"| Median SWAP ratio | {median(ratio(done)):.2f}\N{MULTIPLICATION SIGN} | {median(ratio(sorted(fell))):.2f}\N{MULTIPLICATION SIGN} |", path)
    say(REPORT, f"Across {len(pairs)} circuit–calibration pairs, A completed on {len(done)} and exhausted its node budget on {len(fell)}. Where it completed, CANDOR's median SWAP count is "
                f"{median(ratio(done)):.2f}\N{MULTIPLICATION SIGN} SABRE's; where it fell back to greedy, {median(ratio(sorted(fell))):.2f}\N{MULTIPLICATION SIGN}", path)
    say(REPORT, f"it loses on {f[2]} of {len(fell)} and inserts about {100 * (median(ratio(sorted(fell))) - 1):.0f}% more SWAPs than SABRE", path)
    say(REPORT, f"read as a {median(ratio(pairs)):.2f}\N{MULTIPLICATION SIGN} median", path)
    l1 = split(pairs, "swaps", -1, L1)
    say(REPORT, f"on the 66-pair set it wins {l1[0]}, ties {l1[1]} and loses {l1[2]}", path)
    nonzero = [r for r in rows(path) if r["method"] == A]
    fin, back = [r for r in nonzero if r["fallback"] == "False"], [r for r in nonzero if r["fallback"] == "True"]
    span = lambda rs, c: f"{min(int(r[c]) for r in rs)} to {max(int(r[c]) for r in rs)}"
    fam = lambda rs, order: ", ".join(f"{x} {sum(r['family'] == x for r in rs)}" for x in order)
    say(REPORT, f"| Rows (including the 2 trivial) | {len(fin)} | {len(back)} |", path)
    say(REPORT, f"| Two-qubit gate count, range | {span(fin, 'n_2q')} | {span(back, 'n_2q')} |", path)
    say(REPORT, f"| Logical qubits, range | {span(fin, 'n_qubits')} | {span(back, 'n_qubits')} |", path)
    say(REPORT, f"| Families | {fam(fin, ('random', 'qft', 'qaoa'))} | {fam(back, ('random', 'qaoa'))} |", path)
    at = lambda n: (sum(int(r["n_2q"]) == n for r in fin), sum(int(r["n_2q"]) == n for r in nonzero))
    assert at(24) == (4, 4) and at(30) == (2, 2) and at(15) == (0, 2) and at(23) == (0, 2) and at(28) == (1, 6) and max(int(r["n_2q"]) for r in fin) == 30, [at(n) for n in (24, 30, 15, 23, 28)]
    say(REPORT, "All 4 pairs at 24 two-qubit gates finished and both at 30 finished, while both at 15 and both at 23 fell back, and only 1 of 6 at 28 finished. Nothing above 30 two-qubit gates finished.", path)
    for name, on, off in (("Noise-aware", A, "A*-noise"), ("Hop-count only", "A*-hop+comm", "A*-hop")):
        keys = [k for k in pairs if table[(*k, on)]["fallback"] == table[(*k, off)]["fallback"] == "False"]
        d = [(float(table[(*k, on)]["swaps"]), float(table[(*k, off)]["swaps"])) for k in keys]
        fewer, equal, worse = sum(x < y for x, y in d), sum(x == y for x, y in d), sum(x > y for x, y in d)
        cut = [100 * (1 - x / y) for x, y in d if y > 0]
        say(REPORT, f"| {name} | {len(d)} | {fewer} | {equal} | {worse} | {mean(cut):.1f}% |", path)
        say(REPORT, f"| {name} | {len(d)} | {fewer} | {equal} | {worse} | {mean(cut):.1f}% | {min(cut):.0f}%–{max(cut):.0f}% |", path)
        if on == A:
            say(REPORT, f"fewer SWAPs on {fewer} of {len(d)} pairs, equal on {equal}, worse on none", path)
            say(REPORT, f"Fewer SWAPs on {fewer} of {len(d)} pairs, equal on {equal}, worse on none; mean reduction {mean(cut):.1f}%", path)
            say(REPORT, f"{equal} of {len(d)} pairs are exactly equal", path)
            first = len(d)
        else:
            say(REPORT, f"({fewer} of {len(d)}, {mean(cut):.1f}%)", path)
            say(REPORT, f"on any of the {first + len(d)} pairs across both cost functions", path)
    path = "results/week3/scaling_summary.corrected.csv"
    exact = {r["n_qubits"]: r for r in rows(path) if r["regime"] == "exact" and r["family"] in ("ALL", "all")}
    if exact:
        say(REPORT, ", ".join(f"{n} qubits {exact[n]['completed']} of {exact[n]['instances']}" for n in ("6", "8", "10", "12") if n in exact), path)


def scaling():
    path = "results/week3/scaling_summary.corrected.csv"
    exact = [r for r in rows(path) if r["regime"] == "exact"]
    by = {}
    for r in exact:
        if r["family"].lower() != "all" and r["n_qubits"].isdigit():
            by.setdefault(int(r["n_qubits"]), []).append((int(r["completed"]), int(r["instances"])))
    total = {n: tuple(map(sum, zip(*v))) for n, v in by.items()}
    say(REPORT, f"A completed on {sum(v[0] for v in total.values())} of {sum(v[1] for v in total.values())}", path)
    say(REPORT, f"6 qubits {total[6][0]} of {total[6][1]}, 8 qubits {total[8][0]} of {total[8][1]}, 10 qubits {total[10][0]} of {total[10][1]}, 12 qubits {total[12][0]} of {total[12][1]}", path)
    say(REPORT, f"{total[6][0]} of {total[6][1]} instances complete at 6 qubits, {total[12][0]} of {total[12][1]} at 12", path)


def structure():
    path = "results/week3/structure_summary.csv"
    r = next(r for r in rows(path) if (r["dataset"], r["gain"]) == ("structure_sweep", "primary"))
    low, high = s(r["ci95_low"], 4), s(r["ci95_high"], 4)
    say(REPORT, f"Spearman ρ = {s(r['spearman_rho'], 4)}, 95% interval {low} to {high}, {r['circuits']} circuits / {r['points']} points, {int(r['bootstrap_resamples']):,} cluster bootstrap resamples", path)
    say(REPORT, f"Spearman ρ {s(r['spearman_rho'])}, 95% interval {s(r['ci95_low'])} to {s(r['ci95_high'])}, {r['circuits']} circuits", path)
    say(REPORT, f"ρ = {s(r['spearman_rho'], 4)}, 95% interval {low} to {high}, {r['circuits']} circuits |", path)
    say(REPORT, f"ρ {s(r['spearman_rho'], 4)} [{low}, {high}], {r['circuits']} circuits", path)
    new, old = (rows(f"results/week3/structure_benchmark_correlation{x}.csv") for x in (".corrected", ""))
    path = "results/week3/structure_benchmark_correlation.corrected.csv"
    line = lambda r: f"{s(r['spearman_rho'], 4)} | {s(r['ci95_low'], 4)} to {s(r['ci95_high'], 4)} | {r['circuits']} / {r['points']} |"
    say(REPORT, f"| Pre-registered: A completed only | {line(new[0])}", path)
    kept = next(r for r in new if "fallback" in r["analysis"].lower() and r["points"] == "62")
    before = next(r for r in old if r["analysis"] == kept["analysis"])
    say(REPORT, f"| All non-trivial circuits, fallback rows kept | {line(kept)}", path)
    span = lambda r: f"{s(r['spearman_rho'], 4)} [{s(r['ci95_low'], 4)}, {s(r['ci95_high'], 4)}]"
    say(REPORT, f"published as {span(old[0])} and {span(before)}", "results/week3/structure_benchmark_correlation.csv")
    say(REPORT, f"ρ {span(new[0])} and {span(kept)}", path)


def noisy():
    path = "results/week3/noisy_simulation_summary.csv"
    for r in rows(path):
        print("  noisy:", {k: v for k, v in r.items() if k != "note"}) if "--show" in sys.argv else None
    names = [("completed A* only", "esp_MODEL", "| A completed | ESP (model) |"), ("completed A* only", "hellinger_SIMULATION", "| A completed | Hellinger (simulation) |")]
    for subset, metric, start in names:
        r = pick(path, subset=subset, metric=metric)
        middle = s(r["median_difference"], 6) if float(r["median_difference"]) else "0.0"
        say(REPORT, f"{start} {r['pairs']} | {r['qroute_higher']} | {r['equal']} | {r['sabre_higher']} | {middle} |", path)
    table = rows("results/week3/noisy_simulation.csv")
    say(REPORT, f"({len(table)} rows = {len({r['circuit'] for r in table})} circuits", "results/week3/noisy_simulation.csv")


# ----------------------------------------------------------------- 212 circuits
def larger():
    path, cells = "results/expanded_matrix/comparisons.csv", {}
    for r in rows(path):
        if r["sample"] != "original" and r["metric"] == "added_ops" and r["left"] == "A*-noise+comm":
            cells[r["right"], r["family"], r["search"]] = r
    wide = lambda r: max(("mean_low", "mean_high"), ("mean_low_by_problem", "mean_high_by_problem"), key=lambda p: float(r[p[1]]) - float(r[p[0]]))
    text = lambda r, p=None: f"{r['wins']} / {r['ties']} / {r['losses']} | {s(r['mean_diff'])} [{s(r['mean_low_by_problem'])}, {s(r['mean_high_by_problem'])}]"
    rates = {r["family"]: r for r in rows("results/expanded_matrix/fallback_rates.csv") if r["sample"] != "original" and r["n_qubits"] in ("all", "ALL", "")}
    share = lambda r: 100 * int(r["greedy_fallback"]) / int(r["rows"])     # the file's own rate is already rounded
    keys = sorted({k[0] for k in cells})
    sabre, tket = next(k for k in keys if "decay" in k), "TKET-swap"
    for family, name in (("qaoa", "QAOA"), ("random", "Random"), ("ALL", "All, with QFT")):
        for search, start in (("finished", f"| {name} | {share(rates[family]):.1f}% | finished |"), ("fallback", "| | | fallback |")):
            say(REPORT, f"{start} {text(cells[sabre, family, search])} | {text(cells[tket, family, search])} |", path)
    a, b = cells[sabre, "ALL", "finished"], cells[tket, "ALL", "finished"]
    say(REPORT, f"better / equal / worse than SABRE's on {a['wins']} / {a['ties']} / {a['losses']} pairs and t|ket⟩'s on {b['wins']} / {b['ties']} / {b['losses']}", path)
    say(REPORT, f"{a['wins']} wins, {a['ties']} ties and {a['losses']} loss against SABRE, and {b['wins']}, {b['ties']} and {b['losses']} against t|ket⟩, over {a['pairs']} pairs", path)
    moved = [r for r in rows("results/expanded_matrix/changes.csv")]
    could = [r for r in moved if float(r["width_before"] or 0) > 0 or float(r["width_after"] or 0) > 0] if moved else []
    say(REPORT, f"Intervals narrowed on {sum(r['narrower'] == 'True' for r in moved)} of", "results/expanded_matrix/changes.csv")
    finished = rates["ALL"]
    say(REPORT, f"Finishes on {100 - share(finished):.1f}% of {finished['rows']} rows", "results/expanded_matrix/fallback_rates.csv")


def excess():
    path = "results/fallback_analysis/excess_by_class.csv"
    share = {}
    for r in rows(path):
        if r["family"] == "ALL" and r["n_qubits"] == "all":
            share["t" if "ket" in r["baseline"] else "s", r["search"]] = 100 * float(r["share_of_total_excess"])
    say(REPORT, f"They hold {share['s', 'fallback']:.0f}% of the excess over SABRE and {share['t', 'fallback']:.0f}% of the excess over t|ket⟩. The rows where the search finished hold "
                f"{MINUS}{-share['s', 'finished']:.0f}% and {MINUS}{-share['t', 'finished']:.0f}%", path)
    h = pick("results/fallback_analysis/handover_summary.csv", family="ALL", n_qubits="all")
    say(REPORT, f"a state with {100 * float(h['search_gate_share']):.0f}% of the two-qubit gates done, although its open list holds one with {100 * float(h['furthest_open_gate_share']):.0f}% done, "
                f"and greedy then adds {float(h['swaps_per_gate_greedy']):.2f} SWAPs per gate against SABRE's {float(h['swaps_per_gate_sabre']):.2f}", "results/fallback_analysis/handover_summary.csv")
    g = {(r["comparison"], r["rows"]): r for r in rows("results/fallback_analysis/greedy_alone_summary.csv")}
    r = g["greedy alone minus SABRE-L0-decay", "completed"]
    say(REPORT, f"gives {r['wins']} wins, {r['ties']} ties and {r['losses']} losses against Qiskit-Sabre-L0-decay; with it on, 13 / 16 / 0", "results/fallback_analysis/greedy_alone_summary.csv")
    best = next(r for r in rows("results/fallback_experiment/summary.csv") if r["configuration"] == "hop_best-finish")
    say(REPORT, f"Greedy itself still adds {float(best['greedy_swaps_per_gate']):.2f} SWAPs per gate against SABRE's {float(h['swaps_per_gate_sabre']):.2f}", "results/fallback_experiment/summary.csv")
    say(REPORT, f"It costs {100 * (float(best['routing_time_ratio']) - 1):.0f}% more routing time", "results/fallback_experiment/summary.csv")
    old = next(r for r in rows("results/fallback_experiment/summary.csv") if r["configuration"] == "hop_lowest-h")
    say(REPORT, f"| All, before the change | 418 | {s(old['all_vs_sabre'])} [{s(old['all_vs_sabre_low'])}, {s(old['all_vs_sabre_high'])}] | {s(old['all_vs_tket'])} [{s(old['all_vs_tket_low'])}, {s(old['all_vs_tket_high'])}] |", "results/fallback_experiment/summary.csv")
    say(README, f"Until 26 December 2026 a weaker fallback was used. With it CANDOR averaged {float(old['all_vs_sabre']):.2f} more SWAPs than SABRE and {float(old['all_vs_tket']):.2f} more than t|ket⟩", "results/fallback_experiment/summary.csv")


def cost_function():
    path = "results/cost_function/comparisons.csv"
    r = pick(path, left="beta10", right="beta0", sample="all circuits", family="qaoa", rows="both finished", metric="esp")
    text = f"{s(r['median_diff'], 4)} [{s(r['median_low'], 4)}, {s(r['median_high'], 4)}]"
    say(REPORT, f"the median gain in predicted success is {text}", path)
    c = pick("results/cost_function/completion.csv", family="ALL", n_qubits="all")
    say(REPORT, f"β = 0 finishes more searches: {c['finished_beta0']} of {c['pairs']} against {c['finished_beta10']}", "results/cost_function/completion.csv")
    c = pick("results/c1/completion.csv", family="ALL", n_qubits="all")
    say(REPORT, f"saves about {100 * (1 - float(c['median_expanded_ratio'])):.0f}% of the states, and finishes {c['finished_new']} searches of {c['pairs']} instead of {c['finished_old']}", "results/c1/completion.csv")
    same = [r for r in rows(path) if r["left"] == "beta10" and r["right"] == "beta0" and r["family"] == "ALL" and r["rows"] == "both finished" and r["metric"] == "swaps" and r["sample"] == "all circuits"]
    if same:
        say(README, f"on {same[0]['ties']} of {same[0]['pairs']} pairs where the search finishes with and without the noise term, the SWAP count is the same", path)


def frozen():
    path = "results/freeze_v0.2/headline.csv"
    get = lambda b, where, family="ALL", n="all", metric="swaps": pick(path, baseline=b, metric=metric, calibration="both", rows=where, family=family, n_qubits=n)
    for name, where in (("All pairs", ("all",)), ("Search finished", ("finished",)), ("Fallback", ("fallback",)), ("QAOA", ("all", "qaoa")), ("Random", ("all", "random")), ("Random, 10 qubits", ("all", "random", "10"))):
        a, b = get("SABRE", *where), get("t|ket>", *where)
        wtl = lambda r: f"{r['wins']} / {r['ties']} / {r['losses']}"
        other = {"All pairs": "All, frozen", "Fallback": "Fallback, frozen", "QAOA": "QAOA, frozen", "Random": "Random, frozen", "Random, 10 qubits": "Random, 10 qubits, frozen"}.get(name, name)
        say(REPORT, f"| {other} | {a['pairs']} | {s(a['mean'])} {ci(a, 'mean')}, {wtl(a)} | {s(b['mean'])} {ci(b, 'mean')}, {wtl(b)} |", path)
    a, b, own, own_random = get("SABRE", "all"), get("t|ket>", "all"), get("SABRE, own placement", "all"), get("SABRE, own placement", "all", "random")
    say(REPORT, f"The development set gave {-float(a['mean']):.2f} and {-float(b['mean']):.2f}", path)
    say(REPORT, f"CANDOR averages {s(own['mean'])} {ci(own, 'mean')} over all pairs, and {s(own_random['mean'])} {ci(own_random, 'mean')} on random circuits", path)
    fb = get("SABRE", "fallback")
    big = get("SABRE", "fallback", "random", "10")
    say(REPORT, f"level with SABRE on average ({s(fb['mean'])} {ci(fb, 'mean')}), but random circuits at 10 qubits need {float(big['mean']):.2f} more SWAPs {ci(big, 'mean')}", path)


def fairness():
    """The headline and its limits. The full tables are generated by scripts/fairness_tables.py and checked by their own test."""
    import fairness_tables as t
    F, D, path = "fresh", "development", "results/fairness/fresh_comparisons.csv"
    everywhere = (README, REPORT)
    for table in (t.summary(), t.headline()):
        for line in table:
            if "[" in line and "CI" not in line:
                say(everywhere, line, path)
    m = lambda r, name="swaps_mean", places=2: f"{abs(float(r[name])):.{places}f}"
    span = lambda r, name="swaps_mean", places=2: t.value(r, name, places).split(" ", 1)[1]
    a, b, own = t.get(F, "CANDOR - SABRE"), t.get(F, "CANDOR - t|ket>"), t.get(F, t.OWN)
    say(REPORT, f"averages {m(a)} fewer SWAPs than SABRE {span(a)} and {m(b)} fewer than t|ket⟩ {span(b)}", path)
    say(REPORT, f"SABRE wins on SWAPs, by {m(own)} per circuit {span(own)}", path)
    say(README, f"SABRE wins on SWAPs, by {m(own)} on average", path)
    say(README, f"CANDOR's predicted success is still {m(own, 'esp_mean', 3)} higher {span(own, 'esp_mean', 4)}", path)
    say(REPORT, f"CANDOR's is {m(own, 'esp_mean', 4)} higher {span(own, 'esp_mean', 4)}", path)
    say(REPORT, f"On the larger fresh test set SABRE is ahead by {m(own)} SWAPs {span(own)}", path)
    time, k5 = t.get(F, "CANDOR - SABRE, same time per pair"), t.get(F, "CANDOR k=5 - SABRE trials=5")
    say(REPORT, f"It stays ahead when SABRE gets the same time ({t.value(time)}). With 5 candidates each the lead is not resolved ({t.value(k5)})", path)
    done = t.get(F, "CANDOR - SABRE", ("finished", "ALL", "all", ""))
    say(REPORT, f"{done['swaps_wins']} wins, {done['swaps_ties']} ties and {done['swaps_losses']} losses against SABRE", path)
    fallback = t.get(F, "CANDOR - SABRE", ("fallback", "ALL", "all", ""))
    say(README, f"That happens on {fallback['pairs']} of the {a['pairs']} pairs", path)
    gap = {r["comparison"]: r for r in t.rows("selection_bias") if (r["rows"], r["family"], r["n_qubits"]) == ("all", "ALL", "all")}
    g, h = gap["CANDOR - SABRE"], gap["CANDOR - t|ket>"]
    say(README, f"The gap between the two sets is {s(g['gap_swaps'])} SWAPs {ci(g, 'gap_swaps')}", "results/fairness/selection_bias.csv")
    say(REPORT, f"The gap to the development set is {s(g['gap_swaps'])} SWAPs {ci(g, 'gap_swaps')} against SABRE and {s(h['gap_swaps'])} {ci(h, 'gap_swaps')} against t|ket⟩", "results/fairness/selection_bias.csv")
    seeds = rows("results/fresh_set/seed_list.csv")
    graphs = [r["problem_in_development_set"] == "True" for r in seeds if r["family"] == "qaoa"]
    say(README, f"({sum(graphs)} of {len(graphs)}) repeat a structure from there", "results/fresh_set/seed_list.csv")
    say(REPORT, f"{sum(graphs)} of the {len(graphs)} QAOA graphs repeat a structure", "results/fresh_set/seed_list.csv")
    old = rows("results/expanded_matrix/seed_list.csv")
    say(README, f"another {len(old)} circuits ({len({r['group'] for r in rows('results/cost_function/config_beta0.csv')})} distinct problems)", "results/expanded_matrix/seed_list.csv")
    say(README, f"{sum(r['same_circuit_in_development_set'] == 'False' for r in seeds)} of the circuits come from new random seeds", "results/fresh_set/seed_list.csv")
    path = "results/fairness/fresh_effort.csv"
    e = {(r["router"], r["setting"]): r for r in rows(path)}
    ours, theirs = e["candor", "k=100"], e["sabre", "trials=5"]
    factor = float(ours["median_seconds"]) / float(theirs["median_seconds"])
    say(README, f"a median of {float(ours['median_seconds']):.2f} s per circuit and SABRE {1000 * float(theirs['median_seconds']):.1f} ms, a factor of {factor:.0f}", path)
    say(REPORT, f"a median of {float(ours['median_seconds']):.2f} s against SABRE's {1000 * float(theirs['median_seconds']):.1f} ms, a factor of {factor:.0f}", path)
    say(REPORT, f"CANDOR needs {factor:.0f} times SABRE's median routing time", path)
    say(REPORT, f"the search takes {factor:.0f} times SABRE's median time", path)
    filled = median(int(r["effort"]) for r in rows("results/fairness/fresh_equal_time.csv") if (r["router"], r["rule"], r["trivial"]) == ("sabre", "one budget", "False"))
    say(REPORT, f"SABRE gains {float(theirs['mean_swaps']) - float(e['sabre', 'trials=100']['mean_swaps']):.2f} SWAPs from 5 to 100 trials and almost nothing from the {round(filled, -3):,.0f} trials", path)
    path = "results/fairness/fresh_comparisons.csv"
    ours, theirs = t.get(F, "SABRE's placement - CANDOR's placement, CANDOR routing"), t.get(F, "SABRE's placement - CANDOR's placement, SABRE routing")
    say(REPORT, f"it saves CANDOR {m(ours)} SWAPs and SABRE {m(theirs)}", path)
    say(REPORT, f"SABRE's placement is worth {m(theirs)} SWAPs to SABRE and {m(ours)} to CANDOR. It ignores error rates and lowers CANDOR's predicted success by {m(ours, 'esp_mean', 4)}", path)
    gone = t.get(F, t.INTERACTION[0][1])
    say(REPORT, f"most of our routing advantage, by {m(gone)} {span(gone)}", path)
    shared = "CANDOR - SABRE, both from SABRE's placement"
    say(REPORT, f"CANDOR still wins on QAOA ({t.value(t.get(F, shared, t.QAOA))}) and loses on random circuits ({t.value(t.get(F, shared, t.RANDOM))})", path)
    say(REPORT, f"From SABRE's placement it is gone ({t.value(t.get(F, shared))})", path)
    f, tk, noise, before = t.get(F, "F - U"), t.get(F, "T1 - T0"), t.get(F, "beta 10 - beta 0, k=100"), t.get(D, "beta 10 - beta 0, k=100")
    say(REPORT, f"gains {m(f, 'esp_mean', 4)} in predicted success from the error rates {span(f, 'esp_mean', 4)}. t|ket⟩'s own noise-aware placement gains {m(tk, 'esp_mean', 4)} {span(tk, 'esp_mean', 4)}. "
                f"The noise term in the routing cost gains {m(noise, 'esp_mean', 4)} {span(noise, 'esp_mean', 4)} and costs {m(noise)} SWAPs. On the development set it gained {m(before, 'esp_mean', 4)} {span(before, 'esp_mean', 4)}", path)
    say(REPORT, f"In a scored placement they add {m(f, 'esp_mean', 4)} to the predicted success {span(f, 'esp_mean', 4)}, and in the routing cost {m(noise, 'esp_mean', 4)} {span(noise, 'esp_mean', 4)}, at the price of {m(noise)} SWAPs", path)
    say(REPORT, f"It costs {m(noise)} per circuit on the fresh test set and raises the predicted success by {m(noise, 'esp_mean', 4)}", path)
    say(README, f"Error rates help more when choosing the placement than in the routing: {t.value(f, 'esp_mean')} in predicted success", path)
    off = t.get(F, "beta 0 - SABRE")
    say(README, f"Switched off (β = 0), CANDOR's lead over SABRE is larger: {s(off['swaps_mean'])} against {s(a['swaps_mean'])}. The cost raises predicted success by {m(noise, 'esp_mean', 4)} {span(noise, 'esp_mean', 4)}, "
                f"and by {m(before, 'esp_mean', 4)} {span(before, 'esp_mean', 4)} on the development set", path)
    deep, wide = t.get(F, "CANDOR - SABRE", t.QAOA), t.get(F, "CANDOR - SABRE", t.RANDOM)
    say(README, f"Depth improves on QAOA only: {m(deep, 'depth_mean', 1)} fewer layers than SABRE on average {span(deep, 'depth_mean')}. On random circuits CANDOR needs {m(wide, 'depth_mean', 1)} more {span(wide, 'depth_mean')}", path)


# ----------------------------------------------------------------- hardware
def hardware():
    jobs = ("dcing41kg2os73eju370", "dcj6uue3bgfs73dols90", "dckkn6hkg2os73emh2v0")
    table = {(j, r["circuit"], r["router"]): r for j in jobs for r in rows(f"results/hardware/{j}_fidelity.csv")}
    routers = sorted({k[2] for k in table})
    diff = next((x for x in routers if "minus" in x.lower() or " - " in x), None)
    a, b = "A*-noise+comm", next(x for x in routers if x.startswith("Qiskit-Sabre") and "minus" not in x.lower())
    circuits = ("qaoa_8", "rand_6_s1000", "rand_6_s1005", "qaoa_6", "rand_8", "rand_7_s1006")
    spread = {n: {(r["circuit"], r["quantity"]): r for r in rows(f"results/hardware/{f}")} for n, f in ((0, "day1_vs_day2_hardware.csv"), (1, "day2_vs_day3_hardware.csv"))}
    up = clear = down = 0
    for c in circuits:
        say(REPORT, f"| {c} | " + " | ".join(" → ".join(f"{float(table[j, c, r]['hellinger_fidelity']):.6f}" for j in jobs) for r in (a, b)) + " |", "results/hardware/*_fidelity.csv")
        cells = []
        for j in jobs:
            if diff:
                d, low, high = (float(table[j, c, diff][k]) for k in ("hellinger_fidelity", "ci95_low", "ci95_high"))
                cells.append(f"{s(d, 6)} [{s(low, 6)}, {s(high, 6)}]")
            else:
                d = float(table[j, c, a]["hellinger_fidelity"]) - float(table[j, c, b]["hellinger_fidelity"])
                low = high = 0
            up += d > 0; clear += low > 0; down += high < 0
        for n in (0, 1):
            q = next(r for (name, quantity), r in spread[n].items() if name == c and quantity not in (a, b) and "Sabre-L0" not in quantity and r["change_ci95_low"])
            cells.append(f"{s(q['change_b_minus_a'], 6)} [{s(q['change_ci95_low'], 6)}, {s(q['change_ci95_high'], 6)}]")
        if diff:
            say(REPORT, f"| {c} | " + " | ".join(cells) + " |", "results/hardware/*_fidelity.csv, day*_hardware.csv")
    if diff:
        say(REPORT, f"higher in {up} of 18 circuit-run pairs", "results/hardware/*_fidelity.csv")
        say(REPORT, f"in CANDOR's favour: {clear} of 18", "results/hardware/*_fidelity.csv")
        say(REPORT, f"in SABRE's favour: {down} of 18", "results/hardware/*_fidelity.csv")
        say(REPORT, f"The remaining {18 - clear - down} of 18", "results/hardware/*_fidelity.csv")
    summary = next(r for r in rows("results/hardware/prediction_check.csv") if r["spearman_rho"])
    p = next(v for k, v in summary.items() if "permutation" in k and v)
    say(REPORT, f"Spearman ρ = {float(summary['spearman_rho']):.4f}, bootstrap 95% interval [{s(summary['bootstrap_ci95_low'], 4)}, {s(summary['bootstrap_ci95_high'], 4)}], exact permutation p = {float(p):.4f}", "results/hardware/prediction_check.csv")
    say(REPORT, f"ρ = {float(summary['spearman_rho']):.4f}, 95% interval [{s(summary['bootstrap_ci95_low'], 4)}, {s(summary['bootstrap_ci95_high'], 4)}], permutation p = {float(p):.4f}", "results/hardware/prediction_check.csv")
    r7 = pick("results/hardware/prediction_check.csv", circuit="rand_7_s1006")
    say(REPORT, f"predicted {s(r7['predicted_esp_difference_MODEL'], 6)} against a measured {s(r7['hardware_difference_mean'], 6)}", "results/hardware/prediction_check.csv")
    gap = rows("results/restriction_gap.csv")
    same = sum(int(r["gap_swaps"]) == 0 and r["status"] == "ok" for r in gap)
    say(README, f"0 extra SWAPs on {same} of {len(gap)} instances of 5 to 9 qubits", "results/restriction_gap.csv")
    say(REPORT, f"identical SWAP count to the unrestricted optimum in {same} of {len(gap)} cases", "results/restriction_gap.csv")
    assert len({r["device"] for r in gap}) == 5


def original_rows():
    path = "results/fallback_analysis/headline_split.csv"
    for name, where in (("Search finished", "completed"), ("Greedy fallback", "greedy_fallback"), ("All", "all_non_trivial")):
        r = pick(path, baseline="Qiskit-Sabre-L0-decay", metric="swaps", rows=where)
        zero = lambda v: "0.00" if float(v) == 0 else s(v)
        say(README, f"| {name} | {r['pairs']} ({r['circuits']}) | {r['wins']} / {r['ties']} / {r['losses']} | {zero(r['median_diff'])} [{zero(r['median_ci95_low'])}, {zero(r['median_ci95_high'])}] | "
                    f"{s(r['mean_diff'])} [{s(r['mean_ci95_low'])}, {s(r['mean_ci95_high'])}] |", path)
    r = pick(path, baseline="Qiskit-Sabre-L0-ownlayout", metric="swaps", rows="completed")
    say(README, f"SABRE picks its own placement: {r['wins']} / {r['ties']} / {r['losses']} on the finished rows", path)
    say(REPORT, f"when SABRE chooses its own placement: {r['wins']} wins, {r['ties']} ties and {r['losses']} losses on the pairs where the search completed", path)
    r = pick(path, baseline="Qiskit-Sabre-L1", metric="swaps", rows="all_non_trivial")
    say(REPORT, f"on the 66-pair set it wins {r['wins']}, ties {r['ties']} and loses {r['losses']}", path)
    path = "results/fallback_analysis/fallback_rates.csv"
    get = lambda f, family: pick(path, source_file=f, method="A*-noise+comm", weight="1.0", family=family)
    cell = lambda r: f"{r['greedy_fallback']}/{r['rows']}"
    a, b = (lambda x: get("results/sabre_matrix/config_qroute.csv", x)), (lambda x: get("results/results.csv", x))
    rate = lambda r: f"{100 * int(r['greedy_fallback']) / int(r['rows']):.1f}%"
    say(README, f"| Original 68 rows | {cell(a('qaoa'))} | {cell(a('qft'))} | - | {cell(a('random'))} | {cell(a('ALL'))} ({rate(a('ALL'))}) |", path)
    say(README, f"| The tables below | {cell(b('qaoa'))} | {cell(b('qft'))} | {cell(b('ghz'))} | {cell(b('random'))} | {cell(b('ALL'))} ({rate(b('ALL'))}) |", path)
    say(README, f"happens on {a('ALL')['greedy_fallback']} of {a('ALL')['rows']} rows, or {rate(a('ALL'))}", path)
    g = [r for r in rows("results/fallback_analysis/greedy_alone.csv") if r["astar_outcome"] == "greedy_fallback"]
    say(REPORT, f"uses fewer SWAPs than search-then-greedy on {sum(float(r['greedy_alone_swaps']) < float(r['candor_swaps']) for r in g)} of {len(g)}", "results/fallback_analysis/greedy_alone.csv")
    path = "results/week3/scaling_summary.corrected.csv"
    r = pick(path, regime="exact", family="all", n_qubits="pooled")
    old = pick("results/week3/scaling_summary.csv", regime="exact", family="all", n_qubits="pooled")
    say(REPORT, f"the median SWAP ratio against SABRE is {float(r['completed_swap_ratio_median']):.2f}; across all instances, {float(r['all_swap_ratio_median']):.3f} (published as {float(old['all_swap_ratio_median']):.3f} before K-32)", path)
    bounded = [r for r in rows(path) if r["regime"] == "bounded" and r["family"] != "all"]
    say(REPORT, "every bounded-regime row shows 0 completed of 6", path)
    assert bounded and all((r["completed"], r["instances"]) == ("0", "6") for r in bounded)
    path = "results/week3/noisy_simulation_summary.csv"
    f = pick(path, subset="A* fallback rows only (greedy completion)", metric="esp_MODEL")
    say(REPORT, f"| A fell back | ESP (model) | {f['pairs']} | {f['qroute_higher']} | {f['equal']} | {f['sabre_higher']} | {MINUS}{-float(f['median_difference']):.6f} |", path)
    r = next(r for r in rows(path) if r["subset"].startswith("completed A* only, uniform"))
    say(REPORT, f"| A completed, excluding uninformative rows | Hellinger | {r['pairs']} | {r['qroute_higher']} | {r['equal']} | {r['sabre_higher']} | {s(r['median_difference'], 6)} |", path)
    r = next(r for r in rows(path) if r["metric"].startswith("ESP and Hellinger"))
    say(REPORT, f"agree on which router is higher in {r['qroute_higher']} of {r['pairs']} completed pairs", path)


def own_placement():
    path = "results/expanded_matrix/comparisons.csv"
    found = [r for r in rows(path) if r["sample"] != "original" and r["metric"] == "added_ops" and r["family"] == "random" and r["search"] == "finished" and r["left"] == "A*-noise+comm" and r["right"] == "Qiskit-Sabre-L0-ownlayout"]
    r = found[0]
    say(REPORT, f"beats CANDOR even on finished searches: {r['wins']} / {r['ties']} / {r['losses']}, mean {s(r['mean_diff'])} [{s(r['mean_low'])}, {s(r['mean_high'])}]", path)
    r = next(r for r in rows(path) if r["sample"] != "original" and r["metric"] == "added_ops" and r["family"] == "ALL" and r["search"] == "all" and {r["left"], r["right"]} == {"TKET-swap", "Qiskit-Sabre-L0-decay"})
    say(REPORT, f"SABRE averaged {abs(float(r['mean_diff'])):.2f} fewer added SWAPs", path)


def noise_term():
    path = "results/cost_function/comparisons.csv"
    get = lambda left: next(r for r in rows(path) if r["left"] == left and r["right"] == "t" and r["sample"] == "all circuits" and r["family"] == "qaoa" and r["rows"] == "all" and r["metric"] == "swaps")
    say(REPORT, f"The mean SWAP difference is {s(get('beta10')['mean_diff'])} with it and {s(get('beta0')['mean_diff'])} without", path)


def hardware_details():
    c = json.load(open(os.path.join(ROOT, "results/hardware/calibration_compare_day2_execution_vs_day3_execution.json"), encoding="utf-8"))
    two = c["two_qubit"]
    again = [x["error_b"] for x in two["restamped_with_new_date"]]
    worst = next(x["error_b"] for x in c["used_couplers"]["circuits"]["rand_7_s1006"]["couplers"] if x["coupler"] == "102-103")
    say(REPORT, f"{worst:.6f} — about {round(worst / median(again), -1):.0f} times the median of {median(again):.6f} over the {len(again)} re-measured values", "calibration_compare_day2_execution_vs_day3_execution.json")
    say(REPORT, f"{two['changed']} of {two['compared']} reported CZ errors changed", "calibration_compare_day2_execution_vs_day3_execution.json")
    r = json.load(open(os.path.join(ROOT, "results/hardware/dckkn6hkg2os73emh2v0_resources.json"), encoding="utf-8"))["circuits"]["rand_7_s1006"]
    a, b = r["A*-noise+comm"], r["Qiskit-Sabre"]
    source = "dckkn6hkg2os73emh2v0_resources.json"
    say(REPORT, f"| Crossings of coupler 102-103 | {a['couplers']['102-103']} | {b['couplers']['102-103']} |", source)
    say(REPORT, f"| Total two-qubit gates | {a['two_qubit_gates']} | {b['two_qubit_gates']} |", source)
    say(REPORT, f"| Native depth | {a['native_depth']} | {b['native_depth']} |", source)
    for jobs, name in ((("dcing41kg2os73eju370", "dcj6uue3bgfs73dols90"), "1 and 2"), (("dckkn6hkg2os73emh2v0",), "3")):
        used = {j: sorted({q for c in json.load(open(os.path.join(ROOT, f"results/hardware/{j}_resources.json"), encoding="utf-8"))["circuits"].values() for x in ("A*-noise+comm", "Qiskit-Sabre") for q in c[x]["qubits"]}) for j in jobs}
        assert len({tuple(v) for v in used.values()}) == 1
        say(REPORT, f"| {name} | {', '.join(map(str, used[jobs[0]]))} |", "results/hardware/*_resources.json")
    f = {r["router"]: r for r in rows("results/hardware/dckkn6hkg2os73emh2v0_fidelity.csv") if r["circuit"] == "rand_7_s1006"}
    a, b = f["A*-noise+comm"], f["Qiskit-Sabre"]
    say(REPORT, f"Predicted ESP favoured CANDOR, {float(a['predicted_esp_model']):.6f} against {float(b['predicted_esp_model']):.6f}; the hardware favoured SABRE, {float(a['hellinger_fidelity']):.6f} against {float(b['hellinger_fidelity']):.6f}", "dckkn6hkg2os73emh2v0_fidelity.csv")
    jobs = [json.loads(line) for line in open(os.path.join(ROOT, "results/hardware/jobs.jsonl"), encoding="utf-8")]
    ids = " ".join(json.dumps(j) for j in jobs)
    for job, start in (("dcing41kg2os73eju370", "2026-12-18 18:14:39"), ("dcj6uue3bgfs73dols90", "2026-12-19 11:50:16"), ("dckkn6hkg2os73emh2v0", "2026-12-21 15:53:58")):
        assert job in ids and start.replace(" ", "T") in ids, (job, start)
        say(REPORT, f"| {job} | {start} |", "results/hardware/jobs.jsonl")


def pilot():
    """The withdrawn tables, against the superseded results.csv in the repository root."""
    get = lambda c, m: pick("results.csv", circuit=c, method=m)
    names = {"qaoa_6": ("QAOA Max-Cut", 6), "qaoa_8": ("QAOA Max-Cut", 8), "qaoa_10": ("QAOA Max-Cut", 10), "qft_5": ("QFT", 5), "qft_6": ("QFT", 6), "ghz_8": ("GHZ State", 8), "rand_8": ("Random 2Q", 8)}
    percent = lambda r: f"{100 * float(r['esp']):.1f}%"
    for c in names:
        a, greedy = get(c, "A*-noise+comm"), get(c, "Greedy")
        cells = " | ".join(number(get(c, m)["swaps"]) for m in ("Greedy", "A*-hop", "A*-noise", "A*-noise+comm"))
        say(README, f"| {cells} | {percent(greedy)} | {percent(a)} |", "results.csv (superseded)")


def remaining():
    path = "results/optimality_check/matched_order.csv"
    m = [r for r in rows(path) if r["agree"]]
    q = [r for r in rows(path) if r["layout"] == "qmap" and r["rule"] == "written"]
    assert all(r["agree"] == "True" for r in m)
    say(README, f"matched an exact reference on {len(m)} of {len(m)} comparisons", path)
    say(REPORT, f"{len(m)} of {len(m)} against an independent exact search", path)
    say(REPORT, f"{sum(r['candor_swaps'] == r['qmap_swaps'] for r in q)} of {len(q)} against MQT QMAP's exact mapper", path)
    old = [r["published"] for r in rows(CORRECTED) if r["source_file"] == "results/week3/benchmark_set.csv" and r["comparison"] == "CANDOR vs Qiskit-Sabre" and r["statistic"] == "wins/ties/losses"][:3]
    spaced = [x.replace("/", " / ") for x in old]
    say(REPORT, f"The published values were {spaced[0]}, {spaced[1]} and {spaced[2]}", CORRECTED)
    path = "results/fallback_experiment/summary.csv"
    before = next(r for r in rows(path) if r["configuration"] == "hop_lowest-h")
    say(REPORT, f"Before that change CANDOR averaged {float(before['all_vs_sabre']):.2f} more SWAPs than SABRE", path)
    path = "results/week3/structure_benchmark_correlation.corrected.csv"
    r = {r["analysis"].split()[1].rstrip(":"): (float(r["commuting_fraction_min"]), float(r["commuting_fraction_max"])) for r in rows(path)[2:]}
    say(REPORT, f"qaoa {r['qaoa'][0]}, qft {r['qft'][0]:.4f}–{r['qft'][1]:.4f}, random {r['random'][0]}–{r['random'][1]:.4f}", path)
    path = "results/week3/benchmark_set.corrected.csv"
    back = [r for r in rows(path) if r["method"] == "A*-noise+comm" and r["fallback"] == "True" and r["trivial"] == "False"]
    say(REPORT, f"({sum(r['family'] == 'random' for r in back)} of {len(back)})", path)
    path = "results/hardware/day2_vs_day3_hardware.csv"
    r = next(r for r in rows(path) if r["circuit"] == "rand_7_s1006" and r["quantity"] not in ("A*-noise+comm", "Qiskit-Sabre") and r["change_ci95_low"])
    times = abs(float(r["change_b_minus_a"])) / ((float(r["change_ci95_high"]) - float(r["change_ci95_low"])) / 2)
    say(REPORT, f"rand_7_s1006 by about {times:.0f} times its shot-noise interval", path)
    a, b = (next(r for r in rows(path) if r["circuit"] == "rand_7_s1006" and r["quantity"] == x) for x in ("A*-noise+comm", "Qiskit-Sabre"))
    say(REPORT, f"CANDOR lost about {float(a['change_b_minus_a']) / float(b['change_b_minus_a']):.1f} times as much", path)
    path = "results/hardware/calibration_compare_day2_execution_vs_day3_execution.json"
    c = json.load(open(os.path.join(ROOT, path), encoding="utf-8"))
    middle = median(x["error_b"] for x in c["two_qubit"]["restamped_with_new_date"])
    others = [x["error_b"] for x in c["used_couplers"]["circuits"]["rand_7_s1006"]["couplers"] if x["coupler"] != "102-103"]
    say(REPORT, f"within a factor of about {max(max(x / middle, middle / x) for x in others):.1f} of the median", path)
    broken = sorted({tuple(sorted(x["qubits"])) for x in c["two_qubit"]["restamped_with_new_date"] if x["error_b"] >= 0.99})
    names = [f"{a}-{b}" for a, b in broken]
    say(REPORT, f"couplers {', '.join(names[:-1])} and {names[-1]} each report a two-qubit error of 0.999", path)
    path = "results/freeze_v0.2/headline.csv"
    r = pick(path, baseline="SABRE", metric="swaps", calibration="both", rows="fallback", family="random", n_qubits="all")
    o = pick("results/expanded_matrix/comparisons.csv", left="A*-noise+comm", right="Qiskit-Sabre-L0-decay", metric="added_ops", sample="enlarged", family="random", search="fallback")
    say(REPORT, f"those runs lost to SABRE on {o['losses']} of {o['pairs']} random pairs, by about {float(o['mean_diff']):.0f} SWAPs on average. The improved fallback (section 7.10) cuts that to about {float(r['mean']):.0f} SWAP", path)
    e = pick("results/expanded_matrix/comparisons.csv", left="A*-noise+comm", right="Qiskit-Sabre-L0-decay", metric="esp", sample="enlarged", family="ALL", search="finished")
    w = pick("results/expanded_matrix/comparisons.csv", left="A*-noise+comm", right="Qiskit-Sabre-L0-decay", metric="added_ops", sample="enlarged", family="ALL", search="finished")
    say(REPORT, f"on {w['pairs']} completed pairs it loses {w['losses']} on SWAPs and {e['losses']} on predicted ESP", "results/expanded_matrix/comparisons.csv")
    h = next(r for r in rows("results/fallback_analysis/handover.csv") if r["circuit"] == "qaoa_10" and r["calibration"] == "0")
    say(REPORT, f"it had {number(h['swaps'])} SWAPs, depth {h['depth']} and ESP {float(h['esp']):.3f}", "results/fallback_analysis/handover.csv")
    say(README, f"this row had {number(h['swaps'])} SWAPs, depth {h['depth']} and ESP {float(h['esp']):.3f}", "results/fallback_analysis/handover.csv")
    table = rows("results/freeze_v0.2/development.csv") if os.path.exists(os.path.join(ROOT, "results/freeze_v0.2/development.csv")) else rows("results/cost_function/config_beta0.csv")
    distinct = {r["group"] for r in table}
    say(REPORT, f"{len({r['circuit'] for r in table})} circuits ({len(distinct)} distinct problems), two calibration samples each", "results/cost_function/config_beta0.csv")


def coupler_ranges():
    from candor.hardware import heavy_hex, load_backend
    two = [heavy_hex(3, 3, seed=k) for k in (0, 1)]
    e = sorted(100 * hw.err(a, b) for hw in two for a, b in hw.edges)
    assert {hw.n for hw in two} == {68}
    say(README, f"coupler errors from {e[0]:.1f}% to {e[-1]:.1f}%, median {median(e):.1f}%, over the two calibration samples used", "candor.hardware.heavy_hex")
    hw = load_backend("fake_brisbane")
    e = sorted(100 * hw.err(a, b) for a, b in hw.edges)
    q = lambda f: e[round(f * (len(e) - 1))]
    say(README, f"half of the {len(e)} couplers lie between {q(.25):.1f}% and {q(.75):.1f}%", "candor.hardware.load_backend")
    say(README, f"{sum(x > 3 for x in e)} exceed 3%, and one reports {e[-1]:.1f}%", "candor.hardware.load_backend")
    kyoto = load_backend("fake_kyoto")
    assert len(kyoto.edges) == 144 and kyoto.n == hw.n == 127


CHECKS = (headline_suite, week3, scaling, structure, noisy, larger, excess, cost_function, frozen, fairness, hardware, original_rows, own_placement, noise_term, hardware_details, pilot, remaining, coupler_ranges)


def uncovered(path):
    number_ = re.compile(r"(?<![\w.\-/#$^{(])[+\N{MINUS SIGN}\-]?\d[\d,]*(?:\.\d+)?%?(?![\w])")
    code = False
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            if line.startswith("```"):
                code = not code
            if not code and not line.startswith("#") and number_.search(line):
                yield i, i in COVERED[path], line.strip()


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    for check in CHECKS:
        check()
    for path, text, source in FAILED:
        print(f"NOT IN {path} [{source}]: {text}")
    for path in COVERED:
        lines = list(uncovered(path))
        print(f"{path}: {len(lines)} lines with numbers, {sum(c for _, c, _ in lines)} rebuilt from result files")
        if "--uncovered" in sys.argv:
            for i, done, line in lines:
                if not done:
                    print(f"  {i}: {line[:200]}")
    print(f"{len(PASSED)} statements match their source, {len(FAILED)} do not")
    return len(FAILED)


if __name__ == "__main__":
    sys.exit(bool(main()))
