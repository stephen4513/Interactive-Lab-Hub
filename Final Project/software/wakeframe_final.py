
import os
import sys
import time
import board
from pathlib import Path

root = Path(__file__).resolve().parent

print()
print("=" * 40)
print("          W A K E F R A M E")
print("=" * 40)
print("1. AUDIO MODE")
print("2. LED MODE")
print("=" * 40)
print()

while True:
    choice = input("Choose your interaction [1/2]: ").strip()

    if choice in ("1", "2"):
        break

if choice == "2":
    confirm = input(
        "Qwiic power path verified and glasses on desk? [y/N]: "
    ).strip().lower()

    if confirm != "y":
        sys.exit("LED test cancelled. Power verification required.")

# Explicitly clear all Pixels before starting either mode.
i2c = board.I2C()

try:
    deadline = time.monotonic() + 2

    while not i2c.try_lock():
        if time.monotonic() > deadline:
            raise RuntimeError("I2C bus unavailable")
        time.sleep(0.01)

    try:
        i2c.writeto(0x36, bytes([0xE0, 0, 0, 0] * 8))
    finally:
        i2c.unlock()

finally:
    i2c.deinit()

env = os.environ.copy()

if choice == "1":
    script = root / "wakeframe_fusion_festive.py"
    env["WAKEFRAME_LED_HARDWARE"] = "0"
    print("AUDIO MODE ACTIVE | LEDs off", flush=True)

else:
    script = root / "wakeframe_fusion_visual_final.py"
    env["WAKEFRAME_LED_HARDWARE"] = "1"
    print("LED MODE ACTIVE | Speaker off", flush=True)

os.chdir(root)

os.execve(
    sys.executable,
    [sys.executable, "-u", str(script)],
    env
)
