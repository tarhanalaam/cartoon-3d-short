"""Shared helpers for the study tools: decode a video or its audio with ffmpeg into numpy arrays.

Every tool in this folder imports from here, so the ffmpeg calls live in one place.
Python puts the running script's folder on sys.path, so `from video_io import ...` works
when a tool is run as `python tools/<tool>.py ...` from anywhere.
"""
import subprocess

import numpy as np

FPS = 30  # the study videos are 30 fps shorts; frame numbers are converted to seconds with this


def read_frames(src, width, height, fps=None, start=None, count=None):
    """Decode a video into an array of RGB frames, shape (n, height, width, 3), dtype uint8.

    width, height: every frame is scaled to this size (small sizes make whole-video statistics fast).
    fps:   resample to this frame rate first (e.g. 2 for contact sheets); None keeps every frame.
    start: seek to this time in seconds before decoding; None starts at the beginning.
    count: stop after this many frames; None decodes to the end.
    """
    cmd = ["ffmpeg", "-loglevel", "error"]
    if start is not None:
        cmd += ["-ss", str(start)]  # before -i: fast seek
    cmd += ["-i", src]
    if count is not None:
        cmd += ["-frames:v", str(count)]
    filters = ([f"fps={fps}"] if fps else []) + [f"scale={width}:{height}"]
    cmd += ["-vf", ",".join(filters), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, height, width, 3)


def read_audio(src, rate=16000):
    """Decode the audio track to mono float32 samples in -1..1 at `rate` Hz (16 kHz is what Whisper expects)."""
    cmd = ["ffmpeg", "-loglevel", "error", "-i", src, "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"]
    pcm = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(pcm, np.int16).astype(np.float32) / 32768


def luma(frames):
    """Brightness of each pixel (Rec.601 weights), 0..255 as float32: shape (n, height, width)."""
    return frames.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
