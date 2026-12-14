# Phase 2: Stephen's wearable kit and shared integration handoff

This is a historical development archive, **not** the December 7 final demonstrator. The new material was supplied in Stephen's Drive folder on December 13 (local time). Gal and Stephen collaborated on the compact architecture; the kit is credited to Stephen's submitted contribution, not claimed as exclusively authored by one person. The handoff summarizes the parallel integration work, not a new validation of the full wearable.

Sources: [Stephen's original wearable kit](https://drive.google.com/file/d/1ESoNXhxdeKuDy9tBYkEqPkm5msfpk_pk/view?usp=drivesdk) and [December 13 handoff PDF](https://drive.google.com/file/d/1enBgtbEV6gFe_-05_GIfihzV8Hw5YjEc/view?usp=drivesdk). See [the five-page build guide](stephen_wearable_kit/Build-guide.pdf) and [original files](stephen_wearable_kit/).

## Mechanical exploration

The kit includes the editable Blender assembly, two 3MF build plates (nine glasses parts and ten pocket-case parts), camera and XIAO mounting, and a proposed vented pocket case for Pi 5, active cooler, power bank and buzzer. The guide depicts a 5.5 mm inward-facing probe in a right-side receiver, a left-temple XIAO Sense pocket with removable cover and keys, and approximately 44 mm modeled lens-to-eye distance. The proposed pocket case measures 162 × 78 × 50 mm. Its guide documents print settings, assembly, USB routing, fit and power checks. These dimensions and layouts are CAD design specifications, not proof of physical fit, power adequacy or full wearable operation.

## Keep the software variants distinct

| Variant | Entry points and files | Status |
| --- | --- | --- |
| Stephen's wearable kit | [pi_camera_demo.py](stephen_wearable_kit/software/pi_camera_demo.py), [motion_alarm.py](stephen_wearable_kit/software/motion_alarm.py), [HeadImu.ino](stephen_wearable_kit/software/HeadImu/HeadImu.ino) | Source and build instructions preserved; physical integration not established by this archive. |
| Shared handoff implementation | [camera_preview.py](handoff_recovered_source/camera_preview.py), [wakeframe.py](handoff_recovered_source/wakeframe.py), [xiao_imu_bridge.ino](handoff_recovered_source/xiao_imu_bridge/xiao_imu_bridge.ino) | Historical December 5 recovered source; handoff describes this architecture. Exact identity with the later running code is not independently verified. |
| Gal's separate submitted archive | [Original notes](ORIGINAL_README.md), [code](code/), [CAD](cad/), [PCB exploration](pcb_unused/) | Alternative Phase 2 calibration and hardware path; no claim of completed IMU/PCB integration. |

The kit's near-eye mode uses normalized 24 × 24 grayscale samples, open/closed templates and an uncertainty rejection rule. Its motion helper calibrates upright and lowered poses, checks sustained forward tilt and combines that with held eye closure. The kit's Arduino sketch emits `IMU,x,y,z` acceleration rows at 115200 baud (nominal 40 ms delay). The handoff bridge instead proposes newline-delimited `wakeframe-imu-v1` JSON with acceleration and gyro at a target 50 Hz. These protocols, calibration artifacts and alarm behaviors are not interchangeable. The kit also offers a separate full-face MediaPipe mode. Do not mix its thresholds with final Phase 1 metrics.

## Documented handoff checks (December 13 notes, describing earlier bench work)

- A Pi 5 USB endoscope preview supplied live frames. A shared FFmpeg/MJPEG capture resolved a single-viewer conflict; two simultaneous clients and reconnect worked.
- Held-out personal eye-calibration class scores evolved from 47% open / 72% closed (rejected), to 62% / 75% (rejected), to 93% / 96% (accepted). The latter model showed live open/closed states and WARNING/URGENT events on sustained closure. These are personal calibration results, not independent multi-user detector accuracy.
- A Seeed XIAO nRF52840 Sense was enumerated as a serial device, but the probe received zero serial lines. The JSON bridge source existed; compilation, upload and live tilt verification remained pending. Earlier Gal notes refer to a different XIAO variant without an IMU. Do not treat those observations as contradictions or claim that IMU integration succeeded.
- The buzzer was unwired. Simulated active/passive output checks passed; physical wiring, polarity and sound were unverified. Default output was disabled in the handoff workflow.
- Windows camera enumeration and the Teslong FFplay preview also worked. The handoff records that the camera was subsequently moved from the Pi to a Windows laptop.

The original handoff includes local machine paths and setup notes; it is linked rather than duplicated in the public archive. Personal eye calibration arrays are not included. Recreate calibration locally, with consent, if exploring the source. Follow the original guide only after independently verifying power budget, electrical compatibility, cooling, fit and safe stationary conditions. Firmware flashing replaces the existing sketch and should be intentional. No claim of clinical, driving or battery endurance validation is made.
