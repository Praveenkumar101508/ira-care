"""Every outstanding requirement is classified by what it waits for, and the reconciliation document is current.

`scripts/reconcile_requirements.py` reads the register and never writes it: a row's state moves only with evidence
`scripts/completion_summary.py` accepts. This test fails when a new outstanding row appears without a classification,
when a classified row has become verified, or when the generated document is stale.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))

import reconcile_requirements as rr  # noqa: E402


def _doc():
    return json.loads((ROOT / "docs/progress/requirements.json").read_text())


def test_every_outstanding_row_is_classified_and_no_verified_row_is():
    assert rr.problems(_doc()["requirements"]) == []


def test_every_category_used_is_defined():
    assert {v[0] for v in rr.C.values()} <= set(rr.CATEGORIES)


def test_the_reconciliation_document_is_current():
    assert rr.render(_doc()) == rr.OUT.read_text()


def test_the_script_never_writes_the_register():
    src = (ROOT / "scripts/reconcile_requirements.py").read_text()
    assert "REGISTER.write" not in src and "requirements.json\", \"w\"" not in src


def test_the_dimensions_come_from_the_register_s_own_measures():
    src = (ROOT / "scripts/reconcile_requirements.py").read_text()
    assert "import completion_summary" in src
