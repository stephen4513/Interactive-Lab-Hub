#!/usr/bin/env python3
"""WakeFrame: stationary bench prototype for a Pi 5, camera and USB XIAO IMU."""

import argparse
from contextlib import ExitStack
from importlib.util import find_spec
import json
import math
import os
from pathlib import Path
import platform
import signal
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


def read_camera(source, cv2, np, stop):
    if source.startswith(("http://", "https://")):
        yield from preview_frames(source, cv2, np, stop)
    else:
        device = int(source) if source.isdecimal() else source
        cap = cv2.VideoCapture(device, cv2.CAP_V4L2)
        try:
            if not cap.isOpened():
                raise RuntimeError(f"could not open {source}. Use the preview URL if the preview is running")
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            while not stop.is_set():
                ok, frame = cap.read()
                if not ok:
                    break
                yield time.monotonic(), frame
        finally:
            cap.release()
    if not stop.is_set():
        raise RuntimeError("camera stopped delivering frames")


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
    if min(coverage) < 0.80:
        raise RuntimeError(
            f"open/closed calibration did not separate reliably ({coverage[0]:.0%} open, "
            f"{coverage[1]:.0%} closed). Center and focus the eye, then repeat calibration"
        )
    limits = np.array([max(0.04, np.percentile(values, 95) * 1.8) for values in accepted])
    return centers, limits, coverage


class EyeClassifier:
    def __init__(self, path, cv2, np):
        self.cv2, self.np = cv2, np
        with np.load(path, allow_pickle=False) as model:
            self.centers = model["centers"]
            self.limits = model["limits"]
            self.roi = validate_roi(model["roi"])
        if self.centers.shape != (2, 3, FEATURE_COUNT) or self.limits.shape != (2,):
            raise ValueError("unrecognized eye model; run eye calibration again")
        if not np.isfinite(self.centers).all() or not np.isfinite(self.limits).all() or (self.limits <= 0).any():
            raise ValueError("invalid eye model; run eye calibration again")

    def score(self, frame):
        features = eye_features(self.cv2, self.np, frame, self.roi)
        if features is None:
            return None
        distances = class_distances(self.np, features, self.centers)
        label = int(distances.argmin())
        if distances[label] > self.limits[label] or distances[label] >= 0.82 * distances[1 - label]:
            return None
        return float(label)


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
    print("Keep the camera still. Use your other eye to read the next three prompts.", flush=True)
    camera.thread.start()
    try:
        print("Calibration begins in 6 seconds. Look straight ahead.", flush=True)
        time.sleep(6)
        for index in range(1, 4):
            print(f"Round {index}/3: look straight ahead with your eye open. Sampling in 4 seconds.", flush=True)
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
    modules = ["gpiozero"] if args.buzzer_test else ["cv2", "numpy"]
    if not args.buzzer_test and not args.calibrate_eye:
        modules.extend(("board", "adafruit_lsm6ds") if args.imu_address is not None else ("serial",))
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
    parser.add_argument("--camera", default=PREVIEW, help="preview URL or a direct /dev/video device")
    parser.add_argument("--model", type=Path, help="path to the calibrated single-eye model")
    parser.add_argument("--eye-roi", nargs=4, default=DEFAULT_ROI, metavar=("X", "Y", "W", "H"),
                        help="normalized camera crop for eye calibration")
    transport = parser.add_mutually_exclusive_group()
    transport.add_argument("--imu-port", help="XIAO USB serial port (default: auto-detect)")
    transport.add_argument("--imu-address", type=lambda value: int(value, 0),
                           help="use a directly wired LSM6DS3TR-C on Pi I2C instead of USB")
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
    if args.check and args.seconds is None:
        args.seconds = 12
    return args


def monitor(args, buzzer):
    import cv2
    import numpy as np

    path = model_path(args.model)
    if not args.check and not path.is_file():
        raise RuntimeError(f"Eye calibration is missing: {path}. Run Calibrate WakeFrame eye first")

    axis = "xyz".index(args.pitch_axis)
    direction = -1 if args.invert_pitch else 1
    stop = threading.Event()
    camera = SensorWorker(lambda: read_camera(args.camera, cv2, np, stop), stop, "Camera")
    imu = SensorWorker(lambda: read_imu(stop, args, axis, direction), stop, "IMU")
    eyes = None if args.check else EyeClassifier(path, cv2, np)
    workers = (camera, imu)
    rules = AlertRules()
    started = time.monotonic()
    next_report = started
    last_frame = None
    eye_score = None
    status = "STARTING"
    camera_count = eye_count = imu_count = 0
    print(f"Camera: {args.camera}", flush=True)
    if eyes is not None:
        print(f"Single-eye model: {path}", flush=True)
    try:
        for worker in workers:
            worker.thread.start()
        while args.seconds is None or time.monotonic() - started < args.seconds:
            if camera.error:
                raise RuntimeError(camera.error)
            if args.check and imu.error:
                raise RuntimeError(imu.error)
            # The camera can still issue eye-only alerts after an IMU error.
            frame = camera.sample
            observation = imu.sample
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
            if last_frame is None or now - last_frame > MAX_GAP:
                eye_score = None
                status, _ = rules.update(now, None)
            buzzer.service(now, rules.eye == "CLOSED")
            if now >= next_report:
                score_label = rules.eye.lower() if eyes is not None else "sensor check"
                pitch_label = "--" if pitch is None else f"{pitch:+.1f} degrees"
                label = status if eyes is not None else "CHECK"
                print(f"{label} | camera frames: {camera_count} | eye: {score_label} | head: {pitch_label} ({imu_state})",
                      flush=True)
                next_report = now + 1
            stop.wait(0.01)
        if args.check and (camera_count == 0 or imu_count == 0):
            raise RuntimeError("the sensor check did not observe both fresh camera and calibrated IMU samples")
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
            else:
                monitor(args, buzzer)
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
