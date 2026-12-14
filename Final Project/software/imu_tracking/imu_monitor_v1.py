import time
import csv
import math
import board

from collections import deque
from statistics import median
from pathlib import Path
from datetime import datetime
from adafruit_lsm6ds.lsm6ds3trc import LSM6DS3TRC

# ===== Configuration =====

SAMPLE_RATE = 50
CALIBRATION_SECONDS = 5
SMOOTHING_SECONDS = 0.3

DROOP_ANGLE = 12.0
DROOP_DURATION = 1.5
MIN_SLOW_CHANGE = 6.0
NOD_VELOCITY = 0.7
RECOVERY_ANGLE = 6.0
COOLDOWN = 3.0

ROOT = Path(__file__).resolve().parents[1]
stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
path = ROOT / "data" / f"imu_monitor_{stamp}.csv"


# ===== Head Motion Detector =====

def wrap_degrees(angle):
    return (angle + 180.0) % 360.0 - 180.0


def circular_median_degrees(angles):
    reference = angles[0]
    unwrapped = [
        reference + wrap_degrees(a - reference)
        for a in angles
    ]
    return wrap_degrees(median(unwrapped))


class HeadMotionDetector:

    def __init__(self, neutral, gyro_bias):
        self.neutral = neutral
        self.gyro_bias = gyro_bias
        self.samples = deque()
        self.history = deque()

        self.droop_start = None
        self.nod_start = None
        self.nod_peak = 0.0
        self.last_event = float("-inf")
        self.latched = False

    def update(self, now, acceleration, gyro):

        ax, ay, az = acceleration
        gx, gy, gz = gyro

        # Estimate forward pitch from the mounted sensor.
        raw_pitch = math.degrees(math.atan2(-ax, ay))
        relative = wrap_degrees(raw_pitch - self.neutral)

        # Smooth short-term acceleration fluctuations.
        self.samples.append((now, relative))

        while self.samples and now - self.samples[0][0] > SMOOTHING_SECONDS:
            self.samples.popleft()

        pitch = sum(v for _, v in self.samples) / len(self.samples)

        # Positive velocity corresponds to forward motion.
        velocity = -(gz - self.gyro_bias)

        self.history.append((now, pitch))

        while self.history and now - self.history[0][0] > 2.0:
            self.history.popleft()

        change = pitch - self.history[0][1]

        magnitude = math.sqrt(ax**2 + ay**2 + az**2)
        valid = 7.0 <= magnitude <= 12.5

        state = "MONITORING"
        event = ""
        duration = 0.0

        if not valid:
            self.samples.clear()
            self.history.clear()
            self.droop_start = None
            self.nod_start = None
            self.nod_peak = 0.0

            return pitch, velocity, 0.0, "UNKNOWN", ""

        # Rearm after returning toward neutral.
        if pitch < RECOVERY_ANGLE:
            self.latched = False
            self.droop_start = None

        # Detect a gradual downward trajectory.
        if (
            pitch >= DROOP_ANGLE
            and change >= MIN_SLOW_CHANGE
            and abs(velocity) < NOD_VELOCITY
            and not self.latched
        ):
            if self.droop_start is None:
                self.droop_start = now

        if self.droop_start is not None:

            if pitch < DROOP_ANGLE:
                self.droop_start = None

            else:
                duration = now - self.droop_start
                state = "DROOP_CANDIDATE"

                if (
                    duration >= DROOP_DURATION
                    and now - self.last_event >= COOLDOWN
                ):
                    event = "SUSTAINED_DROOP"
                    self.last_event = now
                    self.latched = True
                    self.droop_start = None

        # Identify a rapid forward nod followed by recovery.
        if (
            velocity >= NOD_VELOCITY
            and self.nod_start is None
        ):
            self.nod_start = now
            self.nod_peak = pitch

        if self.nod_start is not None:

            self.nod_peak = max(self.nod_peak, pitch)
            state = "NOD_CANDIDATE"

            if now - self.nod_start > 3.0:
                self.nod_start = None
                self.nod_peak = 0.0

            elif (
                self.nod_peak >= DROOP_ANGLE
                and self.nod_peak - pitch >= 8.0
                and velocity < 0
            ):
                if now - self.last_event >= COOLDOWN:
                    event = "NOD_RECOVERY"
                    self.last_event = now

                self.nod_start = None
                self.nod_peak = 0.0

        if event:
            state = event

        elif self.latched:
            state = "LOWERED_HEAD"

        return pitch, velocity, duration, state, event


# ===== Live Monitoring =====

def main():

    i2c = board.I2C()

    try:
        imu = LSM6DS3TRC(i2c, address=0x6A)

        print("\nWAKEFRAME | IMU MONITOR V1")
        print("Sit upright and prepare for calibration.")
        time.sleep(3)

        print("Calibrating: remain still for five seconds.")

        angles = []
        velocities = []

        for _ in range(SAMPLE_RATE * CALIBRATION_SECONDS):
            ax, ay, az = imu.acceleration
            gx, gy, gz = imu.gyro

            angles.append(math.degrees(math.atan2(-ax, ay)))
            velocities.append(gz)

            time.sleep(1 / SAMPLE_RATE)

        neutral = circular_median_degrees(angles)
        gyro_bias = median(velocities)

        detector = HeadMotionDetector(neutral, gyro_bias)

        print(f"Neutral pitch: {neutral:.2f} degrees")
        print(f"Gyroscope bias: {gyro_bias:.4f} rad/s")
        print("Monitoring started. Ctrl+C to finish.\n")

        start = time.monotonic()
        next_sample = start
        last_print = 0.0

        with path.open("x", newline="") as file:

            writer = csv.writer(file)

            writer.writerow([
                "elapsed_s",
                "ax_ms2", "ay_ms2", "az_ms2",
                "gx_rads", "gy_rads", "gz_rads",
                "relative_pitch_deg",
                "forward_velocity_rads",
                "droop_duration_s",
                "state",
                "event"
            ])

            while True:

                now = time.monotonic()

                acceleration = imu.acceleration
                gyro = imu.gyro

                pitch, velocity, duration, state, event = (
                    detector.update(now, acceleration, gyro)
                )

                writer.writerow([
                    now - start,
                    *acceleration,
                    *gyro,
                    pitch,
                    velocity,
                    duration,
                    state,
                    event
                ])

                if event:
                    print(f"\nDETECTED: {event}\n", flush=True)

                if now - last_print >= 0.25:

                    print(
                        f"Pitch: {pitch:+6.1f} deg | "
                        f"Velocity: {velocity:+.3f} rad/s | "
                        f"Hold: {duration:.2f}s | "
                        f"{state}",
                        flush=True
                    )

                    file.flush()
                    last_print = now

                next_sample = max(
                    next_sample + 1 / SAMPLE_RATE,
                    time.monotonic()
                )

                time.sleep(max(
                    0, next_sample - time.monotonic()
                ))

    except KeyboardInterrupt:
        print("\nWakeFrame IMU monitoring stopped.")

    finally:
        i2c.deinit()

    print("Session saved:", path)


if __name__ == "__main__":
    main()
