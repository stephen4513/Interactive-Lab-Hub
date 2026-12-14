#!/usr/bin/env python3
"""WakeFrame: Pi 5 prototype with a USB eye camera, optional IMU, USB speaker alerts and a XIAO status light."""

import argparse
from contextlib import ExitStack
import csv
from importlib.util import find_spec
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import struct
import wave
from statistics import median
import subprocess
import sys
from tempfile import NamedTemporaryFile
import threading
import time
from urllib.request import ProxyHandler, build_opener
import venv


HERE = Path(__file__).resolve().parent
PREVIEW = "http://127.0.0.1:8765/stream"
MAX_GAP = 0.20
MODEL_NAME = "wakeframe_eye.npz"
DEFAULT_ROI = (0.28, 0.27, 0.68, 0.70)
FEATURE_COUNT = 32 * 24 * 2
IMU_PROTOCOL = "wakeframe-imu-v1"
UINT32_MASK = (1 << 32) - 1


class AlertRules:
    """Phase 2 timing and hysteresis, with an explicit tracking-loss state."""

    def __init__(self):
        self.eye = "UNKNOWN"
        self.closed_at = None
        self.open_at = None
        self.previous = None
        self.level = 0

    def update(self, now, score, head_event=None):
        if self.previous is not None and not 0 <= now - self.previous <= MAX_GAP:
            self.eye = "UNKNOWN"
            self.closed_at = self.open_at = None
        self.previous = now

        if score is None or not math.isfinite(score) or not 0 <= score <= 1:
            self.eye = "UNKNOWN"
        elif score >= 0.50:
            self.eye = "CLOSED"
        elif score <= 0.25:
            self.eye = "OPEN"

        if self.eye == "OPEN":
            self.closed_at = None
            if self.open_at is None:
                self.open_at = now
            if now - self.open_at >= 0.5:
                self.level = 0
            return "MONITORING", None

        self.open_at = None
        if self.eye == "UNKNOWN":
            self.closed_at = None
            return "TRACKING_UNAVAILABLE", None

        if self.closed_at is None:
            self.closed_at = now
        duration = now - self.closed_at
        recent_head = head_event is not None and 0 <= now - head_event <= 3
        requested = 0
        if duration >= 2 or (duration >= 1 and recent_head):
            requested = 2
            status = "COMBINED_INDICATORS" if duration < 2 else "PROLONGED_CLOSURE"
        elif duration >= 1:
            requested, status = 1, "POSSIBLE_DROWSINESS"
        else:
            status = "EYES_CLOSED"

        if requested > self.level:
            self.level = requested
            return status, "URGENT" if requested == 2 else "WARNING"
        return status, None


def wrap_degrees(angle):
    return (angle + 180) % 360 - 180


def pitch_angle(accel, axis):
    """Use the two accelerometer axes perpendicular to the pitch axis."""
    return math.degrees(math.atan2(-accel[(axis + 1) % 3], accel[(axis + 2) % 3]))


class HeadMotion:
    def __init__(self, neutral, gyro_bias, axis, direction):
        self.neutral = neutral
        self.gyro_bias = gyro_bias
        self.axis = axis
        self.direction = direction
        self.pitch = None
        self.last_sample = None
        self.droop_since = None
        self.nod_since = None
        self.nod_peak = 0.0
        self.lowered = False
        self.last_event = None

    def update(self, now, accel, gyro):
        if not 7 <= math.hypot(*accel) <= 12.5:
            self.pitch = self.last_sample = self.droop_since = self.nod_since = None
            self.lowered = False
            self.last_event = None
            return None, "UNKNOWN", None

        raw = self.direction * wrap_degrees(pitch_angle(accel, self.axis) - self.neutral)
        rate = -self.direction * (gyro[self.axis] - self.gyro_bias)
        if self.last_sample is None or now - self.last_sample > MAX_GAP:
            self.pitch = raw
            self.droop_since = self.nod_since = self.last_event = None
            self.lowered = False
        else:
            alpha = 1 - math.exp(-(now - self.last_sample) / 0.12)
            self.pitch += alpha * wrap_degrees(raw - self.pitch)
        self.last_sample = now

        if self.pitch < 6:
            self.lowered = False
        if self.pitch < 12 or abs(rate) >= 0.7 or self.lowered:
            self.droop_since = None
        elif self.droop_since is None:
            self.droop_since = now

        event = None
        if rate >= 0.7 and self.nod_since is None:
            self.nod_since, self.nod_peak = now, self.pitch
        if self.nod_since is not None:
            self.nod_peak = max(self.nod_peak, self.pitch)
            if now - self.nod_since > 3:
                self.nod_since = None
            elif self.nod_peak >= 12 and self.nod_peak - self.pitch >= 8 and rate < 0:
                self.nod_since = None
                event = "NOD_RECOVERY"

        if self.droop_since is not None and now - self.droop_since >= 1.5:
            self.lowered = True
            self.droop_since = None
            event = "SUSTAINED_DROOP"
        if event and (self.last_event is None or now - self.last_event >= 3):
            self.last_event = now
            print("IMU EVENT", event, flush=True)

        state = "MONITORING"
        if self.lowered:
            state = "LOWERED_HEAD"
        elif self.nod_since is not None:
            state = "NOD_CANDIDATE"
        elif self.droop_since is not None:
            state = "DROOP_CANDIDATE"
        return self.pitch, state, self.last_event


class SensorWorker:
    """Publish only the newest sample, so processing never replays a backlog."""

    def __init__(self, read, stop, label):
        self.sample = None
        self.error = None
        self.thread = threading.Thread(
            target=self.run, args=(read, stop, label), name=label, daemon=True
        )

    def run(self, read, stop, label):
        try:
            for sample in read():
                if stop.is_set():
                    break
                self.sample = sample
        except Exception as exc:
            self.sample = None
            self.error = f"{label}: {exc}"
            print(self.error, flush=True)


