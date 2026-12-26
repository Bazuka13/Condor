"""The README's result tables must equal the committed result files, cell by cell."""
import csv, os, re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read().replace("**", "")


def rows(path):
    with open(os.path.join(ROOT, path), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def signed(value):
    return f"{float(value):+.2f}".replace("-", "\N{MINUS SIGN}")


# Row of the development-set table -> (rows, family, width) in headline.csv. The README shows the fresh test set: test_fairness_tables.py
FROZEN = {"All pairs": ("all", "ALL", "all"), "Search finished": ("finished", "ALL", "all"), "Fallback": ("fallback", "ALL", "all"),
          "QAOA": ("all", "qaoa", "all"), "Random": ("all", "random", "all"), "Random, 10 qubits": ("all", "random", "10")}


def headline(baseline, cell):
    r = next(r for r in rows("results/freeze_v0.2/headline.csv")
             if (r["baseline"], r["metric"], r["calibration"], r["rows"], r["family"], r["n_qubits"]) == (baseline, "swaps", "both", *cell))
    return r["pairs"], f"{r['wins']} / {r['ties']} / {r['losses']}", f"{signed(r['mean'])} [{signed(r['mean_low'])}, {signed(r['mean_high'])}]"


@pytest.mark.parametrize("name", FROZEN)
def test_frozen_comparison_table(name):
    pairs, sabre_wtl, sabre = headline("SABRE", FROZEN[name])
    _, tket_wtl, tket = headline("t|ket>", FROZEN[name])
    assert f"| {name} | {pairs} | {sabre_wtl} | {sabre} | {tket_wtl} | {tket} |" in read("docs/FREEZE_v0.2.md")
    for document in ("docs/PROJECT_REPORT.md", "README.md", "docs/FALLBACK_EXPERIMENT.md")[:3 if name == "All pairs" else 1]:
        assert sabre in re.sub(r"\s+", " ", read(document)), document


def test_the_comparison_with_sabres_own_placement_is_stated_everywhere():
    for cell in (("all", "ALL", "all"), ("all", "random", "all")):
        mean = headline("SABRE, own placement", cell)[2]
        for document in ("README.md", "docs/PROJECT_REPORT.md", "docs/FREEZE_v0.2.md", "docs/FALLBACK_EXPERIMENT.md")[cell[1] == "random":]:
            text = re.sub(r"\s+", " ", read(document))
            assert mean[mean.index("["):] in text and mean.split(" ")[0].lstrip("+") in text, (document, mean)


METHODS = ("A*-noise+comm", "Qiskit-Sabre", "Qiskit-Sabre-L1")
CIRCUITS = {("QAOA", "6"): "qaoa_6", ("QFT", "6"): "qft_6", ("GHZ", "8"): "ghz_8", ("QAOA", "8"): "qaoa_8", ("Random 2Q", "8"): "rand_8",
            ("QAOA", "10"): "qaoa_10", ("QFT (below scope)", "5"): "qft_5"}


def tables():
    """The cells of every README table row that starts with one of the seven circuits."""
    for line in read("README.md").splitlines():
        cells = [c.strip(" *\N{WARNING SIGN}\N{VARIATION SELECTOR-16}") for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) > 4:
            name = CIRCUITS.get((cells[0], cells[1])) or {k: k.lower().replace("-", "_").replace("random", "rand")
                                                           for k in ("QAOA-6", "QFT-6", "GHZ-8", "Random-8", "QAOA-10")}.get(cells[0])
            if name:
                yield name, cells


def test_seven_circuit_tables():
    data, seen = {(r["circuit"], r["method"]): r for r in rows("results/results.csv")}, 0
    for name, cells in tables():
        values = lambda column, form=lambda v: str(int(float(v))): [form(data[name, m][column]) for m in METHODS]
        if "A\\" in cells[2] or "fallback" in cells[2]:                     # SWAPs
            assert cells[3:6] == values("swaps"), cells
            assert ("fallback" in cells[2]) == (data[name, METHODS[0]]["fallback"] == "True")
        elif len(cells) == 8:                                               # depth and ESP
            assert cells[2:] == values("depth") + values("esp", lambda v: f"{float(v):.3f}"), cells
        elif len(cells) == 5:                                               # two-qubit depth, CANDOR and SABRE L0
            assert cells[1:] == values("depth_2q")[:2] + values("depth_2q_cx")[:2], cells
        else:
            continue
        seen += 1
    assert seen == 18
