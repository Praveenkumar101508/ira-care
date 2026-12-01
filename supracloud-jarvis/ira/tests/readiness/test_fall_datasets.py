"""The licence-cleared fall datasets are handled as their licences require (docs/datasets/LICENCES.md).

- Data is read only from $IRACARE_DATA_DIR, never from inside the repository.
- UMAFall and KFall (not cleared) are never loaded, and no training code refers to them.
- Nothing points at the unofficial SisFall copy on Zenodo.
- SisFall's units and rate come from its own Readme, and loading stops when the Readme does not state them.
- A release build carrying a SisFall-trained model is gated on SISFALL_RELEASE_NOTIFIED, false by default.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[4]


@pytest.fixture(scope="module")
def fd():
    sys.path.insert(0, str(ROOT / "scripts" / "training"))
    spec = importlib.util.spec_from_file_location("fall_datasets_under_test", ROOT / "scripts/training/fall_datasets.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# An illustration in the documented form, written for this test (not copied from the release). The conversion it
# describes, [(2 * range) / 2^resolution] * reading, is the one the loader applies.
README = """SisFall dataset. Data were acquired at 200 Hz.
Each line: ADXL345 x, y, z; ITG3200 x, y, z; MMA8451Q x, y, z.
ADXL345: Resolution: 13 bits Range: +-16g
ITG3200: Resolution: 16 bits Range: +-2000°/s
MMA8451Q: Resolution: 14 bits Range: +-8g
"""


def test_the_data_directory_must_be_outside_the_repository(fd, monkeypatch, tmp_path):
    monkeypatch.delenv("IRACARE_DATA_DIR", raising=False)
    with pytest.raises(SystemExit):
        fd.data_dir()
    monkeypatch.setenv("IRACARE_DATA_DIR", str(ROOT / "docs"))
    with pytest.raises(SystemExit, match="inside the repository"):
        fd.data_dir()
    monkeypatch.setenv("IRACARE_DATA_DIR", str(tmp_path))
    assert fd.data_dir() == tmp_path.resolve()


@pytest.mark.parametrize("name", ["UMAFall", "KFall", "kfall", "uma_fall"])
def test_uncleared_datasets_are_refused(fd, name):
    with pytest.raises(SystemExit, match="not licence-cleared"):
        fd.refuse_uncleared(name)
    fd.refuse_uncleared("WEDA-FALL")   # a cleared one passes


def test_no_training_or_data_code_refers_to_an_uncleared_dataset_or_the_zenodo_copy():
    # The training code and the data scripts (the instruction of 1 December 2026: "do not download, load or reference
    # them in any training code"). The evaluation scripts that once read UMAFall stop before loading it.
    code = list((ROOT / "scripts" / "training").glob("*.py")) + [ROOT / "scripts/fetch_weda_fall.py",
                                                                ROOT / "scripts/prepare_sisfall.py"]
    for p in code:
        text = p.read_text(encoding="utf-8", errors="replace")
        assert "22212281" not in text, f"{p}: points at the unofficial SisFall copy"
        if p.name != "fall_datasets.py":   # which names only to refuse them
            assert not re.search(r"\b(uma_?fall|kfall)\b", text, re.I), f"{p}: refers to an uncleared dataset"


def test_sisfall_constants_come_from_the_readme(fd):
    k = fd.sisfall_constants(README)
    assert k["rate_hz"] == 200
    assert k["ADXL345"]["scale"] == pytest.approx(32 / 8192) and k["ITG3200"]["scale"] == pytest.approx(4000 / 65536)
    with pytest.raises(SystemExit, match="ITG3200"):
        fd.sisfall_constants(README.replace("ITG3200: Resolution: 16 bits Range: +-2000°/s", ""))
    with pytest.raises(SystemExit, match="sampling rate"):
        fd.sisfall_constants(README.replace("200 Hz", "an unstated rate"))


def test_a_sisfall_file_is_converted_to_g_and_deg_per_s_at_the_watch_rate(fd, monkeypatch, tmp_path):
    root = tmp_path / "sisfall" / "SisFall_dataset"
    (root / "SA01").mkdir(parents=True)
    (root / "Readme.txt").write_text(README, encoding="utf-8")
    still = "0,256,0,0,0,0,0,0,0;"           # 256 * 32/8192 = 1 g on y; no rotation
    turning = "0,256,0,1638,0,0,0,0,0;"      # 1638 * 4000/65536 = about 100 deg/s on x
    (root / "SA01" / "D01_SA01_R01.txt").write_text("\n".join([still] * 400 + [turning] * 400), encoding="utf-8")
    monkeypatch.setenv("IRACARE_DATA_DIR", str(tmp_path))
    recs, info = fd.load_sisfall()
    assert len(recs) == 1 and info["constants"]["rate_hz"] == 200
    r = recs[0]
    assert r["placement"] == "waist" and r["kind"] == "adl" and r["subject"] == "sisfall:SA01"
    assert len(r["acc"]) == 200 and r["seconds"] == pytest.approx(4.0)       # 800 samples at 200 Hz -> 4 s at 50 Hz
    assert np.allclose(r["acc"][:50, 1], 1.0) and r["gyro"][-1, 0] == pytest.approx(99.98, abs=0.1)


def test_the_sisfall_release_gate_is_wired_and_off_by_default():
    props = (ROOT / "watch/gradle.properties").read_text(encoding="utf-8")
    assert re.search(r"^SISFALL_RELEASE_NOTIFIED=false$", props, re.M)
    build = (ROOT / "watch/app/build.gradle.kts").read_text(encoding="utf-8")
    assert "checkSisfallReleaseGate" in build and 'endsWith("ReleaseBuild")' in build
    assert 'findProperty("SISFALL_RELEASE_NOTIFIED")' in build
    # The shipped model is not SisFall-trained, so today's release builds pass the gate.
    assert not re.search(r"sis\s*fall", (ROOT / "watch/app/src/main/assets/fall_model.json").read_text(), re.I)


def test_raw_data_cannot_be_committed():
    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for pattern in ("*.zip", "SisFall_dataset/", "weda_fall/", "iracare-data/", "*.npy"):
        assert pattern in ignore, pattern
    assert "!docs/datasets/LICENCES.md" in ignore


def test_the_umafall_evaluations_and_downloads_are_off():
    for p in ("scripts/eval/fall_umafall_eval.py", "scripts/eval/fall_ipqm_eval.py"):
        assert "UMAFall is not licence-cleared" in (ROOT / p).read_text(encoding="utf-8"), p
    for wf in ("fall-umafall.yml", "dataset-provenance.yml"):
        assert "if: ${{ false }}" in (ROOT / ".github/workflows" / wf).read_text(encoding="utf-8"), wf
