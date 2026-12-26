"""The numeric statements of README.md and docs/PROJECT_REPORT.md are rebuilt from the result files."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import audit_claims


def test_every_rebuilt_statement_stands_in_its_document(capsys):
    failures = audit_claims.main()
    if failures:
        raise AssertionError(capsys.readouterr().out)
    if len(audit_claims.PASSED) < 200:
        raise AssertionError("the audit checked almost nothing")


def test_a_wrong_number_is_reported():
    before = len(audit_claims.FAILED)
    audit_claims.say(audit_claims.README, "CANDOR averages 99.99 fewer SWAPs than SABRE", "made up")
    if len(audit_claims.FAILED) != before + 1:
        raise AssertionError("a statement that is not in the document must be reported")
    audit_claims.FAILED.pop()