def i2c_samples(stop, address):
    import board
    from adafruit_lsm6ds.lsm6ds3trc import LSM6DS3TRC

    bus = board.I2C()
    try:
        addresses = (0x6A, 0x6B) if address is None else (address,)
        failures = []
        for candidate in addresses:
            try:
                imu = LSM6DS3TRC(bus, address=candidate)
                print(f"IMU: LSM6DS3TR-C at 0x{candidate:02X}.", flush=True)
                break
            except (OSError, RuntimeError, ValueError) as exc:
                failures.append(f"0x{candidate:02X}: {exc}")
        else:
            devices = None
            if bus.try_lock():
                try:
                    devices = bus.scan()
                finally:
                    bus.unlock()
            if devices is None:
                visible = "bus was busy"
            else:
                visible = ", ".join(f"0x{addr:02X}" for addr in devices) or "none"
            raise RuntimeError(f"could not find the LSM6DS3TR-C ({'; '.join(failures)}); "
                               f"devices visible on the Pi's I2C bus: {visible}")
        while not stop.is_set():
            yield time.monotonic(), imu.acceleration, imu.gyro
            stop.wait(0.02)
    finally:
        bus.deinit()


def xiao_usb_devices():
    """Report only board identity, without collecting USB serial numbers."""
    reported = []
    for device in Path("/sys/bus/usb/devices").iterdir():
        fields = {}
        for name in ("manufacturer", "product", "idVendor", "idProduct"):
            try:
                fields[name] = (device / name).read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                fields[name] = ""
        label = " ".join((fields["manufacturer"], fields["product"])).strip()
        if fields["idVendor"] == "2886" or xiao_label(label):
            reported.append(f"{label or 'Seeed USB device'} ({fields['idVendor']}:{fields['idProduct']})")
    return reported


def xiao_label(label):
    return any(hint in label.lower() for hint in ("xiao", "seeed", "nrf52"))


def imu_serial_port(override):
    from serial.tools.list_ports import comports

    if override:
        return override
    ports = [p for p in comports() if p.device.startswith(("/dev/ttyACM", "/dev/ttyUSB"))]
    candidates = [p for p in ports if p.vid == 0x2886 or xiao_label(f"{p.manufacturer} {p.description}")]
    if len(candidates) == 1:
        port = candidates[0]
    elif not candidates and len(ports) == 1:
        port = ports[0]
    else:
        if ports:
            visible = ", ".join(f"{p.device} ({p.description})" for p in ports)
            raise RuntimeError(f"select the XIAO explicitly with --imu-port; USB serial ports: {visible}")
        devices = ", ".join(xiao_usb_devices())
        if devices:
            raise RuntimeError(f"USB detected {devices}, but it exposes no serial port")
        raise RuntimeError("the Pi sees no XIAO USB serial port or Seeed USB device; check the data cable and board")
    print(f"IMU USB port: {port.device} ({port.description}).", flush=True)
    return port.device


def decode_imu_packet(line):
    if not line.endswith(b"\n"):
        return None
    try:
        packet = json.loads(line)
    except (ValueError, UnicodeError):
        return None
    if not isinstance(packet, dict) or packet.get("protocol") != IMU_PROTOCOL:
        return None
    if isinstance(packet.get("error"), str):
        raise RuntimeError(packet["error"][:120])
    sequence, sample_ms = packet.get("seq"), packet.get("sample_ms")
    if any(type(value) is not int or not 0 <= value <= UINT32_MASK for value in (sequence, sample_ms)):
        return None
    vectors = (packet.get("accel_mps2"), packet.get("gyro_rad_s"))
    for vector, maximum in zip(vectors, (180, 40)):
        if not isinstance(vector, list) or len(vector) != 3:
            return None
        if any(type(value) not in (int, float) or not -maximum <= value <= maximum for value in vector):
            return None
    return sequence, sample_ms, tuple(vectors[0]), tuple(vectors[1])


class ImuClock:
    """Convert device ticks to host time and reject repeated or buffered packets."""

    def __init__(self):
        self.previous = None
        self.elapsed_ms = 0
        self.origin = None

    def observe(self, sequence, sample_ms, arrived):
        if self.previous is not None:
            previous_sequence, previous_ms = self.previous
            advance = (sequence - previous_sequence) & UINT32_MASK
            interval = (sample_ms - previous_ms) & UINT32_MASK
            if not 0 < advance < (1 << 31) or not 0 < interval < (1 << 31):
                return None
            self.elapsed_ms += interval
        self.previous = sequence, sample_ms
        elapsed = self.elapsed_ms / 1000
        candidate = arrived - elapsed
        self.origin = candidate if self.origin is None else min(self.origin, candidate)
        sampled_at = self.origin + elapsed
        return sampled_at if arrived - sampled_at <= MAX_GAP else None


def serial_samples(stop, override, baud, diagnostic=False):
    import serial

    port = imu_serial_port(override)
    with serial.Serial(port, baud, timeout=0.20, exclusive=True) as source:
        source.reset_input_buffer()
        clock = ImuClock()
        deadline = time.monotonic() + 4
        observed_lines = 0
        while not stop.is_set():
            line = source.read_until(size=384)
            now = time.monotonic()
            if line.endswith(b"\n"):
                observed_lines += 1
            packet = decode_imu_packet(line)
            if packet is None and diagnostic and line.endswith(b"\n") and observed_lines <= 3:
                preview = line[:120].decode("utf-8", errors="replace").strip()
                if preview:
                    print(f"XIAO serial sample (unrecognized): {preview!r}", flush=True)
            if packet is not None:
                sequence, sample_ms, accel, gyro = packet
                stamp = clock.observe(sequence, sample_ms, now)
                if stamp is not None:
                    deadline = now + 4
                    yield stamp, accel, gyro
            if now >= deadline:
                if observed_lines:
                    raise RuntimeError(f"{port} sent {observed_lines} serial lines but no fresh {IMU_PROTOCOL} "
                                       "samples; check the board firmware and baud")
                raise RuntimeError(f"{port} opened but sent no IMU serial data; check the board firmware")


