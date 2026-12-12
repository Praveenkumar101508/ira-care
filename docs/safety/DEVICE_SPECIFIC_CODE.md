# Device-specific code in the watch app (safety audit R15, D-165)

Every file in the watch app that is tied to one device, one vendor or one platform service is on
this list. `tests/readiness/test_device_specific_code.py` fails when a file in a flavour source set
(`watch/app/src/wearos/`, `aosp/`, `spo2/`, `nospo2/`) or a file in `watch/app/src/main/` that imports a vendor or
Health Services class is missing here, or when a file named here is gone. Whether a second watch model
is viable is the hardware work's judgement (`docs/hardware/SENSOR_HAL.md`); this list is what it would
have to replace.

## What a second model implements

The app talks to the watch through interfaces in `watch/app/src/main/`; nothing on the check-in, fall or alert path
names a vendor class. A new model provides its own implementation of each and a `PlatformDrivers`
object that wires them, in a flavour source set of its own:

| Interface | Where | What it gives the app |
| --- | --- | --- |
| `SensorSource` | `watch/app/src/main/java/care/ira/watch/sensors/SensorSource.kt` | heart rate, steps and wrist state as batched readings |
| `AccelerometerSource` | `watch/app/src/main/java/care/ira/watch/sensors/AccelerometerSource.kt` | raw acceleration for the fall detector |
| `LocationSource` | `watch/app/src/main/java/care/ira/watch/sensors/LocationSource.kt` | a one-off position when an SOS starts |
| `Haptics`, `Connectivity` | `watch/app/src/main/java/care/ira/watch/platform/Platform.kt` | vibration patterns; whether the server is reachable |
| `Speaker` | `watch/app/src/main/java/care/ira/watch/voice/Speaker.kt` | speaks the check-in question and the alert words |
| `Listener` | `watch/app/src/main/java/care/ira/watch/voice/Listener.kt` | hears the answer |
| `Spo2Meter` | `watch/app/src/main/java/care/ira/watch/health/BloodOxygen.kt` | blood oxygen, where the hardware offers it |

## The device-specific files

### Wear OS flavour (Google's Wear OS 3+ watches)

- `watch/app/src/wearos/AndroidManifest.xml`: the Wear OS permissions and the Health Services declaration.
- `watch/app/src/wearos/assets/THIRD_PARTY_NOTICES.txt`: the notices for the libraries this flavour ships.
- `watch/app/src/wearos/java/care/ira/watch/platform/PlatformDrivers.kt`: wires Health Services as the `SensorSource`.
- `watch/app/src/wearos/java/care/ira/watch/sensors/HealthServicesSensorSource.kt`: readings from Wear OS Health
  Services (passive monitoring); the only file that imports `androidx.health.services`.

### AOSP flavour (the IRA CARE OS watch, plain Android, no Google services)

- `watch/app/src/aosp/AndroidManifest.xml`: the permissions and the device-owner receiver.
- `watch/app/src/aosp/assets/THIRD_PARTY_NOTICES.txt`: the notices for the libraries this flavour ships.
- `watch/app/src/aosp/java/care/ira/watch/platform/PlatformDrivers.kt`: readings straight from the Android sensor
  framework; the hardware's sensor HAL must meet `docs/hardware/SENSOR_HAL.md`.
- `watch/app/src/aosp/java/care/ira/watch/devicepolicy/DevicePolicyManagerTarget.kt`: the device-owner calls
  (compiled, registered by nothing until an image provisions it; never run on a device).

### Blood oxygen (two builds of the same interface)

- `watch/app/src/spo2/java/care/ira/watch/health/Spo2Meters.kt`: the Samsung Health Sensor SDK, compiled only in a
  build made with the SDK's AAR; **never compiled against the real library** (`docs/security/SAMSUNG_SDK_STATUS.md`).
- `watch/app/src/nospo2/java/care/ira/watch/health/Spo2Meters.kt`: no blood oxygen (D-142); the build CI compiles.

### In `main`

No file in `watch/app/src/main/` imports a vendor or Health Services class (the test's import rule); the
platform differences are behind the interfaces above.

## What this list does not say

It does not say a second model exists or has been tried (R45, D1 in `docs/launch/FOUNDER_HANDOVER.md`), and it does
not make the Samsung source set tested. It says what would have to be written, and keeps that set from growing
unnoticed.
