import time
import csv
from pathlib import Path
import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

# Initialize the working facial landmark model.
model = Path.home() / "WakeFrame/models/face_landmarker.task"

options = vision.FaceLandmarkerOptions(
    base_options=python.BaseOptions(
        model_asset_path=str(model)
    ),
    running_mode=vision.RunningMode.VIDEO,
    num_faces=1,
    output_face_blendshapes=True
)

# Configure the USB webcam.
cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

if not cap.isOpened():
    raise RuntimeError("Camera could not be opened")

# Preserve timestamped measurements for analysis.
output = Path.home() / "WakeFrame/data"
output.mkdir(parents=True, exist_ok=True)

log_path = output / "live_eye_test.csv"

start = time.monotonic()
last_ms = -1
frames = 0
valid = 0

try:
    with vision.FaceLandmarker.create_from_options(options) as detector:
        with log_path.open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow([
                "elapsed_s", "left_blink",
                "right_blink", "mean_blink", "tracking"
            ])

            start = time.monotonic()
            print("Monitoring eyes for 30 seconds...", flush=True)

            while time.monotonic() - start < 30:
                ok, frame = cap.read()
                elapsed = time.monotonic() - start

                if not ok:
                    writer.writerow([elapsed, "", "", "", "UNKNOWN"])
                    continue

                frames += 1
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

                image = mp.Image(
                    image_format=mp.ImageFormat.SRGB,
                    data=rgb
                )

                stamp = max(last_ms + 1, int(elapsed * 1000))
                last_ms = stamp

                result = detector.detect_for_video(image, stamp)

                scores = {}
                if result.face_landmarks and result.face_blendshapes:
                    scores = {
                        item.category_name: item.score
                        for item in result.face_blendshapes[0]
                    }

                if "eyeBlinkLeft" in scores and "eyeBlinkRight" in scores:
                    left = scores["eyeBlinkLeft"]
                    right = scores["eyeBlinkRight"]
                    mean = (left + right) / 2
                    valid += 1

                    print(
                        f"{elapsed:5.1f}s | "
                        f"L: {left:.3f} | R: {right:.3f} | "
                        f"Mean: {mean:.3f}",
                        flush=True
                    )

                    writer.writerow([
                        elapsed, left, right, mean, "VALID"
                    ])
                else:
                    print(f"{elapsed:5.1f}s | UNKNOWN", flush=True)
                    writer.writerow([
                        elapsed, "", "", "", "UNKNOWN"
                    ])

except KeyboardInterrupt:
    print("Test stopped.")

finally:
    cap.release()

print("Frames processed:", frames)
print("Valid detections:", valid)

if frames:
    print(f"Tracking coverage: {100 * valid / frames:.1f}%")

print("Saved:", log_path)
