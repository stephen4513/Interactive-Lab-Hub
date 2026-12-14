#!/usr/bin/env python3
"""Local UVC preview, calibrated near-eye demo, and MediaPipe Face Landmarker video."""
import argparse
from collections import deque
from pathlib import Path
import sys
from time import monotonic

import numpy as np


SIDE = 24
WINDOW = 'Pi eye camera'
LABELS = ('OPEN', 'CLOSED')


def normalize(gray):
    gray = np.asarray(gray, dtype=np.float32)
    contrast = float(gray.std())
    if contrast < 7:
        return None
    return (gray - gray.mean()) / contrast


class EyeTemplates:
    def __init__(self, path):
        self.path = path
        self.samples = {label: deque(maxlen=60) for label in LABELS}
        if self.path.is_file():
            with np.load(self.path, allow_pickle=False) as saved:
                for label in LABELS:
                    data = saved[label]
                    if data.ndim != 3 or data.shape[1:] != (SIDE, SIDE) or not np.isfinite(data).all():
                        raise ValueError(f'Invalid {label} samples in {self.path}')
                    self.samples[label].extend(data[-60:])

    @property
    def ready(self):
        return all(len(samples) >= 3 for samples in self.samples.values())

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix('.tmp')
        with temp.open('wb') as file:
            np.savez_compressed(file, **{label: np.asarray(samples, dtype=np.float32).reshape(-1, SIDE, SIDE)
                                          for label, samples in self.samples.items()})
        temp.replace(self.path)

    def classify(self, image):
        if image is None or not self.ready:
            return 'UNKNOWN'
        distances = []
        for label, samples in self.samples.items():
            errors = np.mean((np.asarray(samples) - image) ** 2, axis=(1, 2))
            nearest = np.partition(errors, 2)[:3].mean()
            distances.append((float(nearest), label))
        (best, label), (runner_up, _) = sorted(distances)
        if best > 1.35 or runner_up - best < .16:
            return 'UNKNOWN'
        return label


class ClosureTimer:
    def __init__(self, minimum):
        self.minimum = minimum
        self.start = None
        self.previous = None

    def update(self, state, timestamp):
        if self.previous is not None and timestamp - self.previous > .75:
            self.start = None
        self.previous = timestamp
        if state != 'CLOSED':
            self.start = None
            return state
        if self.start is None:
            self.start = timestamp
        return 'HELD CLOSED' if timestamp - self.start >= self.minimum else state


def make_landmarker(path):
    if not path.is_file():
        raise ValueError(f'Model missing at {path}. See START-HERE.md for the official model download.')
    import mediapipe as mp
    from mediapipe.tasks import python
    from mediapipe.tasks.python import vision

    options = vision.FaceLandmarkerOptions(
        base_options=python.BaseOptions(model_asset_path=str(path)),
        running_mode=vision.RunningMode.VIDEO,
        num_faces=1,
        output_face_blendshapes=True,
    )
    return mp, vision.FaceLandmarker.create_from_options(options)


