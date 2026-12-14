
import os
import sys
from pathlib import Path

root = Path(__file__).resolve().parent

print()
print("================================")
print("       W A K E F R A M E")
print("================================")
print("1. Audio interaction")
print("2. LED interaction (bench test)")
print("3. Visual terminal preview")
print()

while True:
    choice = input("Select feedback mode [1/2/3]: ").strip()

    if choice in ("1", "2", "3"):
        break

env = os.environ.copy()
env["WAKEFRAME_LED_HARDWARE"] = "0"

if choice == "1":
    script = root / "wakeframe_fusion_festive.py"
else:
    script = root / "wakeframe_fusion_visual.py"

    if choice == "2":
        confirm = input(
            "Qwiic power path verified and glasses off-face? [y/N]: "
        ).strip().lower()

        if confirm == "y":
            env["WAKEFRAME_LED_HARDWARE"] = "1"
        else:
            print("Using terminal visual preview instead.")

os.chdir(root)

os.execve(
    sys.executable,
    [sys.executable, "-u", str(script)],
    env
)
