#!/usr/bin/env python3
"""Continuous MaixVision preview for the V1.1 carrier's FPC2 camera."""
from contextlib import ExitStack
import fcntl
import json
import os
from pathlib import Path
import signal
import sys
import time

WIDTH, HEIGHT, FPS = 640, 480, 30
PREVIEW_WIDTH = int(os.environ.get('MAIXCAM2_PREVIEW_WIDTH', '320'))
PREVIEW_HEIGHT = int(os.environ.get('MAIXCAM2_PREVIEW_HEIGHT', '240'))
PREVIEW_FPS = float(os.environ.get('MAIXCAM2_PREVIEW_FPS', '5'))
JPEG_QUALITY = int(os.environ.get('MAIXCAM2_PREVIEW_JPEG_QUALITY', '60'))
HERE = Path(__file__).resolve().parent
BASE = HERE if (HERE / 'camera_v11_i2c.so').is_file() else Path('/root/camera-v11-20261120')


def main():
    if not (0 < PREVIEW_WIDTH <= WIDTH and 0 < PREVIEW_HEIGHT <= HEIGHT
            and 0 < PREVIEW_FPS <= FPS and 51 <= JPEG_QUALITY <= 100):
        raise ValueError('Invalid preview dimensions, frame rate, or JPEG quality')
    library = BASE / 'camera_v11_i2c.so'
    if not library.is_file() or not (BASE / 'run_camera_v11.py').is_file():
        raise RuntimeError('Install the V1.1 camera package first: tools/build_camera_v11.sh')
    # LD_PRELOAD must be active before loading MaixPy. exec keeps the PID,
    # standard streams, and MaixVision environment of the IDE-launched process.
    if os.environ.get('MAIXCAM2_PREVIEW_ADAPTER') != str(library):
        env = os.environ.copy()
        env['LD_PRELOAD'] = str(library) + (' ' + env['LD_PRELOAD'] if env.get('LD_PRELOAD') else '')
        env['MAIXCAM2_PREVIEW_ADAPTER'] = str(library)
        env['MAIXVISION_IMG_FMT'] = '1'  # JPEG transport.
        env['MAIXVISION_IMG_QUALITY'] = str(JPEG_QUALITY)
        os.execve(sys.executable, [sys.executable, '-u', str(Path(__file__).resolve())], env)

    sys.path.insert(0, str(BASE))
    from run_camera_v11 import CameraPads, LOCKS, check_board
    count = 0
    preview_calls = 0
    # Optional bounded board check; normal IDE operation has no frame limit.
    limit = int(os.environ.get('MAIXCAM2_PREVIEW_TEST_FRAMES', '0'))
    pads = None
    with ExitStack() as stack:
        for name in LOCKS:
            handle = stack.enter_context(open(name, 'a+'))
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check_board()
        pads = CameraPads()
        with pads:
            from maix import app, camera, display, image
            from camera_v11_manual import configure_manual, read_manual

            def stop(signum, frame):
                app.set_exit_flag(True)

            for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                signal.signal(sig, stop)
            cam = None
            frame = None
            preview = None
            try:
                cam = camera.Camera(WIDTH, HEIGHT, image.Format.FMT_RGB888, fps=FPS)
                sensor_timing, manual_state = configure_manual(cam, BASE)
                print('CAMERA_MANUAL ' + json.dumps(manual_state), flush=True)
                print('PREVIEW_BEGIN: camera %dx%d@%d; preview %dx%d max %.1f fps, JPEG %d' %
                      (WIDTH, HEIGHT, FPS, PREVIEW_WIDTH, PREVIEW_HEIGHT, PREVIEW_FPS, JPEG_QUALITY), flush=True)
                started = time.monotonic()
                next_preview = started
                while not app.need_exit():
                    frame = cam.read(block_ms=2000)
                    if frame is None:
                        raise RuntimeError('Camera returned an empty frame')
                    if (frame.width(), frame.height(), frame.format()) != (WIDTH, HEIGHT, image.Format.FMT_RGB888):
                        raise RuntimeError('Unexpected camera image format')
                    # Keep draining the camera at its capture rate. Only submit
                    # a recent frame on each preview deadline, with no catch-up
                    # burst after a slow encode/send call.
                    if time.monotonic() >= next_preview:
                        preview = frame if (PREVIEW_WIDTH, PREVIEW_HEIGHT) == (WIDTH, HEIGHT) else frame.resize(PREVIEW_WIDTH, PREVIEW_HEIGHT)
                        display.set_trans_image_quality(JPEG_QUALITY)
                        display.send_to_maixvision(preview)
                        preview = None
                        preview_calls += 1
                        next_preview = time.monotonic() + 1.0 / PREVIEW_FPS
                    frame = None
                    count += 1
                    if limit > 0 and count >= limit:
                        break
                manual_state = read_manual(cam, BASE, sensor_timing)
                if not manual_state['verified']:
                    raise RuntimeError('Manual camera profile changed while previewing')
            finally:
                preview = None
                frame = None
                if cam is not None:
                    cam.close()
    print('PREVIEW_END ' + json.dumps({'frames': count, 'preview_calls': preview_calls,
                                       'preview_width': PREVIEW_WIDTH, 'preview_height': PREVIEW_HEIGHT,
                                       'preview_max_fps': PREVIEW_FPS, 'jpeg_quality': JPEG_QUALITY,
                                       'elapsed_seconds': time.monotonic()-started,
                                       'manual_camera': manual_state,
                                       'pins_restored': pads.restored,
                                       'maixvision_mode': os.environ.get('MAIXVISION') == '1'}), flush=True)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