def run(args):
    import cv2

    source = int(args.source) if args.source.isdecimal() else args.source
    is_camera = isinstance(source, int) or str(source).startswith('/dev/video')
    templates = EyeTemplates(args.calibration) if args.mode == 'eye' else None
    if args.headless and templates is not None and not templates.ready:
        raise ValueError('Run eye mode with a preview to collect open and closed samples first.')
    model = make_landmarker(args.model) if args.mode == 'face' else None
    cap = cv2.VideoCapture(source)
    motion = None
    try:
        if not cap.isOpened():
            raise ValueError(f'Cannot open {source!r}. On Pi OS, check devices with v4l2-ctl --list-devices.')
        if is_camera:
            if args.fourcc != 'auto':
                cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*args.fourcc))
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)
            cap.set(cv2.CAP_PROP_FPS, 30)
        if args.imu:
            from motion_alarm import MotionAlarm
            motion = MotionAlarm(args.imu, args.tilt_calibration, args.buzzer)

        timer = ClosureTimer(args.closure_seconds)
        calibration = None
        last_report = None
        last_model_ms = -1
        timings = deque(maxlen=30)
        origin = monotonic()
        failures = 0

        while True:
            ok, frame = cap.read()
            now = monotonic()
            if not ok:
                if not is_camera:
                    break
                if failures == 0:
                    print('UNKNOWN (camera frame unavailable)', flush=True)
                    last_report = 'UNKNOWN'
                timer.update('UNKNOWN', now)
                if motion is not None:
                    motion.tick('UNKNOWN', now)
                failures += 1
                if failures >= 6:
                    raise ValueError('Camera stopped sending frames. Check the USB connection.')
                continue

            failures = 0
            timings.append(now)
            rate = (len(timings) - 1) / max(timings[-1] - timings[0], .001)
            if args.rotate:
                frame = cv2.rotate(frame, cv2.ROTATE_180)
            state = 'Preview'
            prompt = 'Q to quit'
            if templates is not None:
                height, width = frame.shape[:2]
                x, y = round(width*.12), round(height*.14)
                roi = frame[y:height-y, x:width-x]
                gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
                feature = normalize(cv2.resize(gray, (SIDE, SIDE), interpolation=cv2.INTER_AREA))
                state = templates.classify(feature)
                prompt = f"O open ({len(templates.samples['OPEN'])})   C closed ({len(templates.samples['CLOSED'])})   Q quit"
                if calibration is not None:
                    label, start, end = calibration
                    prompt = f'Hold eye {label.lower()} while sampling'
                    if start <= now <= end and feature is not None:
                        templates.samples[label].append(feature)
                    if now > end:
                        templates.save()
                        calibration = None
                cv2.rectangle(frame, (x, y), (width-x, height-y), (117, 205, 68), 1)
            elif model is not None:
                mp, landmarker = model
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                timestamp = max(last_model_ms + 1, int((now-origin)*1000))
                last_model_ms = timestamp
                result = landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), timestamp)
                scores = {it.category_name: it.score for it in result.face_blendshapes[0]} if result.face_blendshapes else {}
                blink = scores.get('eyeBlinkRight')
                state = 'UNKNOWN' if blink is None else 'CLOSED' if blink >= args.blink_score else 'OPEN'
                if result.face_landmarks:
                    height, width = frame.shape[:2]
                    for point in result.face_landmarks[0]:
                        cv2.circle(frame, (int(point.x*width), int(point.y*height)), 1, (114, 211, 68), -1)
            if args.mode != 'preview':
                state = timer.update(state, now)
                if state != last_report:
                    print(f'{now-origin:7.2f} s  {state}', flush=True)
                    last_report = state
            motion_text = motion.tick('UNKNOWN' if calibration is not None else state, now) if motion else ''

            if not args.headless:
                for index, line in enumerate((f'{state}    {rate:.1f} FPS    {motion_text}', prompt)):
                    pos = (12, 28+24*index)
                    for color, stroke in [((15, 15, 15), 4), ((245, 249, 241), 1)]:
                        cv2.putText(frame, line, pos, cv2.FONT_HERSHEY_SIMPLEX, .53, color, stroke, cv2.LINE_AA)
                cv2.imshow(WINDOW, frame)
                key = cv2.waitKey(1) & 0xff
                if key in (ord('q'), 27):
                    break
                if templates is not None and calibration is None and key in (ord('o'), ord('c')):
                    label = 'OPEN' if key == ord('o') else 'CLOSED'
                    calibration = (label, now+.7, now+1.85)
    finally:
        cap.release()
        if motion is not None:
            motion.close()
        if model is not None:
            model[1].close()
        if not args.headless:
            cv2.destroyAllWindows()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('preview', 'eye', 'face'), default='preview')
    parser.add_argument('--source', default='0', help='Camera number, /dev/video device or video file')
    parser.add_argument('--width', type=int, default=640)
    parser.add_argument('--height', type=int, default=480)
    parser.add_argument('--fourcc', choices=('auto', 'MJPG', 'YUYV'), default='MJPG',
                        help='USB capture format. Use YUYV for the IADIY macro probe.')
    parser.add_argument('--rotate', action='store_true', help='Rotate the frame by 180 degrees')
    parser.add_argument('--headless', action='store_true', help='Print state changes without a preview')
    parser.add_argument('--closure-seconds', type=float, default=.55)
    parser.add_argument('--blink-score', type=float, default=.55)
    parser.add_argument('--calibration', type=Path, default=Path('eye-calibration.npz'))
    parser.add_argument('--model', type=Path, default=Path('face_landmarker.task'))
    parser.add_argument('--imu', help='Optional XIAO USB serial device for eye mode')
    parser.add_argument('--tilt-calibration', type=Path, default=Path('head-tilt.json'))
    parser.add_argument('--buzzer', action='store_true', help='Enable the GPIO tone for simultaneous eye closure and nod')
    args = parser.parse_args()
    if min(args.width, args.height) < 96 or args.closure_seconds <= 0 or not 0 <= args.blink_score <= 1:
        parser.error('Use dimensions of at least 96 px, a positive closure duration and a blink score from 0 to 1.')
    if (args.imu and args.mode != 'eye') or (args.buzzer and not args.imu):
        parser.error('Use --imu in eye mode and supply it when enabling --buzzer.')
    try:
        run(args)
    except (ValueError, OSError, ImportError) as error:
        print(f'Camera demo: {error}', file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
