# WakeFrame reproduction guide

This guide documents the December 7 stationary demonstrator. The archived software is preserved as tested; it has not been rerun on new hardware. Verify power, thermal management, sensor orientation and fit before powering or testing. Do not use for driving, clinical monitoring or any safety-critical task.

## Hardware and parts

| Part | Quantity / purpose |
| --- | --- |
| Raspberry Pi 5 and appropriate USB-C power supply | 1, compute |
| PiTFT with verified STEMMA QT / Qwiic-compatible 3.3 V path | 1, existing I2C interface; exact variant must be confirmed |
| External USB webcam (1080p-capable) | 1, face view; final code requests 640 × 480 |
| Adafruit LSM6DS3TR-C breakout | 1, IMU (0x6A) |
| Arduino Modulino Buttons ABX00110 | 1, A/B/C (0x3E) |
| Arduino Modulino Pixels ABX00109 | 1, eight RGB pixels (0x36) |
| USB mini speaker | 1, as-tested ALSA card UACDemoV10; nominal cradle reference 84 × 43 × 32 mm |
| Qwiic/STEMMA QT cables | Chain with appropriate rated length, verified pinout and strain relief |
| Printed glasses, IMU lid and dock components | See below |
| Suitable M3 fasteners for frame/deck and board mounts, M2.5 Pi hardware, nonconductive spacers | Check fit, thread depth and clearance; do not force hardware into boards |
| Adequate Pi cooling and ventilation | Required for sustained processing |

## CAD and printing

