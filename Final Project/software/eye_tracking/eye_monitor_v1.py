import time
import csv
import subprocess
from collections import deque
from datetime import datetime
from pathlib import Path

import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

# ===== Detection Parameters =====

CLOSE_THRESHOLD = 0.50
OPEN_THRESHOLD = 0.25
WARNING_TIME = 1.0
REST_TIME = 2.0
MAX_GAP = 0.2
WINDOW = 30.0

ROOT = Path.home() / "WakeFrame"
AUDIO = ROOT / "audio"
DATA = ROOT / "data"

DATA.mkdir(parents=True, exist_ok=True)

# ===== Nonblocking Audio Feedback =====

audio_process = None

def play_alert(filename):
    global audio_process

    # Prevent overlapping spoken alerts.
    # A higher-priority alert can replace an earlier one.
    if audio_process is not None:
        if audio_process.poll() is None:
            audio_process.terminate()
            audio_process.wait(timeout=1)

    audio_process = subprocess.Popen([
        "aplay", "-q", str(AUDIO / filename)
    ])

# ===== MediaPipe Initialization =====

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

# ===== Camera Initialization =====

cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

if not cap.isOpened():
    raise RuntimeError("Camera could not be opened")

# ===== Monitoring State =====

closed_since = None
previous_time = None
previous_state = "UNKNOWN"

eye_state = "UNKNOWN"
alert_level = 0

last_ms = -1
last_print = 0
history = deque()

stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
log_path = DATA / f"eye_monitor_{stamp}.csv"

# ===== Live Monitoring =====

try:
    with vision.FaceLandmarker.create_from_options(options) as detector:
        with log_path.open("w", newline="") as file:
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
                "alert_level",
                "event"
            ])

            start = time.monotonic()

            print("\nWakeFrame Phase 1 Online")
            print("Monitoring eyes continuously.")
            print("Press Ctrl+C to stop.\n", flush=True)

            while True:
                ok, frame = cap.read()
                now = time.monotonic()
                elapsed = now - start

                left = right = mean = None
                event = ""

                # Extract blink scores from valid facial detections.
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

                    if result.face_landmarks and result.face_blendshapes:
                        scores = {
                            item.category_name: item.score
                            for item in result.face_blendshapes[0]
                        }

                        left = scores.get("eyeBlinkLeft")
                        right = scores.get("eyeBlinkRight")

                        if left is not None and right is not None:
                            mean = (left + right) / 2

                # Missing or stale measurements break closure continuity.
                if previous_time is not None:
                    dt = now - previous_time

                    if dt > MAX_GAP:
                        closed_since = None
                        eye_state = "UNKNOWN"
                        alert_level = 0
                    else:
                        history.append((
                            previous_time,
                            now,
                            previous_state
                        ))

                # Hysteresis reduces unstable state switching.
                if mean is None:
                    eye_state = "UNKNOWN"
                    closed_since = None
                    alert_level = 0

                elif mean >= CLOSE_THRESHOLD:
                    eye_state = "CLOSED"

                    if closed_since is None:
                        closed_since = now

                elif mean <= OPEN_THRESHOLD:
                    eye_state = "OPEN"
                    closed_since = None
                    alert_level = 0

                # Calculate uninterrupted closure duration.
                duration = (
                    now - closed_since
                    if closed_since is not None
                    else 0.0
                )

                # Escalate feedback only once per closure event.
                if eye_state == "CLOSED":

                    if duration >= REST_TIME and alert_level < 2:
                        alert_level = 2
                        event = "REST_RECOMMENDATION"

                        print("\nALERT: Time to get some rest.\n")
                        play_alert("rest.wav")

                    elif duration >= WARNING_TIME and alert_level < 1:
                        alert_level = 1
                        event = "FATIGUE_WARNING"

                        print("\nALERT: Consider taking a break.\n")
                        play_alert("warning.wav")

                # Calculate rolling closure fraction using valid time.
                cutoff = now - WINDOW

                while history and history[0][1] <= cutoff:
                    history.popleft()

                valid_time = 0.0
                closed_time = 0.0

                for t0, t1, state in history:
                    interval = max(
                        0.0, t1 - max(t0, cutoff)
                    )

                    if state in ("OPEN", "CLOSED"):
                        valid_time += interval

                    if state == "CLOSED":
                        closed_time += interval

                observed_window = min(elapsed, WINDOW)

                coverage = (
                    valid_time / observed_window
                    if observed_window > 0
                    else 0.0
                )

                closure_fraction = (
                    closed_time / valid_time
                    if valid_time > 0
                    else None
                )

                # Log measurements and alert events.
                writer.writerow([
                    round(elapsed, 4),
                    left,
                    right,
                    mean,
                    eye_state,
                    round(duration, 4),
                    closure_fraction,
                    coverage,
                    alert_level,
                    event
                ])

                # Limit terminal output while maintaining full sampling.
                if now - last_print >= 0.25:
                    score_text = (
                        f"{mean:.3f}"
                        if mean is not None
                        else "N/A"
                    )

                    fraction_text = (
                        f"{100 * closure_fraction:.1f}%"
                        if closure_fraction is not None
                        else "N/A"
                    )

                    print(
                        f"Score: {score_text} | "
                        f"{eye_state:7s} | "
                        f"Closure: {duration:.2f}s | "
                        f"Rolling: {fraction_text} | "
                        f"Alert: {alert_level}",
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
    cap.release()

    if audio_process is not None:
        if audio_process.poll() is None:
            audio_process.terminate()
            audio_process.wait()

print("Session saved:", log_path)
