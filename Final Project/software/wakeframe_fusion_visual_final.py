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


import os
from queue import SimpleQueue, Empty

# ===== Interactive Control Configuration =====

button_events = SimpleQueue()
button_candidate = None
button_stable = None
button_count = 0
button_next_poll = 0.0
button_error = False

muted = False
focus_end = None
focus_seconds = float(
    os.environ.get("WAKEFRAME_FOCUS_SECONDS", "300")
)

pending_audio = None
active_audio = None


# ===== Shared I2C Button Polling =====

def poll_buttons(i2c, now):
    global button_candidate, button_stable
    global button_count, button_next_poll, button_error

    if now < button_next_poll:
        return

    button_next_poll = now + 0.05

    if not i2c.try_lock():
        return

    try:
        data = bytearray(4)
        i2c.readfrom_into(0x3E, data)

    except OSError as exc:
        if not button_error:
            print("BUTTON READ ERROR:", exc, flush=True)

        button_error = True
        button_candidate = None
        button_stable = None
        button_count = 0
        return

    finally:
        i2c.unlock()

    button_error = False
    states = tuple(bool(x) for x in data[1:4])

    # Require two matching samples to debounce.
    if states != button_candidate:
        button_candidate = states
        button_count = 1
        return

    button_count += 1

    if button_count < 2:
        return

    if button_stable is not None:
        for letter, current, previous in zip(
            "ABC", states, button_stable
        ):
            if current and not previous:
                button_events.put(letter)

    button_stable = states


# ===== Interruptible Audio Playback =====

def stop_current_audio():
    global audio_process, active_audio

    if audio_process is not None:
        if audio_process.poll() is None:
            audio_process.terminate()

            try:
                audio_process.wait(timeout=0.25)
            except subprocess.TimeoutExpired:
                audio_process.kill()
                audio_process.wait()

    audio_process = None
    active_audio = None


def cancel_audio_kind(kind):
    global pending_audio

    if pending_audio and pending_audio[1] == kind:
        pending_audio = None

    if active_audio and active_audio[1] == kind:
        stop_current_audio()


def request_audio(filename, kind, priority):
    global pending_audio

    if muted:
        return False

    # Fatigue alerts take priority over optional audio.
    if active_audio:
        if active_audio[2] > priority:
            return False

        if priority >= 2 and active_audio[2] == 1:
            stop_current_audio()

    if pending_audio and pending_audio[2] > priority:
        return False

    pending_audio = (filename, kind, priority)
    return True


def service_audio():
    global audio_process, pending_audio, active_audio

    if muted:
        return

    if audio_process is not None:
        if audio_process.poll() is None:
            return

        audio_process = None
        active_audio = None

    if pending_audio is not None:
        active_audio = pending_audio
        pending_audio = None

        filename, kind, priority = active_audio

        audio_process = subprocess.Popen([
            "aplay", "-q",
            "-D", "plughw:CARD=UACDemoV10,DEV=0",
            str(AUDIO / filename)
        ])

        print("AUDIO PLAYBACK:", filename, flush=True)


def speak(filename):
    priority = 3 if filename == "rest.wav" else 2

    request_audio(filename, "fatigue", priority)
    service_audio()


# ===== Interactive Button Actions =====