Use the [local print kit](hardware/phase1/) or [original print-kit archive](https://drive.google.com/drive/folders/1hY9U6ZHH8sBegsNVb8smFPTQr8xeLOE3?usp=drive_link). The final green front was the Rainbow alternative, not the older white front. The seven relevant STL files are:

- `WakeFrame_SoftCurve_Fit_Kit/STL/01_Optional_Rainbow_Front.stl`
- `WakeFrame_SoftCurve_Fit_Kit/STL/02_SoftCurve_Left_IMU.stl`
- `WakeFrame_SoftCurve_Fit_Kit/STL/03_IMU_lid.stl`
- `WakeFrame_SoftCurve_Fit_Kit/STL/04_SoftCurve_Right_Modulino.stl`
- `WakeFrame_Walkman_45/STL/01_Pi5_base_power_relief.stl`
- `WakeFrame_Walkman_45/STL/02_45deg_four_corner_deck.stl`
- `WakeFrame_Walkman_45/STL/03_capsule_shell.stl`

Print one of each in millimeters, using the flat print faces described in the original README files. The speaker shell prints opening up; the deck supplies the tilt. Exact slicer settings are not recovered. Review material, tolerance, support needs and actual printer settings; test fit unpowered. CAD filenames retain historical left/right naming; do not use the labels as evidence of wearer-relative orientation. The final user-reported arrangement is Buttons/Pixels on the wearer's left, IMU on the right. Check the physical assembly and calibrate for the actual sensor axes. Earlier CAD may show a buzzer position; the final unit uses Buttons rather than a buzzer.

## Assembly and wiring

1. With all power disconnected, fit the Pi into the base using suitable nonconductive hardware. Keep ports and cooling unobstructed. Fit the tilted deck and speaker shell using the matching fasteners; never screw into the speaker. Check stability and cable clearances.
2. Assemble frame and temples, secure the IMU with its lid, mount Buttons forward and Pixels behind it facing outward. Check protrusions, pinching, strain and fit. Keep the glasses on the desk for initial tests.
3. Use the verified 3.3 V I2C interface and manufacturer pinouts. The observed demo chain was PiTFT STEMMA QT → Buttons (0x3E) → Pixels (0x36) → IMU (0x6A). Verify SDA/SCL/GND/3.3 V continuity and the rated weakest power path before applying power. Do not infer pin order by color; no hot-plugging. If the power path is not rated for the measured load, use an appropriately engineered supply arrangement or disable physical testing. Whole-Pi current telemetry does not measure connector current. USB camera and speaker connect separately to Pi USB.
4. Position the external webcam on the laptop display, aiming toward the seated user. Keep cable slack and route away from the face and cooling components. Verify all USB connections before running.

See [build photographs](https://drive.google.com/drive/folders/1FZchSmhZ6sxIEV3Y8qqIst9XoKffhwzt?usp=drive_link), [dock assembly](https://drive.google.com/drive/folders/1ShyBE1bskHNJRue95-QaMxabkTit7C9B?usp=drive_link) and the original READMEs in the print kit. The assembly guide is historical and may depict different electronics placement.

## Raspberry Pi software

The as-tested code is in [software](software/). It was executed in a Raspberry Pi OS Python virtual environment originally created in Lab 5. The recovered package inventory is `software/python_packages_as_tested.json`. Principal dependencies include MediaPipe 0.10.18, NumPy 1.26.4, OpenCV 4.11.0.86, Adafruit Blinka 10.4.0 and adafruit-circuitpython-lsm6ds 4.6.3. Verify availability of compatible ARM64/Python wheels. The snapshot is evidence of the original environment, not a tested fresh-install lockfile. Enable I2C in Raspberry Pi OS; install system ALSA tools (`aplay`, `amixer`), I2C tools and Raspberry Pi firmware utilities (`vcgencmd`).

Example fresh environment (adapt to your installed Raspberry Pi OS and supported Python version):

```bash
cd 'Final Project/software'
python3 -m venv .venv
source .venv/bin/activate
python -m pip install numpy==1.26.4 mediapipe==0.10.18 opencv-contrib-python==4.11.0.86 Adafruit-Blinka==10.4.0 adafruit-circuitpython-lsm6ds==4.6.3
```

If reproducing the original Pi, activate its existing known-working environment instead: `source "$HOME/Interactive-Lab-Hub/Lab 5/.venv/bin/activate"`.

### Required model and audio assets

The model and audio binaries are intentionally withheld from this public staging archive until redistribution terms are checked. The original checksums are in [ASSET_SHA256SUMS.txt](software/ASSET_SHA256SUMS.txt). Obtain the authorized `face_landmarker.task` (MediaPipe Face Landmarker task model; see [official guide](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker)) and place it under `software/models/`. Obtain the approved original WAVs from the team's [software archive](https://drive.google.com/drive/folders/182K6ke3Zlj1vF3sdFwzBDtETQLCOFtwy?usp=drive_link) if authorized. For functional reproduction using separately created audio, record or synthesize your own short warning/rest and focus/stretch messages with permission and save them as WAV. Match the expected filenames below. A replacement clip is not the original festive audio and should be documented as such.

Required for the final audio version:

- `audio/warning.wav`, `audio/rest.wav`
- `audio/interactive_focus_start.wav`, `audio/interactive_focus_cancel.wav`, `audio/interactive_focus_complete.wav`
- `audio/interactive_festive_final.wav` (the original used a synthesized festive voice and public-domain melody arrangement)

The original software targets `plughw:CARD=UACDemoV10,DEV=0` and `cv2.VideoCapture(0)`. Verify actual card and camera names (`aplay -l`, `v4l2-ctl --list-devices` if installed). If necessary, adjust these settings only in a separate porting copy and record the changes. Keep the as-tested code intact.

## Verify and run

```bash
vcgencmd measure_temp
vcgencmd get_throttled
i2cdetect -y 1
aplay -l
python -u wakeframe_final.py
```

Perform an unpowered wiring inspection and use bus diagnostics only after verifying device compatibility and power. The launcher clears Pixels in either mode, so the verified I2C chain is required. Choose 1 for audio or 2 for physical LEDs after confirming the bench conditions. The physical LED mode refuses illumination until voltage/temperature checks pass. It turns output off on active faults, temperatures at or above 75 °C, invalid voltage or communication errors. The 120 mA whole-system current reading is informational, not an electrical protection threshold. A fault requires inspection rather than bypassing the guard. Use conservative brightness and volume. Stop with Ctrl+C and confirm LEDs go off; shut down safely if cleanup fails.

Calibrate the IMU neutral pose while still. Confirm camera visibility and normal open-eye monitoring, then test simulated closure and head-motion cases. Use A to toggle feedback, B for the five-minute focus timer, C for the stretch interaction. For structured testing, launch `python -u wakeframe_user_testing_v2.py` instead; Ctrl+C ends a trial, then the wrapper offers another mode and the questionnaire. The wrapper writes local participant records under the home directory and optionally stores NetIDs separately. Obtain consent and keep those files private. For the detailed evaluation method see [testing/README.md](testing/README.md).

## Phase 2 archive

See [phase2/ORIGINAL_README.md](phase2/ORIGINAL_README.md) and [Gal's notes](https://drive.google.com/file/d/1QyA_bwCC0rxyG7GcLbAJVH0SxxOkCZim/view?usp=drive_link) for the alternative calibration pipeline, endoscope, XIAO status LED, CAD and unmanufactured PCB. The original Phase 2 command includes `--no-imu` because the available XIAO variant did not provide the intended IMU. It is a historical parallel prototype, not a dependency of the final Phase 1 implementation.


### Additional Phase 2 wearable kit and integration archive

Stephen's [complete kit](phase2/stephen_wearable_kit/) includes the editable Blender assembly, two printable 3MF plates, original [five-page build guide](phase2/stephen_wearable_kit/Build-guide.pdf), and camera/IMU/buzzer demonstration code. The guide provides the proposed bill of materials, slicer settings, enclosure assembly and bench workflow. Read [the Phase 2 evidence and protocol index](phase2/STEPHEN_HANDOFF.md) before reproducing any branch. The separate [historical handoff source](phase2/handoff_recovered_source/) uses a different serial protocol and camera pipeline. Neither is a dependency of the final Phase 1 system. Their fully integrated wearable, buzzer and battery operation were not validated. Verify power and cooling, fit, actual board variant and firmware protocol before any bench integration; do not flash or wire an unverified device. Do not distribute personal calibration data.
