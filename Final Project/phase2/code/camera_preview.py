#!/usr/bin/env python3
"""Serve a USB camera preview on the Raspberry Pi's loopback interface."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import signal
import subprocess
import threading


PORT = 8765
BOUNDARY = "camera-frame"
FRAME_BOUNDARY = b"--" + BOUNDARY.encode("ascii")
PAGE = b"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Endoscope live preview</title>
<style>
  body { margin: 0; background: #131619; color: #eee; font: 16px system-ui; }
  main { padding: 20px; display: grid; justify-items: center; gap: 16px; }
  h1 { font-size: 20px; margin: 0; }
  img { display: block; width: min(100%, 960px); max-height: 85vh; object-fit: contain; }
</style>
</head>
<body><main>
<h1>Endoscope live preview</h1>
<img src="/stream" alt="Live endoscope camera"
     onerror="this.replaceWith(document.createTextNode('Camera stream unavailable. Check the preview console, then refresh.'))">
</main></body>
</html>
"""


def usb_camera():
    # Raspberry Pi's onboard video codecs also appear under /dev/video*.
    # USB device links identify the camera's capture node instead.
    paths = list(Path("/dev/v4l/by-id").glob("usb-*-video-index0"))
    paths += list(Path("/dev/v4l/by-path").glob("*usb*-video-index0"))
    devices = sorted({str(path.resolve()) for path in paths if path.exists()})
    if len(devices) == 1:
        return devices[0]
    if devices:
        raise ValueError(f"Multiple USB cameras found: {', '.join(devices)}. Select one with --device.")
    raise ValueError("No USB video capture device found. Check the USB connection or pass --device /dev/videoN.")


class CameraFrames:
    """Keep the most recent frame so every viewer can share one capture."""

    def __init__(self):
        self.changed = threading.Condition()
        self.sequence = 0
        self.frame = None
        self.finished = False

    def read_capture(self, pipe):
        try:
            for line in iter(pipe.readline, b""):
                if line.rstrip(b"\r\n") != FRAME_BOUNDARY:
                    continue

                headers = {}
                for line in iter(pipe.readline, b""):
                    if not line.strip():
                        break
                    name, _, value = line.partition(b":")
                    headers[name.lower()] = value.strip()
                length = int(headers.get(b"content-length", 0))
                frame = pipe.read(length)
                if not frame or len(frame) != length:
                    break

                with self.changed:
                    self.frame = frame
                    self.sequence += 1
                    self.changed.notify_all()
        finally:
            with self.changed:
                self.finished = True
                self.changed.notify_all()

    def after(self, sequence):
        with self.changed:
            self.changed.wait_for(lambda: self.sequence != sequence or self.finished, timeout=10)
            if self.sequence == sequence or self.finished:
                return sequence, None
            return self.sequence, self.frame


class PreviewHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(PAGE)))
            self.end_headers()
            self.wfile.write(PAGE)
        elif self.path == "/stream":
            self.stream_camera()
        elif self.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
        else:
            self.send_error(404)

    def stream_camera(self):
        try:
            self.connection.settimeout(5)
            sequence, frame = self.server.frames.after(0)
            if frame is None:
                self.send_error(502, "Camera capture failed. See the preview task output.")
                return

            self.send_response(200)
            self.send_header("Content-Type", f"multipart/x-mixed-replace; boundary={BOUNDARY}")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

            while frame is not None:
                headers = f"\r\nContent-Type: image/jpeg\r\nContent-Length: {len(frame)}\r\n\r\n"
                self.wfile.write(FRAME_BOUNDARY + headers.encode("ascii") + frame + b"\r\n")
                sequence, frame = self.server.frames.after(sequence)
        except (ConnectionError, TimeoutError):
            pass


def terminate_preview(_signal, _frame):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", help="camera capture device, such as /dev/video0")
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args()

    try:
        device = args.device or usb_camera()
    except ValueError as error:
        parser.error(str(error))
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        parser.error("FFmpeg is required on the Raspberry Pi. The ffmpeg executable was not found.")

    capture_command = [
        ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error",
        "-f", "v4l2", "-i", device, "-an",
        "-vf", "scale=w='min(640,iw)':h=-2,fps=15",
        "-c:v", "mjpeg", "-q:v", "5", "-threads", "1",
        "-f", "mpjpeg", "-boundary_tag", BOUNDARY, "-flush_packets", "1", "pipe:1",
    ]
    signal.signal(signal.SIGTERM, terminate_preview)

    with ThreadingHTTPServer(("127.0.0.1", args.port), PreviewHandler) as server:
        server.frames = CameraFrames()
        with subprocess.Popen(capture_command, stdout=subprocess.PIPE) as capture:
            reader = threading.Thread(target=server.frames.read_capture, args=(capture.stdout,), daemon=True)
            reader.start()
            try:
                print(f"Camera: {device}. Forward port {server.server_port} to open the preview.", flush=True)
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                if capture.poll() is None:
                    capture.terminate()
                    try:
                        capture.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        capture.kill()
                        capture.wait()
                reader.join()


if __name__ == "__main__":
    main()
