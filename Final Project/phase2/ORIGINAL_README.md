# WakeFrame: Gal's files

code/
- wakeframe.py: main Raspberry Pi program (setup, sound test, LED test, camera check, eye calibration, full run with speaker, status light and CSV log; auto-reconnect after USB resets; optional --yolo test mode).
- camera_preview.py: live camera preview served on the Pi (open through an SSH tunnel on port 8765).
- xiao_status_led/xiao_status_led.ino: XIAO nRF52840 firmware. The Pi sends M/W/U/T/O and the RGB LED shows green/yellow/flashing red/blue/off.

Run on the Pi:
  python3 wakeframe.py --setup
  .venv-wakeframe/bin/python -u wakeframe.py --calibrate-eye --model models/eye_local.npz --camera /dev/video0
  .venv-wakeframe/bin/python -u wakeframe.py --model models/eye_local.npz --camera /dev/video0 --no-imu --led --log logs/run1.csv

cad/
- WakeFrame_glasses.step: glasses model showing camera and electronics placement.
- 02-Glasses-and-camera-clips.3mf: glasses and camera clips printed on the Bambu X1C (PETG/PLA).

pcb_unused/
- KiCad Rev A custom PCB (dropped on Dec 2 in favor of the Pi + power bank build). Schematic PDF and board preview included.

notes/
- WakeFrame_Notes_Gal.pdf: summary of what worked and what did not pan out.