def read_imu(stop, args, axis, direction):
    if args.imu_address is not None:
        samples = i2c_samples(stop, args.imu_address)
    else:
        samples = serial_samples(stop, args.imu_port, args.imu_baud, args.check)
    try:
        first = next(samples, None)
        if first is None or stop.is_set():
            return
        print("IMU: hold your head and the sensor still in a neutral position for five seconds.", flush=True)
        deadline = first[0] + 5
        angles, bias = [], []
        for now, accel, gyro in samples:
            if stop.is_set():
                return
            if now >= deadline:
                break
            plane = math.hypot(accel[(axis + 1) % 3], accel[(axis + 2) % 3])
            if 7 <= math.hypot(*accel) <= 12.5 and plane >= 4 and math.hypot(*gyro) < 0.20:
                angles.append(pitch_angle(accel, axis))
                bias.append(gyro[axis])
        if stop.is_set():
            return
        if len(angles) < 50:
            raise RuntimeError("neutral calibration failed. Hold still and verify the pitch axis")
        reference = angles[0]
        neutral = wrap_degrees(reference + median(wrap_degrees(a - reference) for a in angles))
        motion = HeadMotion(neutral, median(bias), axis, direction)
        print("IMU calibrated. A forward head dip should show positive pitch.", flush=True)
        for now, accel, gyro in samples:
            yield now, *motion.update(now, accel, gyro)
    finally:
        samples.close()


def preview_frames(url, cv2, np, stop):
    client = build_opener(ProxyHandler({}))
    with client.open(url, timeout=3) as stream:
        boundary = stream.headers.get_boundary()
        if not boundary:
            raise RuntimeError("the preview did not return a multipart camera feed")
        marker = b"--" + boundary.encode("ascii")
        while not stop.is_set():
            line = stream.readline()
            if not line:
                break
            if line.strip() != marker:
                continue
            headers = {}
            while (line := stream.readline()).strip():
                name, _, value = line.partition(b":")
                headers[name.lower()] = value.strip()
            length = int(headers.get(b"content-length", 0))
            if not 0 < length <= 4 * 1024 * 1024:
                raise RuntimeError("invalid frame length in the camera preview")
            data = stream.read(length)
            if len(data) != length:
                break
            frame = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
            if frame is not None:
                yield time.monotonic(), frame


def camera_candidates(source):
    """The requested device first, then the same USB camera under any new /dev/video number."""
    yield int(source) if source.isdecimal() else source
    for link in sorted(Path("/dev/v4l/by-id").glob("*video-index0")):
        yield str(link)


def read_camera(source, cv2, np, stop):
    if source.startswith(("http://", "https://")):
        yield from preview_frames(source, cv2, np, stop)
        if not stop.is_set():
            raise RuntimeError("camera stopped delivering frames")
        return
    ever_opened = False
    lost_at = None
    while not stop.is_set():
        cap = None
        for device in camera_candidates(source):
            cap = cv2.VideoCapture(device, cv2.CAP_V4L2)
            if cap.isOpened():
                break
            cap.release()
            cap = None
        if cap is None:
            if not ever_opened:
                raise RuntimeError(f"could not open {source}. Use the preview URL if the preview is running")
            if lost_at is not None and time.monotonic() - lost_at > 60:
                raise RuntimeError("camera disconnected and did not come back within 60 s")
            time.sleep(1.0)  # USB reset: wait for the camera to come back
            continue
        try:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            if lost_at is not None:
                print("Camera reconnected.", flush=True)
            ever_opened, lost_at = True, None
            while not stop.is_set():
                ok, frame = cap.read()
                if not ok:
                    break
                yield time.monotonic(), frame
        finally:
            cap.release()
        if not stop.is_set():
            lost_at = time.monotonic()
            print("Camera dropped (USB reset?). Reconnecting...", flush=True)
            time.sleep(1.0)


def eye_features(cv2, np, frame, roi):
    height, width = frame.shape[:2]
    x, y, w, h = roi
    region = frame[round(y * height):round((y + h) * height),
                   round(x * width):round((x + w) * width)]
    if region.shape[0] < 24 or region.shape[1] < 32:
        return None
    gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (32, 24), interpolation=cv2.INTER_AREA).astype(np.float32)
    average, contrast = small.mean(), small.std()
    if not 12 <= average <= 242 or contrast < 8:
        return None
    normalized = (small - average) / contrast
    vertical_edges = cv2.Sobel(normalized, cv2.CV_32F, 0, 1, ksize=3)
    return np.concatenate((normalized.ravel(), np.clip(vertical_edges.ravel() * 0.15, -2, 2)))


def class_distances(np, features, centers):
    # Retain one centroid per calibration round to allow minor shifts in the glasses.
    return np.mean((centers - features) ** 2, axis=-1).min(axis=1)


def fit_eye_model(np, rounds):
    centers = np.stack([np.stack([samples.mean(axis=0) for samples in group]) for group in rounds])
    accepted = [[], []]
    totals = [0, 0]
    for label, group in enumerate(rounds):
        for held_out, samples in enumerate(group):
            training = np.delete(centers, held_out, axis=1)
            for features in samples:
                distances = class_distances(np, features, training)
                totals[label] += 1
                if distances[label] < 0.82 * distances[1 - label]:
                    accepted[label].append(float(distances[label]))
    coverage = [len(values) / total for values, total in zip(accepted, totals)]
    if min(coverage) < 0.60:
        raise RuntimeError(
            f"open/closed calibration did not separate reliably ({coverage[0]:.0%} open, "
            f"{coverage[1]:.0%} closed). Center and focus the eye, then repeat calibration"
        )
    limits = np.array([max(0.04, np.percentile(values, 95) * 1.8) for values in accepted])
    return centers, limits, coverage


class EyeClassifier:
    """Nearest-centroid open/closed classifier.

    Forgiving by default: it picks whichever class is closer instead of demanding a
    near-perfect match, holds the last answer through short glitches (up to HOLD_S),
    and smooths over the last few frames. Use --strict for the original behaviour."""

    HOLD_S = 0.6

    def __init__(self, path, cv2, np, strict=False):
        self.cv2, self.np, self.strict = cv2, np, strict
        with np.load(path, allow_pickle=False) as model:
            self.centers = model["centers"]
            self.limits = model["limits"]
            self.roi = validate_roi(model["roi"])
        if (self.centers.ndim != 3 or self.centers.shape[0] != 2 or self.centers.shape[1] < 2
                or self.centers.shape[2] != FEATURE_COUNT or self.limits.shape != (2,)):
            raise ValueError("unrecognized eye model; run eye calibration again")
        if not np.isfinite(self.centers).all() or not np.isfinite(self.limits).all() or (self.limits <= 0).any():
            raise ValueError("invalid eye model; run eye calibration again")
        self.recent = []          # last few labels (0 open, 1 closed)
        self.last_good = None     # (time, label)

    def raw_label(self, frame):
        features = eye_features(self.cv2, self.np, frame, self.roi)
        if features is None:
            return None
        distances = class_distances(self.np, features, self.centers)
        label = int(distances.argmin())
        if self.strict:
            if distances[label] > self.limits[label] or distances[label] >= 0.82 * distances[1 - label]:
                return None
            return label
        # Forgiving: reject only frames that look like neither class at all,
        # or that sit almost exactly between the two.
        if distances[label] > 4 * self.limits[label] or distances[label] >= 0.97 * distances[1 - label]:
            return None
        return label

    def score(self, frame):
        label = self.raw_label(frame)
        if self.strict:
            return None if label is None else float(label)
        now = time.monotonic()
        if label is None:
            if self.last_good is not None and now - self.last_good[0] <= self.HOLD_S:
                return float(self.last_good[1])
            self.recent.clear()
            return None
        self.recent = (self.recent + [label])[-5:]
        smoothed = 1 if sum(self.recent) * 2 > len(self.recent) else 0
        self.last_good = (now, smoothed)
        return float(smoothed)


