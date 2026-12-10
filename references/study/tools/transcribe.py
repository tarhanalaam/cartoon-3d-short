"""Word-timed transcript of a video's narration, to study script pacing.

Usage:  python transcribe.py <video> <out.txt>

Runs faster-whisper ("small.en", on the CPU) on the audio, which ffmpeg decodes (PyAV can't be used
for decoding on this machine). Writes one line per segment, "[start-end] text", plus a summary line
with the word count, duration and words per second. The text is also printed.
"""
import argparse

from video_io import read_audio

RATE = 16000  # Whisper works on 16 kHz mono


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("out")
    args = ap.parse_args()

    audio = read_audio(args.video, RATE)
    if len(audio) == 0:
        ap.error(f"no audio track in {args.video}")
    from faster_whisper import WhisperModel  # imported here so -h is instant and works without it

    model = WhisperModel("small.en", device="cpu", compute_type="int8")
    # word_timestamps: per-word times for the words/s figure; no VAD or text carry-over, so every word is kept
    segments, _ = model.transcribe(audio, word_timestamps=True, vad_filter=False, condition_on_previous_text=False)

    lines, words = [], []
    for seg in segments:
        lines.append(f"[{seg.start:5.1f}-{seg.end:5.1f}] {seg.text.strip()}")
        words += seg.words or []

    duration = len(audio) / RATE
    text = "\n".join(lines) + f"\n\nwords {len(words)}, duration {duration:.1f}s, {len(words) / duration:.2f} words/s"
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(text)
    print(text)


if __name__ == "__main__":
    main()
