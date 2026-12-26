"""The fairness tables, and what the documents quote from them, equal the committed result files."""
import os, re, sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import fairness_tables as t

INTERVAL = re.compile(r"\[[+\N{MINUS SIGN}]?\d+\.\d+, [+\N{MINUS SIGN}]?\d+\.\d+\]")


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def intervals():
    """Every interval of the result files, written with two and with four decimals."""
    tables = [r for which in t.SETS for r in t.rows(f"{which}_comparisons") + t.rows(f"{which}_effort")] + t.rows("selection_bias")
    for r in tables:
        for low in (k for k in r if k.endswith("_low") and r[k]):
            for places in (2, 4):
                yield f"[{t.signed(r[low], places)}, {t.signed(r[low[:-3] + 'high'], places)}]".replace("+0.0000", "0.0000")


def test_generated_file_is_current():
    if read(t.OUT) != t.text():
        raise AssertionError(f"{t.OUT} is out of date: run python scripts/fairness_tables.py")


@pytest.mark.parametrize("document", ("README.md", "docs/PROJECT_REPORT.md", "docs/FREEZE_v0.2.md", "docs/FAIRNESS_EXPERIMENTS.md"))
def test_the_limits_stand_next_to_the_headline(document):
    body = read(document).replace("**All pairs**", "All pairs")
    missing = [line for line in (*t.summary(), *(() if "EXPERIMENTS" in document else t.headline())) if line not in body]
    if missing:
        raise AssertionError(f"{document} lacks {missing}")


@pytest.mark.parametrize("document, start, end", (
    ("docs/FAIRNESS_EXPERIMENTS.md", "\n# Results", None), ("docs/FREEZE_v0.2.md", "## 2. Final headline", "## 3."),
    ("docs/COST_FUNCTION_EXPERIMENT.md", "## 14. ", None), ("docs/DECISIONS.md", "**D-77.", None)))
def test_every_quoted_interval_is_in_a_result_file(document, start, end):
    body = read(document)
    body = body[body.index(start):]
    body = body[:body.index(end)] if end else body
    known, quoted = set(intervals()), [q.replace("+0.0000", "0.0000") for q in INTERVAL.findall(body)]
    wrong = sorted({q for q in quoted if q not in known})
    if wrong or len(quoted) < 5:
        raise AssertionError(f"{document}: {len(quoted)} intervals, not in a result file: {wrong}")
