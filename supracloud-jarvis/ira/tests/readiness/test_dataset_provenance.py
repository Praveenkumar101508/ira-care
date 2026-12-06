"""scripts/legal/dataset_provenance.py's pure parts: the figshare record read for provenance, and
the verdict that passes only on the expected licence with every file matching figshare's MD5."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]


@pytest.fixture(scope="module")
def p():
    spec = importlib.util.spec_from_file_location("provenance_under_test", ROOT / "scripts" / "legal" / "dataset_provenance.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RECORD = {"title": "UMA_ADL_FALL_Dataset.zip", "doi": "10.6084/m9.figshare.4214283.v8", "version": 8,
          "published_date": "2025-12-01T00:00:00Z", "license": {"name": "CC BY 4.0", "url": "https://creativecommons.org/licenses/by/4.0/"},
          "files": [{"name": "UMAFall.zip", "size": 10, "computed_md5": "abc", "download_url": "https://example.invalid/f"}]}


def test_the_record_is_summarised(p):
    s = p.summarise(RECORD)
    assert s["licence"] == "CC BY 4.0" and s["doi"].endswith(".v8") and s["files"][0]["md5"] == "abc"


def test_the_verdict_needs_the_licence_and_every_checksum(p):
    s = p.summarise(RECORD)
    ok = [{"name": "UMAFall.zip", "md5_matches": True}]
    assert p.verdict(s, "CC BY 4.0", ok)["passed"]
    assert not p.verdict(s, "CC BY-NC 4.0", ok)["passed"], "another licence fails"
    assert not p.verdict(s, "CC BY 4.0", [{"name": "x", "md5_matches": False}])["passed"], "a checksum mismatch fails"
    assert not p.verdict(s, "CC BY 4.0", [])["passed"], "no files checked fails"


def test_two_archives_are_compared_by_names_and_counts_only(p, tmp_path):
    """--compare (the plain and the corrected UMAFall archives): which members differ and how many header lines
    and data rows, never a line's content."""
    import zipfile
    a, b = tmp_path / "a.zip", tmp_path / "b.zip"
    with zipfile.ZipFile(a, "w") as z:
        z.writestr("s1.csv", "% Sensor: WRIST\n% Rate: 20\n1;2;3\n4;5;6\n")
        z.writestr("s2.csv", "% x\n7;8;9\n")
        z.writestr("gone.csv", "% y\n1\n")
    with zipfile.ZipFile(b, "w") as z:   # the second archive keeps its files under a folder
        z.writestr("folder/s1.csv", "% Sensor: WRIST\n% Rate: 200\n1;2;3\n4;5;6\n")   # header changed only
        z.writestr("folder/s2.csv", "% x\n7;8;0\n10;11;12\n")                         # data changed and a row added
        z.writestr("folder/new.csv", "% z\n2\n")
    out = p.compare_zips(a, b)
    assert out["members"] == [3, 3] and out["only_in_first"] == ["gone.csv"] and out["only_in_second"] == ["new.csv"]
    assert out["identical"] == 0 and out["differing"] == 2
    d = {x["member"]: x for x in out["differences"]}
    assert d["s1.csv"]["header_lines_differing"] == 1 and d["s1.csv"]["data_rows_differing"] == 0
    assert d["s2.csv"]["data_rows"] == [1, 2] and d["s2.csv"]["data_rows_differing"] == 2
    assert out["summary"] == {"differing_in_header_only": 1, "differing_in_data": 1}
    text = str(out)
    for value in ("7;8", "Rate: 200", "WRIST", "10;11"):
        assert value not in text   # no content of any line


def test_video_archives_are_never_downloaded_by_default(p):
    """The owner's rule (1 December 2026): UMAFall's video archives show the participants and are never fetched."""
    src = (ROOT / "scripts" / "legal" / "dataset_provenance.py").read_text()
    assert 'ap.add_argument("--skip", default="video"' in src
    wf = (ROOT / ".github" / "workflows" / "dataset-provenance.yml").read_text()
    assert "--skip" not in wf or '--skip ""' not in wf   # the workflow never turns the skip off


