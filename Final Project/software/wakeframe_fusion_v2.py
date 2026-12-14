import time
import csv
import math
import threading
import subprocess
import cv2
import board
import mediapipe as mp

from pathlib import Path
from datetime import datetime
from statistics import median
from collections import deque

from mediapipe.tasks import python
from mediapipe.tasks.python import vision
from adafruit_lsm6ds.lsm6ds3trc import LSM6DS3TRC
from imu_tracking.imu_monitor_v1 import HeadMotionDetector, circular_median_degrees


# ===== Configuration =====

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
AUDIO = ROOT / "audio"

CLOSE_THRESHOLD = 0.50
OPEN_THRESHOLD = 0.25

WARNING_TIME = 1.0
REST_TIME = 2.0
FUSION_WINDOW = 3.0
MAX_GAP = 0.2
ROLLING_WINDOW = 30.0
IMU_RATE = 50
IMU_MAX_AGE = 0.2

DATA.mkdir(parents=True, exist_ok=True)


# ===== Shared IMU State =====

stop = threading.Event()
ready = threading.Event()
lock = threading.Lock()

motion = {
    "pitch": None,
    "velocity": None,
    "state": "UNKNOWN",
    "updated": None,
    "event": "",
    "event_time": float("-inf"),
    "error": ""
}

audio_process = None


# ===== Nonblocking Audio Feedback =====

pending_audio = None


def service_audio():
    global audio_process, pending_audio

    # Allow the current spoken message to finish naturally.
    if audio_process is not None:
        if audio_process.poll() is None:
            return
        audio_process = None

    # Play the highest-priority pending message.
    if pending_audio is not None:
        filename = pending_audio
        pending_audio = None

        audio_process = subprocess.Popen([
            "aplay", "-q", "-D", "plughw:CARD=UACDemoV10,DEV=0", str(AUDIO / filename)
        ])

        print(
            f"AUDIO PLAYBACK: {filename}",
            flush=True
        )


def speak(filename):
    global pending_audio

    # A pending rest recommendation takes priority.
    if pending_audio != "rest.wav":
        pending_audio = filename

    service_audio()


# ===== Independent IMU Monitoring =====

def imu_worker():

    i2c = None

    try:
        i2c = board.I2C()
        imu = LSM6DS3TRC(i2c, address=0x6A)

        print("IMU calibration: sit upright and remain still.",
              flush=True)

        angles = []
        velocities = []

        for _ in range(5 * IMU_RATE):

            if stop.is_set():
                return

            ax, ay, az = imu.acceleration
            gx, gy, gz = imu.gyro

            angles.append(
                math.degrees(math.atan2(-ax, ay))
            )
            velocities.append(gz)

            stop.wait(1 / IMU_RATE)

        detector = HeadMotionDetector(
            circular_median_degrees(angles),
            median(velocities)
        )

        print("IMU calibration complete.", flush=True)

        ready.set()
        next_sample = time.monotonic()

        while not stop.is_set():

            acceleration = imu.acceleration
            gyro = imu.gyro
            now = time.monotonic()

            pitch, velocity, duration, state, event = (
                detector.update(now, acceleration, gyro)
            )

            with lock:

                motion.update({
                    "pitch": pitch,
                    "velocity": velocity,
                    "state": state,
                    "updated": now
                })

                if state == "UNKNOWN":
                    motion["event"] = ""
                    motion["event_time"] = float("-inf")

                elif event:
                    motion["event"] = event
                    motion["event_time"] = now

            if event:
                print(f"IMU EVENT: {event}", flush=True)

            next_sample = max(
                next_sample + 1 / IMU_RATE,
                time.monotonic()
            )

            stop.wait(max(
                0, next_sample - time.monotonic()
            ))

    except Exception as exc:

        with lock:
            motion["state"] = "UNKNOWN"
            motion["error"] = str(exc)
            motion["event_time"] = float("-inf")

        print("IMU error:", exc, flush=True)

    finally:
        ready.set()

        if i2c is not None:
            i2c.deinit()


# ===== Integrated Monitoring =====