def handle_controls():
    global muted, focus_end, pending_audio

    now = time.monotonic()

    while True:
        try:
            letter = button_events.get_nowait()
        except Empty:
            break

        if letter == "A":
            muted = not muted

            if muted:
                pending_audio = None
                stop_current_audio()

            print(
                "A: AUDIO MUTED" if muted
                else "A: AUDIO UNMUTED",
                flush=True
            )

        elif letter == "B":
            cancel_audio_kind("focus")

            if focus_end is None:
                focus_end = now + focus_seconds

                request_audio(
                    "interactive_focus_start.wav",
                    "focus", 1
                )

                print(
                    f"B: FOCUS STARTED - {focus_seconds:g}s",
                    flush=True
                )

            else:
                focus_end = None

                request_audio(
                    "interactive_focus_cancel.wav",
                    "focus", 1
                )

                print("B: FOCUS CANCELLED", flush=True)

        elif letter == "C":
            stretch_active = (
                active_audio is not None
                and active_audio[1] == "stretch"
            ) or (
                pending_audio is not None
                and pending_audio[1] == "stretch"
            )

            if stretch_active:
                cancel_audio_kind("stretch")
                print("C: STRETCH CANCELLED", flush=True)

            elif request_audio(
                "interactive_festive_final.wav", "stretch", 1
            ):
                print("C: STRETCH STARTED", flush=True)

            else:
                print(
                    "C: AUDIO MUTED OR ALERT ACTIVE",
                    flush=True
                )

    if focus_end is not None and now >= focus_end:
        focus_end = None

        request_audio(
            "interactive_focus_complete.wav",
            "focus", 1
        )

        print("FOCUS COMPLETE", flush=True)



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
            poll_buttons(i2c, now)
            service_pixels(i2c, now)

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
            pixels_off(i2c)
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

                    handle_controls()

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



# ===== Visual Feedback Mode =====

LED_HARDWARE = os.environ.get("WAKEFRAME_LED_HARDWARE") == "1"

BLACK = bytes([0xE0, 0, 0, 0])
RED = bytes([0xE1, 0, 0, 64])
GREEN = bytes([0xE1, 0, 64, 0])
OFF = BLACK * 8

stretch_end = 0.0
alert_until = 0.0
visual_alert = 0
focus_done_until = 0.0

pixel_frame = (OFF, time.monotonic())
last_packet = None
last_preview = None

power_ready = threading.Event()
power_fault = threading.Event()


# ===== Power Diagnostic =====

def power_watch():
    good = 0

    while not stop.is_set():
        try:
            result = subprocess.check_output(
                ["vcgencmd", "pmic_read_adc"],
                text=True, timeout=2
            )

            values = {}

            for line in result.splitlines():
                for key in (
                    "3V3_SYS_A", "3V3_SYS_V", "EXT5V_V"
                ):
                    if key in line:
                        values[key] = float(
                            line.split("=")[1][:-1]
                        )

            status = subprocess.check_output(
                ["vcgencmd", "get_throttled"],
                text=True, timeout=2
            ).strip()

            temperature = float(
                subprocess.check_output(
                    ["vcgencmd", "measure_temp"],
                    text=True, timeout=2
                ).split("=")[1].split("'")[0]
            )

            flags = int(status.split("=")[1], 16)
            active_fault = bool(flags & 0xF)

            if good == 0:
                print(
                    f"Historical flags: {hex(flags >> 16)} | "
                    f"Temperature: {temperature:.1f} C",
                    flush=True
                )

            if (
                temperature >= 75.0
                or not 3.2 <= values["3V3_SYS_V"] <= 3.4
                or not 4.75 <= values["EXT5V_V"] <= 5.25
                or active_fault
            ):
                raise RuntimeError(
                    f"POWER CHECK FAILED | "
                    f"Current={values['3V3_SYS_A']*1000:.1f} mA | "
                    f"3.3V={values['3V3_SYS_V']:.4f} V | "
                    f"5V={values['EXT5V_V']:.4f} V | "
                    f"Temperature={temperature:.1f} C | Status={status}"
                )

            if values["3V3_SYS_A"] > 0.120:
                print(
                    "SYSTEM CURRENT:",
                    round(values["3V3_SYS_A"] * 1000, 1),
                    "mA | Not a Qwiic-specific measurement",
                    flush=True
                )

            good += 1

            if good == 5:
                print("LED HARDWARE READY", flush=True)

            if good >= 5:
                power_ready.set()

        except Exception as exc:
            power_fault.set()
            power_ready.clear()

            print(
                "LED HARDWARE DISABLED:", exc,
                "| Continuing with terminal feedback.",
                flush=True
            )
            return

        stop.wait(0.5)


# ===== Shared I2C LED Output =====