RECORDED = {"doi": "10.6084/m9.figshare.4214283.v8", "version": 8, "licence": "CC BY 4.0", "read_at": "2026-11-30T01:38:49Z",
            "verdict": {"licence_ok": True, "files_ok": True, "passed": True},
            "files": [{"name": "UMAFall.zip", "md5": "abc", "downloaded": True},
                      {"name": "videos_FALL.zip", "md5_figshare": "vid", "downloaded": False}]}
NO_LICENCE = {**RECORD, "license": {"name": "", "value": None, "url": ""}}
CHECKED = [{"name": "UMAFall.zip", "md5": "abc", "downloaded": True, "md5_matches": True},
           {"name": "videos_FALL.zip", "md5_figshare": "vid", "downloaded": False, "md5_matches": True}]


def test_a_missing_licence_is_stood_in_for_by_the_record_for_the_same_files(p):
    """figshare's answer of 3 December 2026 carried no licence field; the dataset-provenance workflow failed on #221
    (licence_ok false, files_ok true) and the fall screening job stopped. The licence recorded on 30 November stands in,
    for the very files whose checksums match that record, and the verdict says so."""
    v = p.verdict(p.summarise(NO_LICENCE), "CC BY 4.0", CHECKED, RECORDED)
    assert v["passed"] and v["licence_ok"] and v["licence_from_record_read_at"] == "2026-11-30T01:38:49Z"
    assert "stands in" in v["note"]
    plain = p.verdict(p.summarise(RECORD), "CC BY 4.0", CHECKED, RECORDED)
    assert plain["passed"] and "licence_from_record_read_at" not in plain   # a stated licence needs no record


@pytest.mark.parametrize("why,summary,checked,recorded", [
    ("no record", NO_LICENCE, CHECKED, None),
    ("a stated licence that differs is never overridden", {**RECORD, "license": {"name": "CC BY-NC 4.0", "url": "u"}}, CHECKED, RECORDED),
    ("the record is another version", NO_LICENCE, CHECKED, {**RECORDED, "version": 7, "doi": "10.6084/m9.figshare.4214283.v7"}),
    ("the record's licence is not the expected one", NO_LICENCE, CHECKED, {**RECORDED, "licence": "CC BY-NC 4.0"}),
    ("the record's own verdict did not pass", NO_LICENCE, CHECKED, {**RECORDED, "verdict": {"licence_ok": False, "passed": False}}),
    ("a file's checksum differs from the record", NO_LICENCE, [{**CHECKED[0], "md5": "zzz"}, CHECKED[1]], RECORDED),
    ("a file the record never saw", NO_LICENCE, CHECKED + [{"name": "new.zip", "md5": "n", "downloaded": True, "md5_matches": True}], RECORDED),
    ("nothing checked", NO_LICENCE, [], RECORDED),
])
def test_the_record_does_not_stand_in_when(p, why, summary, checked, recorded):
    v = p.verdict(p.summarise(summary), "CC BY 4.0", checked, recorded)
    assert not v["licence_ok"] and not v["passed"], why


def test_the_workflow_passes_the_recorded_provenance(p):
    wf = (ROOT / ".github" / "workflows" / "dataset-provenance.yml").read_text()
    assert "--recorded docs/evidence/dataset_provenance/umafall_v8_provenance.json" in wf


def test_the_committed_record_can_stand_in_for_itself(p):
    """The real record, replayed: the files it lists with their own checksums, and a figshare answer with no licence."""
    import json
    rec = json.loads((ROOT / "docs" / "evidence" / "dataset_provenance" / "umafall_v8_provenance.json").read_text())
    summary = {"doi": rec["doi"], "version": rec["version"], "licence": None, "licence_url": None}
    checked = [{"name": f["name"], "md5": f.get("md5"), "md5_figshare": f.get("md5_figshare"), "downloaded": f.get("downloaded", True),
                "md5_matches": True} for f in rec["files"]]
    assert p.verdict(summary, "CC BY 4.0", checked, rec)["passed"]
