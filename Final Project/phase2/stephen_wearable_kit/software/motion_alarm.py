"""Calibrate forward head tilt and combine a sustained nod with eye closure."""
import argparse
import json
import math
import os
from pathlib import Path
from threading import Lock, Timer
from time import monotonic, sleep

import numpy as np


TILT_FILE = Path('head-tilt.json')
BUZZER_PIN = 13  # BCM numbering: physical header pin 33


def unit(vector):
    length = np.linalg.norm(vector)
    if not .83 <= length <= 1.17:
        return None
    return vector / length


class ImuStream:
    def __init__(self, name):
        import serial
        self.port = serial.Serial(name, 115200, timeout=0)
        self.pending = b''

    def read(self):
        data = self.port.read(min(self.port.in_waiting, 4096))
        if not data:
            return None
        *rows, self.pending = (self.pending + data).split(b'\n')
        if len(self.pending) > 160:
            self.pending = b''
        for raw in reversed(rows):
            fields = raw.strip().split(b',')
            if len(fields) == 4 and fields[0] == b'IMU':
                try:
                    vector = np.array([float(value) for value in fields[1:]])
                except ValueError:
                    continue
                return unit(vector)
        return None

    def close(self):
        self.port.close()


def capture_pose(stream):
    stream.port.reset_input_buffer()
    stream.pending = b''
    deadline = monotonic() + 1.5
    samples = []
    while monotonic() < deadline:
        reading = stream.read()
        if reading is not None:
            samples.append(reading)
        sleep(.02)
    if len(samples) < 15:
        raise ValueError('Too few IMU samples. Check the selected USB port and hold the glasses still.')
    vector = unit(np.mean(samples, axis=0))
    if vector is None:
        raise ValueError('The pose was unstable. Hold the position still during sampling.')
    return vector


def calibration_axes(upright, lowered):
    projection = float(np.dot(upright, lowered))
    angle = math.degrees(math.acos(np.clip(projection, -1, 1)))
    if not 12 <= angle <= 60:
        raise ValueError('Repeat calibration with a deliberate forward nod of around 25 degrees.')
    forward = lowered - projection * upright
    return upright, forward / np.linalg.norm(forward)


class NodDetector:
    def __init__(self, upright, forward):
        self.upright = upright
        self.forward = forward
        self.latest = None
        self.filtered = None
        self.since = None
        self.pitch = None

    def sample(self, reading, now):
        if reading is not None:
            if self.latest is None or now - self.latest > .35:
                self.filtered = reading
                self.since = None
            else:
                weight = 1 - math.exp(-(now - self.latest) / .12)
                self.filtered = (1-weight)*self.filtered + weight*reading
            self.latest = now
            self.pitch = math.degrees(math.atan2(self.filtered @ self.forward, self.filtered @ self.upright))
            if self.pitch >= 18:
                if self.since is None:
                    self.since = now
            elif self.pitch < 16:
                self.since = None
        if self.latest is None or now - self.latest > .35:
            self.since = None
            self.pitch = None
            return False
        return self.since is not None and self.latest - self.since >= .30


class Piezo:
    def __init__(self):
        from gpiozero import DigitalOutputDevice
        active_low = os.environ.get("PI5_BUZZER_ACTIVE_LOW", "1") == "1"
        self.output = DigitalOutputDevice(BUZZER_PIN, active_high=not active_low, initial_value=False)
        self.timer = None
        self.lock = Lock()

    def pulse(self):
        with self.lock:
            if self.timer is not None:
                return
            self.output.on()
            self.timer = Timer(.23, self.stop)
            self.timer.daemon = True
            self.timer.start()

    def stop(self):
        with self.lock:
            if self.timer is not None:
                self.timer.cancel()
                self.timer = None
                self.output.off()

    def close(self):
        self.stop()
        self.output.close()


class MotionAlarm:
    def __init__(self, device, calibration, enable_buzzer=False):
        try:
            axes = np.array(json.loads(calibration.read_text()), dtype=float)
        except (OSError, ValueError) as error:
            raise ValueError('Run the IMU calibration first with motion_alarm.py --calibrate.') from error
        if axes.shape != (2, 3) or not np.isfinite(axes).all() or not np.allclose(axes @ axes.T, np.eye(2), atol=.015):
            raise ValueError('Head calibration is invalid. Run the IMU calibration again.')
        self.detector = NodDetector(*axes)
        self.stream = ImuStream(device)
        try:
            self.buzzer = Piezo() if enable_buzzer else None
        except Exception:
            self.stream.close()
            raise
        self.latched = False

    def tick(self, eye_state, now):
        nod = self.detector.sample(self.stream.read(), now)
        alert = nod and eye_state == 'HELD CLOSED'
        if alert and not self.latched:
            print('ALERT: held eye closure and forward head tilt', flush=True)
            if self.buzzer:
                self.buzzer.pulse()
        self.latched = alert
        angle = self.detector.pitch
        return 'IMU waiting' if angle is None else f'Pitch {angle:+.0f} deg' + ('  NOD' if nod else '')

    def close(self):
        try:
            if self.buzzer:
                self.buzzer.close()
        finally:
            self.stream.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--calibrate', action='store_true')
    mode.add_argument('--test-buzzer', action='store_true')
    parser.add_argument('--imu', default='/dev/ttyACM0')
    parser.add_argument('--output', type=Path, default=TILT_FILE)
    args = parser.parse_args()
    try:
        if args.test_buzzer:
            buzzer = Piezo()
            try:
                buzzer.pulse()
                sleep(.3)
            finally:
                buzzer.close()
            return
        stream = ImuStream(args.imu)
        try:
            input('Keep your head upright and still, then press Enter. ')
            upright = capture_pose(stream)
            input('Tilt your head about 25 degrees forward, hold it still, then press Enter. ')
            lowered = capture_pose(stream)
        finally:
            stream.close()
        axes = calibration_axes(upright, lowered)
        args.output.write_text(json.dumps([axis.tolist() for axis in axes]) + '\n', encoding='utf-8')
        print(f'Saved {args.output}')
    except (OSError, ValueError, ImportError) as error:
        parser.exit(1, f'Motion setup: {error}\n')


if __name__ == '__main__':
    main()