def service_pixels(i2c, now):
    global last_packet

    if not LED_HARDWARE:
        return

    packet, updated = pixel_frame

    if (
        power_fault.is_set()
        or not power_ready.is_set()
        or now - updated > 0.75
    ):
        packet = OFF

    if packet == last_packet:
        return

    if not i2c.try_lock():
        return

    try:
        i2c.writeto(0x36, packet)
        last_packet = packet

    except OSError:
        if not power_fault.is_set():
            print("LED communication error", flush=True)

        power_fault.set()
        last_packet = None

    finally:
        i2c.unlock()


def pixels_off(i2c):
    if not LED_HARDWARE:
        return

    deadline = time.monotonic() + 1

    while time.monotonic() < deadline:
        if i2c.try_lock():
            try:
                i2c.writeto(0x36, OFF)
                print("All Pixels turned off.")
            except OSError:
                print("LED shutoff failed. Power down safely.")
            finally:
                i2c.unlock()
            return

        time.sleep(0.01)

    print("LED shutoff not confirmed. Power down safely.")


# ===== Visual Patterns =====

def update_visual():
    global pixel_frame, last_preview

    now = time.monotonic()
    colors = [BLACK] * 8

    if not muted:
        if now < alert_until:
            colors[0] = RED

            if visual_alert == 2:
                colors[1] = RED

        elif now < stretch_end:
            frame = int(now / 0.4) % 8

            colors[frame] = RED
            colors[(frame + 4) % 8] = GREEN

        elif focus_end is not None:
            remaining = max(0, focus_end - now)

            position = min(7, max(0,
                math.ceil(remaining / focus_seconds * 8) - 1
            ))

            colors[position] = GREEN

        elif now < focus_done_until:
            colors[0] = GREEN
            colors[7] = GREEN

    packet = b"".join(colors)

    assert sum(c != BLACK for c in colors) <= 2

    pixel_frame = (packet, now)

    preview = "".join(
        "R" if c == RED else
        "G" if c == GREEN else "."
        for c in colors
    )

    if preview != last_preview:
        print("PIXELS:", preview, flush=True)
        last_preview = preview


# ===== Replace Audio with Visual Feedback =====

def service_audio():
    pass


def speak(filename):
    global alert_until, visual_alert, stretch_end

    if muted:
        return

    visual_alert = 2 if filename == "rest.wav" else 1
    alert_until = time.monotonic() + 4

    # Fatigue feedback takes priority over festive effects.
    stretch_end = 0.0

    update_visual()


# ===== Visual Button Controls =====

def handle_controls():
    global muted, focus_end, stretch_end
    global focus_done_until, alert_until

    now = time.monotonic()

    while True:
        try:
            letter = button_events.get_nowait()
        except Empty:
            break

        if letter == "A":
            muted = not muted

            if muted:
                stretch_end = 0.0
                alert_until = 0.0
                focus_done_until = 0.0

            print(
                "A: VISUAL FEEDBACK DISABLED" if muted
                else "A: VISUAL FEEDBACK ENABLED",
                flush=True
            )

        elif letter == "B":
            if focus_end is None:
                focus_end = now + focus_seconds
                print("B: FOCUS STARTED", flush=True)
            else:
                focus_end = None
                print("B: FOCUS CANCELLED", flush=True)

        elif letter == "C":
            if now < stretch_end:
                stretch_end = 0.0
                print("C: CANDY CANE CANCELLED", flush=True)

            elif not muted and now >= alert_until:
                stretch_end = now + 20
                print("C: CANDY CANE STARTED", flush=True)

            else:
                print("C: VISUAL FEEDBACK UNAVAILABLE",
                      flush=True)

    if focus_end is not None and now >= focus_end:
        focus_end = None

        if not muted:
            focus_done_until = now + 4

        print("FOCUS COMPLETE - TAKE A BREAK", flush=True)

    update_visual()


def run_visual():
    print("WAKEFRAME | VISUAL FEEDBACK MODE")
    print("Speaker playback disabled.")
    print(f"Focus duration: {focus_seconds:g} seconds")

    if LED_HARDWARE:
        threading.Thread(
            target=power_watch,
            daemon=True
        ).start()
    else:
        print("Terminal preview only; physical LEDs disabled.")

    try:
        main()
    finally:
        stop.set()


if __name__ == "__main__":
    run_visual()
