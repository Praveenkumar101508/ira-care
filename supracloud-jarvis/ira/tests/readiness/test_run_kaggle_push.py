"""A refused Kaggle push stops the launcher (4 December 2026).

The Kaggle CLI printed "Kernel push error: Maximum weekly GPU quota of 30.00 hours reached." and exited 0. The launcher
went on, found the previous run's output "complete", and wrote it under run 10's evidence names. Those files were
deleted before any commit; the launcher now stops on a refused push.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location("run_kaggle", ROOT / "scripts/training/run_kaggle.py")
run_kaggle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_kaggle)


@pytest.mark.parametrize("returncode,text", [
    (0, "Kernel push error: Maximum weekly GPU quota of 30.00 hours reached."),
    (0, "Kernel push error: Notebook not found"),
    (1, ""),
])
def test_a_refused_push_is_seen(returncode, text):
    assert run_kaggle.push_refused(returncode, text)


def test_an_accepted_push_is_not_refused():
    text = ("Kernel version 12 successfully pushed.  Please check progress at "
            "https://www.kaggle.com/code/someone/ira-care-conversation-finetune")
    assert not run_kaggle.push_refused(0, text)
