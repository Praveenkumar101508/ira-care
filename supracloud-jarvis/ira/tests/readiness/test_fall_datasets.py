"""The licence-cleared fall datasets are handled as their licences require (docs/datasets/LICENCES.md).

- Data is read only from $IRACARE_DATA_DIR, never from inside the repository.
- KFall (not cleared) is never loaded, and no code refers to it. UMAFall is read from its version 8 sensor
  traces only, wrist sensor only.
- Nothing points at the unofficial SisFall copy on Zenodo.
- SisFall's units and rate come from its own Readme, and loading stops when the Readme does not state them.
- A release build carrying a SisFall-trained model is gated on SISFALL_RELEASE_NOTIFIED, false by default, and every
  release carries the attribution of each dataset its fall model was trained on.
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


@pytest.mark.parametrize("name", ["KFall", "kfall", "K-Fall"])
def test_the_uncleared_dataset_is_refused(fd, name):
    with pytest.raises(SystemExit, match="not licence-cleared"):
        fd.refuse_uncleared(name)
    for cleared in ("WEDA-FALL", "SisFall", "UMAFall"):
        fd.refuse_uncleared(cleared)


def test_no_code_refers_to_kfall_or_the_zenodo_copy():
    # KFall: "Do not download, load or reference it in any code" (1 December 2026). fall_datasets.py names it only
    # to refuse it.
    code = [p for p in (ROOT / "scripts").rglob("*.py") if "legal" not in p.parts]
    for p in code:
        text = p.read_text(encoding="utf-8", errors="replace")
        assert "22212281" not in text, f"{p}: points at the unofficial SisFall copy"
        if p.name != "fall_datasets.py":
            assert not re.search(r"\bk-?fall\b", text, re.I), f"{p}: refers to KFall, which is not cleared"


def test_umafall_is_fetched_from_version_8_sensor_traces_only():
    text = (ROOT / "scripts/fetch_umafall.py").read_text(encoding="utf-8")
    assert '"UMAFall_Dataset_corrected_version.zip"' in text and '"UMAFall_Dataset.zip"' in text and "versions/8" in text
    assert "927be970946c7ab2cd203ca0ab466dc3f513d7000ae774bad8116904c570bcbc" in text   # corrected, the default
    assert "99b9705f8776165372521969576418cd62b7488ee8c82611b2f27d19a9175929" in text   # plain, by name only
    assert '"umafall" / KEY' in text, "each archive is unpacked in a folder of its own"
    assert 'IRACARE_UMAFALL_ARCHIVE") or "corrected"' in text
    assert not re.search(r"get\([^)]*videos_", text), "the video archives are never downloaded"


# An illustration in UMAFall's documented layout, written for this test (not from the release): two sensors, the
# wrist one with id 3; accelerometer (type 0) in g, gyroscope (type 1).
UMA_FILE = """% Sensor list
%00:11:22:33:44:55; 1; CHEST; SensorTag
%66:77:88:99:AA:BB; 3; WRIST; SensorTag
% TimeStamp; Sample No; X-Axis; Y-Axis; Z-Axis; Sensor Type; Sensor ID
"""


def test_umafall_reads_the_wrist_sensor_only(fd, monkeypatch, tmp_path):
    rows = []
    for i in range(200):                    # 10 s at 20 Hz (50 ms apart), wrist: 1 g on z and 30 deg/s; chest: 3 g
        t = 1000 + 50 * i
        rows += [f"{t};{i};0;0;1;0;3", f"{t};{i};0;0;3;0;1", f"{t};{i};30;0;0;1;3"]
    d = tmp_path / "umafall" / "corrected"        # the default archive's own folder
    d.mkdir(parents=True)
    other = tmp_path / "umafall" / "plain"          # the other archive is never read with it
    other.mkdir(parents=True)
    (other / "UMAFall_Subject_09_ADL_Walking_1_2017-04-14_23-38-23.csv").write_text("% unread\n")
    (d / "UMAFall_Subject_07_ADL_Walking_1_2017-04-14_23-38-23.csv").write_text(UMA_FILE + "\n".join(rows))
    (d / "UMAFall_Subject_08_Fall_forwardFall_2_2017-04-14_23-38-23.csv").write_text(
        UMA_FILE.replace("WRIST", "ANKLE") + "\n".join(rows))      # no wrist sensor: skipped, never guessed
    monkeypatch.setenv("IRACARE_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("IRACARE_UMAFALL_ARCHIVE", raising=False)
    recs, info = fd.load_umafall()
    assert len(recs) == 1 and info["no_wrist_sensor_files"] == 1 and info["archive"] == "corrected"
    r = recs[0]
    assert (r["subject"], r["kind"], r["label"], r["placement"]) == ("umafall:07", "adl", 0, "wrist")
    assert np.allclose(r["acc"][:, 2], 1.0)         # the wrist's 1 g, not the chest's 3 g
    assert r["gyro"] is not None and np.allclose(r["gyro"][:, 0], 30.0)
    assert len(r["acc"]) == pytest.approx(9.95 * 50, abs=2)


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


def test_every_release_carries_the_attribution_of_its_fall_models_datasets():
    build = (ROOT / "watch/app/build.gradle.kts").read_text(encoding="utf-8")
    assert "checkFallModelAttribution" in build and "dependsOn(checkSisfallReleaseGate, checkFallModelAttribution)" in build
    for citation in ("10.3390/s23031146", "10.3390/s17010198", "10.6084/m9.figshare.4214283.v8",
                     "Contains information from WEDA-FALL, which is made available under the ODC Attribution License"):
        assert citation in build
    # The shipped model's datasets (BITS-2, UCI HAR) are attributed in every flavour's notices: the release passes.
    for flavour in ("wearos", "aosp"):
        notices = (ROOT / f"watch/app/src/{flavour}/assets/THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
        assert "10.5281/zenodo.10013090" in notices and "10.24432/C54S4K" in notices
