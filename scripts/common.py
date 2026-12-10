"""Shared helpers for the scripts in this folder: project paths, ffmpeg decoding, quiet-frame detection, Whisper.

Python puts the running script's folder on sys.path, so `from common import ...` works when a script is run
as `py scripts/<script>.py ...` from anywhere.
"""
import os
import subprocess
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent  # the project root (scripts/ lives directly under it)
# default install folders on Windows; the env vars BLENDER and NODE_DIR override them
BLENDER = os.environ.get("BLENDER", r"C:/Program Files/Blender Foundation/Blender 5.3/blender.exe")
NODE_DIR = os.environ.get("NODE_DIR", r"C:/Program Files/nodejs")
FPS = 30  # every short is 30 fps
SR = 16000  # Whisper's sample rate


# ---------------------------------------------------------------- decoding

def read_frames(src, width, height, pix_fmt="rgb24", scale_flags=None):
    """Decode every frame of a video, scaled to width x height.

    Returns uint8 frames of shape (n, h, w, 3) for rgb24, or (n, h, w) for gray.
    scale_flags: an ffmpeg scaler such as "area" (None = ffmpeg's default, bicubic).
    """
    scale = f"scale={width}:{height}" + (f":flags={scale_flags}" if scale_flags else "")
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-an", "-vf", scale, "-pix_fmt", pix_fmt,
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    shape = (-1, height, width, 3) if pix_fmt == "rgb24" else (-1, height, width)
    return np.frombuffer(raw, np.uint8).reshape(shape)


def read_audio(src, rate=SR):
    """Decode the audio of a file to mono float32 at `rate` Hz.

    ffmpeg decodes it, because the installed PyAV rejects faster-whisper's own decode_audio arguments.
    """
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(pcm, np.float32).copy()


def frame_rms(audio, win):
    """RMS level of each `win`-sample window (the tail that does not fill a window is dropped)."""
    n = len(audio) // win
    return np.sqrt((audio[: n * win].reshape(n, win) ** 2).mean(1) + 1e-12)


# ---------------------------------------------------------------- Whisper

def transcribe_pieces(audio, cuts, model_name="medium.en", vad_filter=None):
    """Transcribe audio piece by piece (cuts = sample positions, first 0, last len(audio)).

    Short pieces keep faster-whisper honest: a whole-file pass can skip long stretches of speech and
    hallucinate lines, and its VAD can skip the opening instead. Returns
    [{"word", "start", "end", "p"}] with times in seconds of the whole file.
    """
    from faster_whisper import WhisperModel  # slow import: only when a transcript is wanted
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    extra = {} if vad_filter is None else {"vad_filter": vad_filter}
    words = []
    for a, b in zip(cuts[:-1], cuts[1:]):
        segments, _ = model.transcribe(audio[a:b], word_timestamps=True, language="en", beam_size=5,
                                       condition_on_previous_text=False, **extra)
        offset = a / SR
        for seg in segments:
            for w in seg.words:
                words.append({"word": w.word.strip(), "start": round(w.start + offset, 3),
                              "end": round(w.end + offset, 3), "p": round(w.probability, 3)})
    return words


# ---------------------------------------------------------------- tools

def node_exe():
    """The node executable: the machine's install when present, else whatever is on PATH."""
    exe = os.path.join(NODE_DIR, "node.exe")
    return exe if os.path.exists(exe) else "node"


def node_env():
    """Environment for running node: puts the machine's Node install first on PATH."""
    env = dict(os.environ)
    env["PATH"] = NODE_DIR + os.pathsep + env.get("PATH", "")
    return env