class YoloEyeClassifier:
    """Pretrained YOLOv8 open/closed eye detector (ONNX, run with onnxruntime).

    Takes the most confident detection in the frame: a class whose name contains
    "clos" counts as closed, anything else ("open") as open. Same smoothing and
    glitch-hold as the calibrated classifier. No per-user calibration needed."""

    HOLD_S = 0.8

    def __init__(self, path, cv2, np, conf=0.25, pad=1.0):
        import ast
        import onnxruntime as ort
        self.cv2, self.np, self.conf, self.pad = cv2, np, conf, pad
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self.session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        model_input = self.session.get_inputs()[0]
        self.input_name = model_input.name
        self.half = "float16" in model_input.type
        shape = model_input.shape
        meta = self.session.get_modelmeta().custom_metadata_map
        try:
            trained = ast.literal_eval(meta.get("imgsz", "[640, 640]"))
            trained = (int(trained[0]), int(trained[1])) if isinstance(trained, (list, tuple)) else (int(trained),) * 2
        except (ValueError, SyntaxError, TypeError, IndexError):
            trained = (640, 640)
        self.size = (shape[2] if isinstance(shape[2], int) else trained[0],
                     shape[3] if isinstance(shape[3], int) else trained[1])
        try:
            names = ast.literal_eval(meta.get("names", "{}"))
        except (ValueError, SyntaxError):
            names = {}
        self.names = {int(k): str(v) for k, v in names.items()} if isinstance(names, dict) else {}
        self.closed_ids = {k for k, v in self.names.items() if "clos" in v.lower()}
        if not self.closed_ids:
            raise RuntimeError(f"YOLO model classes {self.names or '(none)'} have no 'closed' class")
        self.recent = []
        self.last_good = None
        self.last_print = 0.0
        self.last_detection = "none"
        print(f"YOLO eye model: {path} | input {self.size[1]}x{self.size[0]} | pad {self.pad} | classes {self.names}", flush=True)

    def detect(self, frame):
        cv2, np = self.cv2, self.np
        height, width = self.size
        h0, w0 = frame.shape[:2]
        # pad > 1 shrinks the picture inside a grey border, so a close-up eye looks farther away.
        scale = min(width / w0, height / h0) / self.pad
        resized = cv2.resize(frame, (round(w0 * scale), round(h0 * scale)), interpolation=cv2.INTER_LINEAR)
        canvas = np.full((height, width, 3), 114, np.uint8)
        top, left = (height - resized.shape[0]) // 2, (width - resized.shape[1]) // 2
        canvas[top:top + resized.shape[0], left:left + resized.shape[1]] = resized
        blob = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        if self.half:
            blob = blob.astype(np.float16)
        output = np.asarray(self.session.run(None, {self.input_name: blob})[0], dtype=np.float32)[0]
        if output.shape[0] > output.shape[1]:
            output = output.T
        scores = output[4:]
        if scores.size == 0:
            return None, 0.0
        cls, anchor = np.unravel_index(int(scores.argmax()), scores.shape)
        return int(cls), float(scores[cls, anchor])

    def score(self, frame):
        cls, conf = self.detect(frame)
        now = time.monotonic()
        label = None
        if cls is not None and conf >= self.conf:
            label = 1 if cls in self.closed_ids else 0
            self.last_detection = f"{self.names.get(cls, cls)} {conf:.2f}"
        else:
            self.last_detection = f"nothing above {self.conf:.2f} (best {conf:.2f})"
        if now - self.last_print >= 1.0:
            self.last_print = now
            print(f"  YOLO: {self.last_detection}", flush=True)
        if label is None:
            if self.last_good is not None and now - self.last_good[0] <= self.HOLD_S:
                return float(self.last_good[1])
            self.recent.clear()
            return None
        self.recent = (self.recent + [label])[-3:]
        smoothed = 1 if sum(self.recent) * 2 > len(self.recent) else 0
        self.last_good = (now, smoothed)
        return float(smoothed)


def calibration_samples(camera, cv2, np, roi):
    samples, previous = [], None
    starts = time.monotonic() + 0.65
    deadline = starts + 2.25
    while time.monotonic() < deadline:
        if camera.error:
            raise RuntimeError(camera.error)
        sample = camera.sample
        now = time.monotonic()
        if sample is not None and starts <= sample[0] and now - sample[0] <= MAX_GAP:
            stamp, frame = sample
            if stamp != previous:
                previous = stamp
                features = eye_features(cv2, np, frame, roi)
                if features is not None:
                    samples.append(features)
                time.sleep(0.07)
                continue
        time.sleep(0.02)
    if len(samples) < 8:
        raise RuntimeError("too few well-lit, in-focus camera samples for calibration")
    return np.stack(samples)


