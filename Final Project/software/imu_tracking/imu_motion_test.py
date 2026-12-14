import time
import csv
import math
import board
from pathlib import Path
from datetime import datetime
from adafruit_lsm6ds.lsm6ds3trc import LSM6DS3TRC

# ===== Configuration =====

DURATION = 40
SAMPLE_RATE = 50

ROOT = Path.home() / "WakeFrame"
stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
path = ROOT / "data" / f"imu_motion_test_{stamp}.csv"

# ===== Initialize IMU =====

i2c = board.I2C()
imu = LSM6DS3TRC(i2c, address=0x6A)

print("WakeFrame IMU Motion Test")
print("Prepare to begin...")
time.sleep(3)

# ===== Record Motion Data =====

phases = [
    (0, "NEUTRAL"),
    (5, "LOOK DOWN AND RETURN"),
    (10, "LOOK LEFT AND RIGHT"),
    (15, "NORMAL HEAD MOVEMENTS"),
    (20, "SLOW HEAD DROOP"),
    (25, "RETURN TO NEUTRAL"),
    (30, "SIMULATED DROWSY NODS"),
    (35, "NEUTRAL")
]

start = time.monotonic()
next_sample = start
last_phase = None
count = 0

try:
    with path.open("x", newline="") as file:
        writer = csv.writer(file)

        writer.writerow([
            "elapsed_s", "phase",
            "ax_ms2", "ay_ms2", "az_ms2",
            "gx_rads", "gy_rads", "gz_rads",
            "accel_magnitude_ms2"
        ])

        while True:
            now = time.monotonic()
            elapsed = now - start

            if elapsed >= DURATION:
                break

            phase = max(
                (p for p in phases if elapsed >= p[0]),
                key=lambda p: p[0]
            )[1]

            if phase != last_phase:
                print(f"\n{elapsed:.1f}s: {phase}", flush=True)
                last_phase = phase

            # Acquire all six IMU measurements.
            ax, ay, az = imu.acceleration
            gx, gy, gz = imu.gyro

            magnitude = math.sqrt(ax**2 + ay**2 + az**2)

            writer.writerow([
                elapsed, phase,
                ax, ay, az,
                gx, gy, gz,
                magnitude
            ])

            count += 1

            # Maintain approximately uniform sampling.
            next_sample = max(
                next_sample + 1 / SAMPLE_RATE,
                time.monotonic()
            )

            time.sleep(max(
                0, next_sample - time.monotonic()
            ))

except KeyboardInterrupt:
    print("Test stopped early.")

finally:
    i2c.deinit()

duration = time.monotonic() - start

print("\nTest complete.")
print("Samples:", count)
print(f"Average sampling rate: {count / duration:.2f} Hz")
print("Saved:", path)
