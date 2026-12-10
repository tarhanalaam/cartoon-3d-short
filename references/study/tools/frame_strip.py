"""A strip of consecutive frames, to study a short action frame by frame (a blink, a strike, a whip pan).

Usage:  python frame_strip.py <video> <out.jpg> <start_seconds> <n_frames>

Decodes <n_frames> frames in a row from <start_seconds>, each at 180x320,
labelled +0f, +1f, ... (frames after the start).
"""
import argparse
import os

from PIL import Image, ImageDraw

from video_io import read_frames

TILE_W, TILE_H = 180, 320   # size of one frame in the strip
LABEL_H = 16                # white strip above the frames for the labels


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("out")
    ap.add_argument("start", type=float, help="start time in seconds")
    ap.add_argument("count", type=int, help="number of frames")
    args = ap.parse_args()

    frames = read_frames(args.video, TILE_W, TILE_H, start=args.start, count=args.count)
    strip = Image.new("RGB", (TILE_W * len(frames), TILE_H + LABEL_H), "white")
    draw = ImageDraw.Draw(strip)
    for k, frame in enumerate(frames):
        strip.paste(Image.fromarray(frame), (k * TILE_W, LABEL_H))
        draw.text((k * TILE_W + 3, 2), f"+{k}f", fill="black")
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    strip.save(args.out, quality=88)


if __name__ == "__main__":
    main()