def calibrate_eye(args, cv2, np):
    region = args.eye_roi
    stop = threading.Event()
    camera = SensorWorker(lambda: read_camera(args.camera, cv2, np, stop), stop, "Camera")
    rounds = ([], [])
    print("Keep the camera still. Use your other eye to read the prompts.", flush=True)
    camera.thread.start()
    try:
        print("Calibration begins in 6 seconds. Look straight ahead.", flush=True)
        time.sleep(6)
        gazes = ["straight ahead", "slightly left", "slightly right", "slightly up",
                 "slightly down", "straight ahead and relax your face", "straight ahead"]
        total = args.rounds
        for index in range(1, total + 1):
            gaze = gazes[(index - 1) % len(gazes)]
            print(f"Round {index}/{total}: look {gaze} with your eye open. Sampling in 4 seconds.", flush=True)
            time.sleep(4)
            print("OPEN: hold for 3 seconds.", flush=True)
            rounds[0].append(calibration_samples(camera, cv2, np, region))
            print("Get ready to close the filmed eye gently. Sampling in 4 seconds.", flush=True)
            time.sleep(4)
            print("CLOSED: hold for 3 seconds.", flush=True)
            rounds[1].append(calibration_samples(camera, cv2, np, region))
            print("Open your eye and relax.", flush=True)
        centers, limits, coverage = fit_eye_model(np, rounds)
        path = model_path(args.model)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with NamedTemporaryFile(dir=path.parent, delete=False) as file:
                temporary = Path(file.name)
                np.savez_compressed(file, centers=centers, limits=limits, roi=region)
            temporary.replace(path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        print(f"Eye calibration saved: {path} (held-out open {coverage[0]:.0%}, closed {coverage[1]:.0%}).", flush=True)
    finally:
        stop.set()
        camera.thread.join(timeout=3.5)


class Buzz:
    """Optional GPIO output. Patterns run without sleeping in the detector."""

    def __init__(self, pin, mode, active_low):
        self.device = None
        self.mode = mode
        self.started = None
        if pin is None:
            return
        from gpiozero import Buzzer, PWMOutputDevice

        if mode == "passive":
            self.device = PWMOutputDevice(pin, active_high=not active_low, frequency=2300)
        else:
            self.device = Buzzer(pin, active_high=not active_low, initial_value=False)

    def trigger(self, now, alert):
        self.started = now
        self.on_time, self.off_time, self.count = (
            (0.35, 0.15, 6) if alert == "URGENT" else (0.15, 0.12, 3)
        )

    def service(self, now, eyes_closed):
        if self.device is None or self.started is None:
            return
        elapsed = now - self.started
        period = self.on_time + self.off_time
        if not eyes_closed or elapsed >= self.count * period:
            self.device.off()
            self.started = None
        elif elapsed % period < self.on_time:
            self.device.value = 0.50 if self.mode == "passive" else 1
        else:
            self.device.off()

    def close(self):
        if self.device is not None:
            try:
                self.device.off()
            finally:
                self.device.close()


STATUS_TO_LED = {
    "MONITORING": "M", "EYES_CLOSED": "M", "CHECK": "M",
    "POSSIBLE_DROWSINESS": "W",
    "PROLONGED_CLOSURE": "U", "COMBINED_INDICATORS": "U",
    "TRACKING_UNAVAILABLE": "T", "STARTING": "T",
}


def led_serial_port(override):
    """Find the XIAO running xiao_status_led.ino (Seeed USB vendor 0x2886)."""
    from serial.tools.list_ports import comports

    if override:
        return override
    ports = [p for p in comports() if p.device.startswith(("/dev/ttyACM", "/dev/ttyUSB"))]
    candidates = [p for p in ports if p.vid == 0x2886 or xiao_label(f"{p.manufacturer} {p.description}")]
    if len(candidates) == 1:
        return candidates[0].device
    if candidates:
        raise RuntimeError("several XIAO boards found; pick the status light with --led-port: "
                           + ", ".join(p.device for p in candidates))
    raise RuntimeError("no XIAO found for the status light; plug it in or drop --led")


class StatusLed:
    """Optional XIAO RGB status light. Never stops detection if it fails, and
    reopens the port by itself after a USB reset."""

    def __init__(self, port, auto=True):
        self.serial = None
        self.sent = None
        self.sent_at = 0.0
        self.port = port
        self.auto = auto
        self.retry_at = 0.0
        if port is None:
            return
        self.open(port)
        print(f"Status light on {self.serial.port}.", flush=True)

    def open(self, port):
        import serial

        self.serial = serial.Serial(port, 115200, timeout=0, write_timeout=0.2)
        try:
            self.serial.dtr = True
        except Exception:
            pass
        self.sent = None

    def show(self, now, status):
        if self.port is None:
            return
        if self.serial is None:
            if now < self.retry_at:
                return
            self.retry_at = now + 2.0
            try:
                self.open(led_serial_port(None) if self.auto else self.port)
                print("Status light reconnected.", flush=True)
            except Exception:
                return
        code = STATUS_TO_LED.get(status, "T")
        if code == self.sent and now - self.sent_at < 1.0:
            return  # resend once a second as a heartbeat
        try:
            self.serial.write(code.encode("ascii") + b"\n")
            self.sent, self.sent_at = code, now
        except Exception as exc:
            print(f"Status light dropped ({exc}). Will reconnect.", flush=True)
            self.drop()
            self.retry_at = now + 2.0

    def drop(self):
        if self.serial is not None:
            try:
                self.serial.close()
            except Exception:
                pass
            self.serial = None

    def close(self, send_off=True):
        if self.serial is None:
            return
        try:
            if send_off:
                self.serial.write(b"O\n")
                self.serial.flush()
        except Exception:
            pass
        finally:
            self.drop()


def usb_audio_device():
    """Return plughw:N,0 for the single USB speaker listed by aplay -l."""
    if shutil.which("aplay") is None:
        raise RuntimeError("aplay was not found (sudo apt install alsa-utils), or use --no-audio")
    listing = subprocess.run(["aplay", "-l"], capture_output=True, text=True, check=False).stdout
    cards = sorted(set(re.findall(r"^card (\d+): .*USB Audio", listing, re.MULTILINE)))
    if len(cards) == 1:
        return f"plughw:{cards[0]},0"
    if not cards:
        raise RuntimeError("no USB speaker found in 'aplay -l'; use --audio-device plughw:N,0 or --no-audio")
    raise RuntimeError(f"several USB audio cards ({', '.join(cards)}); pick one with --audio-device plughw:N,0")


def write_beeps(path, frequency, beeps, on, off, volume):
    rate = 22050
    fade = int(0.005 * rate)
    frames = bytearray()
    for index in range(beeps):
        count = int(rate * on)
        for k in range(count):
            envelope = min(1.0, k / fade, (count - k) / fade)
            sample = volume * envelope * math.sin(2 * math.pi * frequency * k / rate)
            frames += struct.pack("<h", int(sample * 32767))
        if index < beeps - 1:
            frames += b"\x00\x00" * int(rate * off)
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes(bytes(frames))


class Speaker:
    """Alert sounds through a USB speaker with aplay. sounds/warning.wav and
    sounds/urgent.wav are made on first run; replace them with your own WAVs if you like."""

    def __init__(self, device, auto=False):
        self.device = device
        self.auto = auto
        self.process = None
        self.last_urgent = None
        if device is None:
            return
        folder = HERE / "sounds"
        folder.mkdir(exist_ok=True)
        self.sounds = {"WARNING": folder / "warning.wav", "URGENT": folder / "urgent.wav"}
        if not self.sounds["WARNING"].is_file():
            write_beeps(self.sounds["WARNING"], 880, 2, 0.15, 0.10, 0.6)
        if not self.sounds["URGENT"].is_file():
            write_beeps(self.sounds["URGENT"], 1320, 3, 0.30, 0.12, 0.8)
        print(f"Speaker: {device}.", flush=True)

    def play(self, kind):
        if self.device is None:
            return
        if self.process is not None and self.process.poll() is None:
            if kind != "URGENT":
                return
            self.process.terminate()
        if self.auto:
            try:
                self.device = usb_audio_device()  # the card number can change after a USB reset
            except RuntimeError:
                return
        self.process = subprocess.Popen(["aplay", "-q", "-D", self.device, str(self.sounds[kind])],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def trigger(self, now, alert):
        self.play(alert)
        if alert == "URGENT":
            self.last_urgent = now

    def service(self, now, eyes_closed, level):
        """Repeat the urgent sound every 3 s while the eye stays closed."""
        if self.device is None:
            return
        if level < 2:
            self.last_urgent = None
        elif eyes_closed and self.last_urgent is not None and now - self.last_urgent >= 3:
            self.play("URGENT")
            self.last_urgent = now

    def close(self):
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()


class RunLog:
    """Optional CSV of every processed frame, for testing (no images are saved)."""

    def __init__(self, path):
        self.file = None
        self.start = None
        if path is None:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        self.file = open(path, "w", newline="", encoding="utf-8")
        self.writer = csv.writer(self.file)
        self.writer.writerow(["t_s", "status", "eye", "eye_score", "pitch_deg", "imu_state", "alert"])
        print(f"Logging to {path}.", flush=True)

    def row(self, now, status, eye, score, pitch, imu_state, alert):
        if self.file is None:
            return
        if self.start is None:
            self.start = now
        self.writer.writerow([f"{now - self.start:.3f}", status, eye,
                              "" if score is None else f"{score:.0f}",
                              "" if pitch is None else f"{pitch:.2f}", imu_state, alert or ""])

    def close(self):
        if self.file is not None:
            self.file.close()
            self.file = None


def model_path(explicit):
    return explicit if explicit is not None else HERE / "models" / MODEL_NAME


def setup_pi():
    if sys.platform != "linux" or platform.machine() != "aarch64" or sys.version_info < (3, 9):
        raise RuntimeError("setup requires 64-bit Raspberry Pi OS and Python 3.9 or newer")
    environment = HERE / ".venv-wakeframe"
    python = environment / "bin" / "python"
    print(f"Setting up WakeFrame in {environment} with Python {platform.python_version()}", flush=True)
    if not python.is_file():
        venv.EnvBuilder(system_site_packages=True, with_pip=True).create(environment)
    (environment / ".gitignore").write_text("*\n", encoding="utf-8")

    numpy = "numpy>=1.26.4,<2" if sys.version_info < (3, 13) else "numpy>=2,<3"
    probe = subprocess.run([str(python), "-c", "import cv2"], check=False, capture_output=True)
    opencv = [] if probe.returncode == 0 else ["opencv-python-headless==4.11.0.86"]
    subprocess.run(
        [str(python), "-m", "pip", "--disable-pip-version-check", "install",
         "--index-url", "https://pypi.org/simple", "--timeout", "20", "--retries", "2",
         "--only-binary=opencv-python-headless,numpy",
         *opencv, numpy, "Adafruit-Blinka", "gpiod>=2.2.2,<3",
         "adafruit-circuitpython-lsm6ds", "gpiozero>=2.0.1", "pyserial>=3.5,<4"],
        check=True,
    )
    print(f"Ready. Python: {python}. Run the sensor check or eye calibration next.", flush=True)


def use_installed_environment(args):
    if args.buzzer_test:
        modules = ["gpiozero"]
    elif args.sound_test or args.led_test:
        modules = []
    else:
        modules = ["cv2", "numpy"]
        if getattr(args, "yolo", None) is not None:
            modules.append("onnxruntime")
    if not (args.buzzer_test or args.sound_test or args.led_test or args.calibrate_eye or args.no_imu):
        modules.extend(("board", "adafruit_lsm6ds") if args.imu_address is not None else ("serial",))
    if args.led and "serial" not in modules:
        modules.append("serial")
    if args.buzzer_gpio is not None and "gpiozero" not in modules:
        modules.append("gpiozero")
    missing = [module for module in modules if find_spec(module) is None]
    if not missing:
        return

    home = Path.home()
    original = home / "WakeFrame"
    configs = []
    for root in (HERE, original, home / ".venvs", home / ".virtualenvs"):
        configs.extend(root.glob("*/pyvenv.cfg"))
    configs.extend(original.glob("*/*/pyvenv.cfg"))
    configs.extend(home.glob("*wakeframe*/pyvenv.cfg"))
    probe = "from importlib.util import find_spec; import sys; sys.exit(not all(map(find_spec, sys.argv[1:])))"
    for config in dict.fromkeys(configs):
        candidate = config.parent / "bin" / "python"
        if not candidate.is_file() or candidate == Path(sys.executable):
            continue
        try:
            result = subprocess.run([str(candidate), "-c", probe, *modules], timeout=5, check=False)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0:
            print(f"Using WakeFrame Python: {candidate}", flush=True)
            os.execv(candidate, [str(candidate), "-u", str(Path(__file__).resolve()), *sys.argv[1:]])

    raise RuntimeError(
        f"Missing modules in {sys.executable}: {', '.join(missing)}. "
        "Activate the original WakeFrame virtual environment or install the dependencies into a new one."
    )


def validate_roi(values):
    try:
        x, y, width, height = map(float, values)
    except (TypeError, ValueError) as exc:
        raise ValueError("eye ROI must have four numbers") from exc
    if not (0 <= x < 1 and 0 <= y < 1 and 0.10 <= width <= 1 - x + 1e-9
            and 0.10 <= height <= 1 - y + 1e-9):
        raise ValueError("eye ROI must fit in the image, with width and height at least 0.10")
    return x, y, width, height


def options():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--setup", action="store_true", help="install the Pi dependencies")
    modes.add_argument("--calibrate-eye", action="store_true", help="learn open and closed from the mounted camera")
    modes.add_argument("--check", action="store_true", help="check the camera and IMU without enabling alerts")
    modes.add_argument("--buzzer-test", action="store_true", help="test the wired buzzer without sensors")
    modes.add_argument("--sound-test", action="store_true", help="play the warning and urgent sounds on the speaker")
    modes.add_argument("--led-test", action="store_true", help="cycle the XIAO status light through its colours")
    parser.add_argument("--camera", default=PREVIEW, help="preview URL or a direct /dev/video device")
    parser.add_argument("--model", type=Path, help="path to the calibrated single-eye model")
    parser.add_argument("--rounds", type=int, default=5,
                        help="open/closed calibration rounds, each with a slightly different gaze (default 5)")
    parser.add_argument("--yolo", type=Path,
                        help="use a pretrained YOLOv8 open/closed eye ONNX model instead of the calibrated one")
    parser.add_argument("--yolo-conf", type=float, default=0.25,
                        help="minimum YOLO detection confidence (default 0.25)")
    parser.add_argument("--yolo-pad", type=float, default=1.0,
                        help="shrink the camera picture by this factor inside a grey border (try 2-4 for a close-up camera)")
    parser.add_argument("--strict", action="store_true",
                        help="original strict eye matching (more UNKNOWN, fewer false alerts)")
    parser.add_argument("--eye-roi", nargs=4, default=DEFAULT_ROI, metavar=("X", "Y", "W", "H"),
                        help="normalized camera crop for eye calibration")
    transport = parser.add_mutually_exclusive_group()
    transport.add_argument("--imu-port", help="XIAO USB serial port (default: auto-detect)")
    transport.add_argument("--imu-address", type=lambda value: int(value, 0),
                           help="use a directly wired LSM6DS3TR-C on Pi I2C instead of USB")
    transport.add_argument("--no-imu", action="store_true", help="run eye-only, without any IMU")
    parser.add_argument("--led", action="store_true", help="drive the XIAO status light (xiao_status_led.ino)")
    parser.add_argument("--led-port", help="status light serial port (default: auto-detect the XIAO)")
    parser.add_argument("--no-audio", action="store_true", help="no speaker alerts")
    parser.add_argument("--audio-device", help="ALSA speaker, e.g. plughw:2,0 (default: auto-detect USB speaker)")
    parser.add_argument("--log", type=Path, help="write a CSV of every processed frame to this file")
    parser.add_argument("--imu-baud", type=int, default=115200, help="XIAO serial baud (default: 115200)")
    parser.add_argument("--pitch-axis", choices="xyz", default="z", help="IMU gyro axis for head pitch")
    parser.add_argument("--invert-pitch", action="store_true", help="flip pitch if a head dip reads negative")
    parser.add_argument("--buzzer-gpio", type=int, help="BCM pin for a compatible buzzer driver (default off)")
    parser.add_argument("--buzzer-mode", choices=("active", "passive"), default="active")
    parser.add_argument("--buzzer-active-low", action="store_true")
    parser.add_argument("--seconds", type=float, help="stop after this many seconds (for bench tests)")
    args = parser.parse_args()
    if (args.setup or args.check or args.calibrate_eye) and args.buzzer_gpio is not None:
        parser.error("setup, calibration, and sensor check run with the buzzer disabled")
    if args.buzzer_test and args.buzzer_gpio is None:
        parser.error("--buzzer-test requires --buzzer-gpio")
    if args.led_port or args.led_test:
        args.led = True
    if args.led and not (args.no_imu or args.imu_address is not None or args.calibrate_eye or args.led_test):
        if not (args.led_port and args.imu_port):
            parser.error("with a USB IMU too, give both --led-port and --imu-port (or use --no-imu)")
        if args.led_port == args.imu_port:
            parser.error("--led-port and --imu-port must be different boards")
    if args.sound_test and args.no_audio:
        parser.error("--sound-test needs the speaker; drop --no-audio")
    if args.buzzer_gpio is not None and not 4 <= args.buzzer_gpio <= 27:
        parser.error("use a verified free BCM GPIO from 4–27; GPIO 2/3 are reserved here for I2C")
    if args.imu_address is not None and not 0x08 <= args.imu_address <= 0x77:
        parser.error("invalid I2C address")
    if args.imu_baud <= 0:
        parser.error("--imu-baud must be positive")
    if args.seconds is not None and (not math.isfinite(args.seconds) or args.seconds <= 0):
        parser.error("--seconds must be positive")
    try:
        args.eye_roi = validate_roi(args.eye_roi)
    except ValueError as exc:
        parser.error(str(exc))
    if not 1 <= args.yolo_pad <= 8:
        parser.error("--yolo-pad must be between 1 and 8")
    if args.yolo is not None:
        if args.calibrate_eye:
            parser.error("--yolo needs no calibration; drop --calibrate-eye")
        # YOLO on the Pi CPU is slower than the camera, so allow longer frame gaps.
        global MAX_GAP
        MAX_GAP = 0.6
    if not 2 <= args.rounds <= 10:
        parser.error("--rounds must be between 2 and 10")
    if args.check and args.seconds is None:
        args.seconds = 12
    return args


def monitor(args, buzzer, speaker, led, log):
    import cv2
    import numpy as np

    if args.yolo is not None:
        path = args.yolo
        if not path.is_file():
            raise RuntimeError(f"YOLO eye model not found: {path}")
    else:
        path = model_path(args.model)
        if not args.check and not path.is_file():
            raise RuntimeError(f"Eye calibration is missing: {path}. Run Calibrate WakeFrame eye first")

    axis = "xyz".index(args.pitch_axis)
    direction = -1 if args.invert_pitch else 1
    stop = threading.Event()
    camera = SensorWorker(lambda: read_camera(args.camera, cv2, np, stop), stop, "Camera")
    imu = None if args.no_imu else SensorWorker(lambda: read_imu(stop, args, axis, direction), stop, "IMU")
    if args.check:
        eyes = None
    elif args.yolo is not None:
        eyes = YoloEyeClassifier(path, cv2, np, args.yolo_conf, args.yolo_pad)
    else:
        eyes = EyeClassifier(path, cv2, np, args.strict)
    workers = (camera,) if imu is None else (camera, imu)
    rules = AlertRules()
    started = time.monotonic()
    next_report = started
    last_frame = None
    eye_score = None
    status = "STARTING"
    camera_count = eye_count = imu_count = 0
    print(f"Camera: {args.camera}", flush=True)
    if imu is None:
        print("IMU: off (eye-only mode).", flush=True)
    if eyes is not None:
        print(f"Single-eye model: {path}", flush=True)
    try:
        for worker in workers:
            worker.thread.start()
        while args.seconds is None or time.monotonic() - started < args.seconds:
            if camera.error:
                raise RuntimeError(camera.error)
            if args.check and imu is not None and imu.error:
                raise RuntimeError(imu.error)
            # The camera can still issue eye-only alerts after an IMU error.
            frame = camera.sample
            observation = None if imu is None else imu.sample
            now = time.monotonic()
            pitch, imu_state, head_event = None, "UNKNOWN", None
            if observation is not None and now - observation[0] <= MAX_GAP:
                _, pitch, imu_state, head_event = observation
            if frame is not None and frame[0] != last_frame:
                last_frame = frame[0]
                if now - last_frame <= MAX_GAP:
                    camera_count += 1
                    imu_count += pitch is not None
                    eye_score = eyes.score(frame[1]) if eyes is not None else None
                    now = time.monotonic()
                    if now - last_frame > MAX_GAP:
                        eye_score = None
                    if eye_score is not None:
                        eye_count += 1
                    status, alert = rules.update(now, eye_score, head_event)
                    if alert:
                        print(f"ALERT {alert}: {status}", flush=True)
                        buzzer.trigger(now, alert)
                        speaker.trigger(now, alert)
                    log.row(now, status, rules.eye, eye_score, pitch, imu_state, alert)
            if last_frame is None or now - last_frame > MAX_GAP:
                eye_score = None
                status, _ = rules.update(now, None)
            buzzer.service(now, rules.eye == "CLOSED")
            speaker.service(now, rules.eye == "CLOSED", rules.level)
            camera_fresh = last_frame is not None and now - last_frame <= MAX_GAP
            if eyes is None:
                led.show(now, "CHECK" if camera_fresh else "TRACKING_UNAVAILABLE")
            else:
                led.show(now, status)
            if now >= next_report:
                score_label = rules.eye.lower() if eyes is not None else "sensor check"
                pitch_label = "--" if pitch is None else f"{pitch:+.1f} degrees"
                label = status if eyes is not None else "CHECK"
                print(f"{label} | camera frames: {camera_count} | eye: {score_label} | head: {pitch_label} ({imu_state})",
                      flush=True)
                next_report = now + 1
            stop.wait(0.01)
        if args.check and camera_count == 0:
            raise RuntimeError("the sensor check did not observe fresh camera frames")
        if args.check and imu is not None and imu_count == 0:
            raise RuntimeError("the sensor check did not observe calibrated IMU samples (use --no-imu to skip the IMU)")
    finally:
        stop.set()
        for worker in workers:
            if worker.thread.ident is not None:
                worker.thread.join(timeout=3.5)
        print(f"Processed {camera_count} camera frames, {eye_count} classified eye frames, "
              f"{imu_count} with calibrated IMU data.", flush=True)


def main():
    args = options()
    signal.signal(signal.SIGTERM, terminate)
    try:
        if args.setup:
            setup_pi()
            return 0
        use_installed_environment(args)
        if args.calibrate_eye:
            import cv2
            import numpy as np

            calibrate_eye(args, cv2, np)
            return 0
        with ExitStack() as resources:
            buzzer = Buzz(args.buzzer_gpio, args.buzzer_mode, args.buzzer_active_low)
            resources.callback(buzzer.close)
            print("Buzzer disabled." if buzzer.device is None else f"Buzzer enabled on BCM {args.buzzer_gpio}.")
            if args.buzzer_test:
                started = time.monotonic()
                buzzer.trigger(started, "WARNING")
                while buzzer.started is not None:
                    buzzer.service(time.monotonic(), True)
                    time.sleep(0.02)
            elif args.sound_test:
                speaker = Speaker(args.audio_device or usb_audio_device(), args.audio_device is None)
                resources.callback(speaker.close)
                for kind in ("WARNING", "URGENT"):
                    print(f"Playing {kind.lower()} sound.", flush=True)
                    speaker.play(kind)
                    speaker.process.wait(timeout=5)
                    time.sleep(0.6)
            elif args.led_test:
                led = StatusLed(led_serial_port(args.led_port), args.led_port is None)
                resources.callback(led.close)
                for status, name in (("MONITORING", "green"), ("POSSIBLE_DROWSINESS", "yellow"),
                                     ("PROLONGED_CLOSURE", "flashing red"), ("TRACKING_UNAVAILABLE", "blue")):
                    print(f"Light: {name}", flush=True)
                    led.sent = None
                    end = time.monotonic() + 3
                    while time.monotonic() < end:
                        led.show(time.monotonic(), status)
                        time.sleep(0.1)
            else:
                use_audio = not (args.no_audio or args.check)
                speaker = Speaker((args.audio_device or usb_audio_device()) if use_audio else None,
                                  args.audio_device is None)
                resources.callback(speaker.close)
                if speaker.device is None:
                    print("Speaker off.", flush=True)
                led = StatusLed(led_serial_port(args.led_port) if args.led else None, args.led_port is None)
                resources.callback(led.close)
                log = RunLog(args.log)
                resources.callback(log.close)
                monitor(args, buzzer, speaker, led, log)
    except KeyboardInterrupt:
        return 0
    except (ImportError, OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"WakeFrame error: {exc}", flush=True)
        return 1
    return 0


def terminate(_signum, _frame):
    raise KeyboardInterrupt


if __name__ == "__main__":
    raise SystemExit(main())
