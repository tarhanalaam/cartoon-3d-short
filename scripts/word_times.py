"""Word timings for a voice-over: faster-whisper, aligned to the script text.

usage: python scripts/word_times.py video_N/voice/voice.wav video_N/script.md video_N/voice/words.json [--model medium.en]

1. The spoken text is the first ``` block of script.md; audio tags like [sighs] are dropped.
2. The take is transcribed in pieces of 10 s or less, cut at pauses: a single whole-file pass can skip
   long stretches of speech and hallucinate lines, and with VAD on it can skip the opening instead.
3. The recognised words are aligned to the script words (difflib on normalised tokens, so "1173" and
   the script's spelling can still meet). words.json always carries the SCRIPT spelling; script words
   that were not matched get interpolated times.

Writes [{"word", "start", "end", "line", "i"}] in seconds, plus the raw recognition as words_raw.json
next to it. Hand-fix the result around audio tags and pauses.
"""
import argparse
import difflib
import json
import re
import sys
from pathlib import Path

import numpy as np

from common import SR, frame_rms, read_audio, transcribe_pieces

WIN = 400  # 25 ms loudness frames at 16 kHz
QUIET_DB = -40
MIN_PAUSE = 10  # frames (0.25 s): a pause long enough to cut at
MIN_PIECE = 4 * SR  # a piece is at least 4 s ...
MAX_PIECE = 10 * SR  # ... and at most 10 s


def script_words(script_path):
    """[(word, line index)] of the first fenced block in script.md, plus its spoken lines."""
    text = Path(script_path).read_text(encoding="utf-8")
    m = re.search(r"^```[\w-]*[ \t]*\n(.*?)^```", text, re.S | re.M)  # ``` or ```text
    if not m:
        sys.exit("no ``` block with the script found in " + script_path)
    lines = [re.sub(r"\[[^\]]*\]", " ", line).strip() for line in m.group(1).strip().splitlines()]
    lines = [line for line in lines if line.split()]  # blank and tag-only lines carry no words
    words = [(w, li) for li, line in enumerate(lines) for w in line.split()]
    return words, lines


def piece_cuts(audio):
    """Sample positions that split the audio into pieces of <= 10 s, cut in pauses where possible."""
    rms = frame_rms(audio, WIN)
    quiet = 20 * np.log10(rms) < QUIET_DB
    cuts, run_start = [0], None
    for i, q in enumerate(quiet):  # cut in the middle of every pause of 0.25 s+, at least 4 s apart
        if q and run_start is None:
            run_start = i
        elif not q and run_start is not None:
            if i - run_start >= MIN_PAUSE:
                mid = (run_start + i) // 2 * WIN
                if mid - cuts[-1] > MIN_PIECE:
                    cuts.append(mid)
            run_start = None
    cuts.append(len(audio))
    # a piece still over 10 s is split at its quietest frame between +4 s and +10 s
    i = 0
    while i < len(cuts) - 1:
        a, b = cuts[i], cuts[i + 1]
        if b - a > MAX_PIECE:
            f0, f1 = (a + MIN_PIECE) // WIN, min((a + MAX_PIECE) // WIN, len(rms))
            if f1 > f0:
                cuts.insert(i + 1, int(f0 + np.argmin(rms[f0:f1])) * WIN)
        i += 1
    return cuts


def norm(word):
    return re.sub(r"[^a-z0-9]", "", word.lower())


def align(script, raw):
    """(start, end) for every script word, and the difflib opcodes used."""
    a = [norm(w) for w, _ in script]
    b = [norm(r["word"]) for r in raw]
    ops = difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes()
    times = [None] * len(a)
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal" or (tag == "replace" and i2 - i1 == j2 - j1):  # one to one
            for k in range(i2 - i1):
                times[i1 + k] = (raw[j1 + k]["start"], raw[j1 + k]["end"])
        elif tag == "replace":  # n script words <-> m recognised words: spread them over the recognised span
            s0, e0 = raw[j1]["start"], raw[j2 - 1]["end"]
            n = i2 - i1
            for k in range(n):
                times[i1 + k] = (s0 + (e0 - s0) * k / n, s0 + (e0 - s0) * (k + 1) / n)
    # unmatched words: start at the previous word's end, last up to 0.3 s (but not past the next word)
    for i in range(len(times)):
        if times[i] is None:
            prv = next((times[k][1] for k in range(i - 1, -1, -1) if times[k]), 0.0)
            nxt = next((times[k][0] for k in range(i + 1, len(times)) if times[k]), prv + 0.3)
            times[i] = (prv, max(prv + 0.05, min(nxt, prv + 0.3)))
    return times, ops


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("wav")
    ap.add_argument("script")
    ap.add_argument("out")
    ap.add_argument("--model", default="medium.en", help="faster-whisper model name")
    args = ap.parse_args()

    script, lines = script_words(args.script)
    audio = read_audio(args.wav)
    raw = transcribe_pieces(audio, piece_cuts(audio), args.model, vad_filter=False)
    Path(args.out).with_name("words_raw.json").write_text(json.dumps(raw, indent=1), encoding="utf-8")

    times, ops = align(script, raw)
    result = [{"word": w, "start": round(t[0], 3), "end": round(t[1], 3), "line": li, "i": i}
              for i, ((w, li), t) in enumerate(zip(script, times))]
    Path(args.out).write_text(json.dumps(result, indent=1), encoding="utf-8")

    unmatched = sum(1 for op in ops if op[0] != "equal")
    print(f"{len(result)} script words, {len(raw)} recognised, {unmatched} non-equal ops")
    for li, line in enumerate(lines):
        ws = [r for r in result if r["line"] == li]
        print(f"L{li+1:02d} {ws[0]['start']:6.2f}-{ws[-1]['end']:6.2f}  {line[:60]}")


if __name__ == "__main__":
    main()
