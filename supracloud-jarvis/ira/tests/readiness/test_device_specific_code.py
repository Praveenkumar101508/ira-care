"""Every piece of watch code that is tied to one device or vendor is on one list (risk R15).

`docs/safety/DEVICE_SPECIFIC_CODE.md` names every file in the flavour source sets
(`watch/app/src/{wearos,aosp,spo2,nospo2}`) and every file in `main` that imports a vendor or Health
Services class, and says what a second watch model would need to implement. This proves the list
is complete and names nothing that is not there; whether a second model is viable is the hardware
work's judgement (docs/hardware/SENSOR_HAL.md).
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SRC = ROOT / "watch" / "app" / "src"
DOC = ROOT / "docs" / "safety" / "DEVICE_SPECIFIC_CODE.md"
FLAVOUR_SETS = ("wearos", "aosp", "spo2", "nospo2")
# A class from a vendor's or Google's device service, as against the Android framework itself
# (android.hardware.SensorManager is on every AOSP build; these are not).
VENDOR_IMPORT = re.compile(r"^import (androidx\.health\.services|com\.samsung\.|com\.google\.android\.gms|com\.google\.android\.wearable)", re.M)
INTERFACES = ("watch/app/src/main/java/care/ira/watch/platform/Platform.kt",
              "watch/app/src/main/java/care/ira/watch/sensors/SensorSource.kt")


def device_specific_files() -> set[str]:
    found = {str(p.relative_to(ROOT)) for s in FLAVOUR_SETS for p in (SRC / s).rglob("*") if p.is_file()}
    for p in (SRC / "main").rglob("*.kt"):
        if VENDOR_IMPORT.search(p.read_text(encoding="utf-8", errors="ignore")):
            found.add(str(p.relative_to(ROOT)))
    return found


def listed_files(text: str) -> set[str]:
    return {m for m in re.findall(r"`(watch/[^`\s]+)`", text) if not m.endswith("/")}


def test_the_flavour_source_sets_exist_and_hold_code():
    for s in FLAVOUR_SETS:
        assert any((SRC / s).rglob("*.kt")) or any((SRC / s).rglob("*.xml")), s


def test_every_device_specific_file_is_on_the_list():
    listed = listed_files(DOC.read_text(encoding="utf-8"))
    missing = sorted(device_specific_files() - listed)
    assert missing == [], f"device-specific files not in DEVICE_SPECIFIC_CODE.md: {missing}"


def test_every_listed_file_exists():
    missing = sorted(f for f in listed_files(DOC.read_text(encoding="utf-8")) if not (ROOT / f).is_file())
    assert missing == [], f"DEVICE_SPECIFIC_CODE.md names files that are not there: {missing}"


def test_the_list_names_the_interfaces_a_second_model_implements():
    text = DOC.read_text(encoding="utf-8")
    for path in INTERFACES:
        assert path in text, path
    for iface in ("SensorSource", "AccelerometerSource", "LocationSource", "Haptics", "Connectivity", "Speaker", "Listener", "Spo2Meter"):
        assert re.search(rf"\b{iface}\b", text), f"the list does not name {iface}"
        assert any(re.search(rf"interface {iface}\b", p.read_text(encoding="utf-8")) for p in (SRC / "main").rglob("*.kt")), \
            f"{iface} is no longer an interface in main"


def test_the_detector_sees_a_vendor_import_and_not_the_framework():
    """Negative control for the import rule."""
    assert VENDOR_IMPORT.search("import androidx.health.services.client.HealthServices\n")
    assert VENDOR_IMPORT.search("import com.samsung.android.service.health.tracking.HealthTracker\n")
    assert not VENDOR_IMPORT.search("import android.hardware.SensorManager\nimport androidx.core.content.ContextCompat\n")