def main():

    options = vision.FaceLandmarkerOptions(
        base_options=python.BaseOptions(
            model_asset_path=str(
                ROOT / "models/face_landmarker.task"
            )
        ),
        running_mode=vision.RunningMode.VIDEO,
        num_faces=1,
        output_face_blendshapes=True
    )

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = DATA / f"wakeframe_fusion_v2_{stamp}.csv"

    cap = None
    worker = None

    eye_state = "UNKNOWN"
    closed_since = None
    previous_time = None
    previous_state = "UNKNOWN"

    alert_level = 0
    open_since = None
    history = deque()

    last_ms = -1
    last_print = 0.0
    last_motion_event = float("-inf")

    try:

        print("\nWAKEFRAME | SENSOR FUSION V2")
        print("Prepare for neutral head calibration.")
        time.sleep(3)

        worker = threading.Thread(
            target=imu_worker,
            daemon=True
        )
        worker.start()

        if not ready.wait(timeout=15):
            raise RuntimeError("IMU calibration timed out")

        with lock:
            imu_error = motion["error"]

        if imu_error:
            raise RuntimeError(imu_error)

        cap = cv2.VideoCapture(0)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

        if not cap.isOpened():
            raise RuntimeError("Camera could not open")

        with vision.FaceLandmarker.create_from_options(
            options
        ) as detector:

            with log_path.open("x", newline="") as file:

                writer = csv.writer(file)

                writer.writerow([
                    "elapsed_s",
                    "left_score",
                    "right_score",
                    "mean_score",
                    "eye_state",
                    "closure_duration_s",
                    "rolling_closure_fraction",
                    "observation_coverage",
                    "pitch_deg",
                    "angular_velocity_rads",
                    "imu_state",
                    "imu_event",
                    "imu_event_age_s",
                    "imu_event_new",
                    "fusion_state",
                    "alert_event"
                ])

                start = time.monotonic()

                print("\nWakeFrame monitoring online.")
                print("Press Ctrl+C to stop.\n",
                      flush=True)

                while True:

                    ok, frame = cap.read()
                    now = time.monotonic()
                    elapsed = now - start

                    left = right = mean = None
                    alert_event = ""

                    # ===== Eye Measurement =====

                    if ok and frame is not None:

                        rgb = cv2.cvtColor(
                            frame, cv2.COLOR_BGR2RGB
                        )

                        image = mp.Image(
                            image_format=mp.ImageFormat.SRGB,
                            data=rgb
                        )

                        timestamp = max(
                            last_ms + 1,
                            int(elapsed * 1000)
                        )
                        last_ms = timestamp

                        result = detector.detect_for_video(
                            image, timestamp
                        )

                        if (
                            result.face_landmarks
                            and result.face_blendshapes
                        ):

                            scores = {
                                item.category_name: item.score
                                for item in
                                result.face_blendshapes[0]
                            }

                            left = scores.get("eyeBlinkLeft")
                            right = scores.get("eyeBlinkRight")

                            if (
                                left is not None
                                and right is not None
                            ):
                                mean = (left + right) / 2

                    # ===== Timing and Tracking Coverage =====

                    if previous_time is not None:

                        dt = now - previous_time

                        interval_state = (
                            previous_state
                            if dt <= MAX_GAP and mean is not None
                            else "UNKNOWN"
                        )

                        history.append((
                            previous_time,
                            now,
                            interval_state
                        ))

                        if dt > MAX_GAP:
                            closed_since = None
                            eye_state = "UNKNOWN"
                            open_since = None

                    # ===== Eye-State Hysteresis =====

                    if mean is None:

                        eye_state = "UNKNOWN"
                        closed_since = None
                        open_since = None

                    elif mean >= CLOSE_THRESHOLD:

                        eye_state = "CLOSED"

                    elif mean <= OPEN_THRESHOLD:

                        eye_state = "OPEN"

                    # Intermediate scores retain the last state.

                    if eye_state == "CLOSED":

                        open_since = None

                        if closed_since is None:
                            closed_since = now

                    elif eye_state == "OPEN":

                        closed_since = None

                        if open_since is None:
                            open_since = now

                        # Rearm after confirmed eye reopening.
                        if now - open_since >= 0.5:
                            alert_level = 0

                    else:
                        closed_since = None

                    duration = (
                        now - closed_since
                        if closed_since is not None
                        else 0.0
                    )

                    # ===== Rolling Eye-Closure Metric =====

                    cutoff = now - ROLLING_WINDOW

                    while history and history[0][1] <= cutoff:
                        history.popleft()

                    valid_time = 0.0
                    closed_time = 0.0

                    for t0, t1, state in history:

                        interval = max(
                            0, t1 - max(t0, cutoff)
                        )

                        if state in ("OPEN", "CLOSED"):
                            valid_time += interval

                        if state == "CLOSED":
                            closed_time += interval

                    closure_fraction = (
                        closed_time / valid_time
                        if valid_time > 0 else None
                    )

                    observation_time = min(
                        elapsed, ROLLING_WINDOW
                    )

                    coverage = (
                        valid_time / observation_time
                        if observation_time > 0 else 0.0
                    )

                    # ===== Obtain Latest IMU Measurement =====

                    with lock:
                        current_motion = motion.copy()

                    decision_time = time.monotonic()

                    updated = current_motion["updated"]

                    imu_valid = (
                        updated is not None
                        and decision_time - updated <= IMU_MAX_AGE
                        and current_motion["state"] != "UNKNOWN"
                    )

                    event_age = (
                        decision_time
                        - current_motion["event_time"]
                    )

                    recent_motion = (
                        imu_valid
                        and 0 <= event_age <= FUSION_WINDOW
                    )

                    new_motion_event = ""

                    if (
                        recent_motion
                        and current_motion["event_time"]
                        != last_motion_event
                    ):
                        new_motion_event = current_motion["event"]
                        last_motion_event = (
                            current_motion["event_time"]
                        )

                    # ===== Multimodal Decision Logic =====

                    fusion_state = "MONITORING"
                    requested_alert = 0

                    if eye_state == "UNKNOWN":

                        fusion_state = "TRACKING_UNAVAILABLE"

                    elif eye_state == "CLOSED":

                        fusion_state = "EYE_CLOSURE"

                        if duration >= REST_TIME:

                            fusion_state = "REST_RECOMMENDED"
                            requested_alert = 2

                        elif duration >= WARNING_TIME:

                            if recent_motion:

                                fusion_state = (
                                    "COMBINED_INDICATORS"
                                )
                                requested_alert = 2

                            else:

                                fusion_state = "POSSIBLE_FATIGUE"
                                requested_alert = 1

                    elif recent_motion or (
                        imu_valid
                        and current_motion["state"] in (
                            "DROOP_CANDIDATE",
                            "LOWERED_HEAD",
                            "NOD_CANDIDATE"
                        )
                    ):

                        fusion_state = "MOTION_ONLY"

                    # ===== Spoken Feedback =====

                    if requested_alert > alert_level:

                        alert_level = requested_alert

                        if requested_alert == 1:

                            alert_event = "WARNING"
                            speak("warning.wav")

                        elif requested_alert == 2:

                            alert_event = "REST"
                            speak("rest.wav")

                        print(
                            f"\nALERT: {alert_event} | "
                            f"{fusion_state}\n",
                            flush=True
                        )

                    service_audio()

                    # ===== Data Logging =====

                    writer.writerow([
                        round(elapsed, 4),
                        left,
                        right,
                        mean,
                        eye_state,
                        round(duration, 4),
                        closure_fraction,
                        coverage,
                        current_motion["pitch"] if imu_valid else None,
                        current_motion["velocity"] if imu_valid else None,
                        current_motion["state"] if imu_valid else "UNKNOWN",
                        current_motion["event"] if recent_motion else "",
                        round(event_age, 4) if recent_motion else None,
                        new_motion_event,
                        fusion_state,
                        alert_event
                    ])

                    if now - last_print >= 0.25:

                        score_text = (
                            f"{mean:.2f}"
                            if mean is not None else "N/A"
                        )

                        pitch = current_motion["pitch"]

                        pitch_text = (
                            f"{pitch:+.1f}"
                            if imu_valid and pitch is not None
                            else "N/A"
                        )

                        print(
                            f"Eye: {score_text} | "
                            f"{eye_state} | "
                            f"Closed: {duration:.2f}s | "
                            f"Pitch: {pitch_text} | "
                            f"{fusion_state}",
                            flush=True
                        )

                        file.flush()
                        last_print = now

                    previous_time = now
                    previous_state = eye_state

                    if not ok:
                        time.sleep(0.05)

    except KeyboardInterrupt:

        print("\nWakeFrame monitoring stopped.")

    finally:

        stop.set()

        if cap is not None:
            cap.release()

        if worker is not None:
            worker.join(timeout=3)

        if audio_process is not None:
            if audio_process.poll() is None:
                audio_process.terminate()
                audio_process.wait()

    print("Session saved:", log_path)


if __name__ == "__main__":
    main()
