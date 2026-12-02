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
