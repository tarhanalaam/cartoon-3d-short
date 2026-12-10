"""Contact sheets of a whole video at 2 frames per second.

Usage:  python frame_sheets.py <video> <out_dir>

Writes:
  <out_dir>/f/f_000.jpg, f_001.jpg ...   every 2 fps frame at 720x1280 (frame k is at k / 2 seconds);
                                         detail_sheet.py reads these
  <out_dir>/sheets/s0.jpg, s1.jpg ...    contact sheets: 8 x 3 frames (12 s) each, labelled with their time
Works for any input frame rate or size: ffmpeg resamples to 2 fps and scales to 720x1280.
"""
import argparse
import os

from PIL import Image, ImageDraw

from video_io import read_frames

SAMPLE_FPS = 2               # frames kept per second of video
FULL_W, FULL_H = 720, 1280   # size of the saved frames
COLS, ROWS = 8, 3            # frames per contact sheet: 8 x 3 = 24 = 12 s
TILE_W, TILE_H = 270, 480    # size of one frame on a sheet
LABEL_H = 18                 # white strip above each tile for the time label


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("out_dir")
    args = ap.parse_args()

    frames = read_frames(args.video, FULL_W, FULL_H, fps=SAMPLE_FPS)
    frame_dir = os.path.join(args.out_dir, "f")
    sheet_dir = os.path.join(args.out_dir, "sheets")
    os.makedirs(frame_dir, exist_ok=True)
    os.makedirs(sheet_dir, exist_ok=True)

    # 1) every sampled frame at full size
    for k, frame in enumerate(frames):
        Image.fromarray(frame).save(os.path.join(frame_dir, f"f_{k:03d}.jpg"), quality=90)

    # 2) contact sheets, COLS x ROWS tiles each, every tile labelled with its time in seconds
    per_sheet = COLS * ROWS
    for first in range(0, len(frames), per_sheet):
        sheet = Image.new("RGB", (TILE_W * COLS, (TILE_H + LABEL_H) * ROWS), "white")
        draw = ImageDraw.Draw(sheet)
        for k, frame in enumerate(frames[first:first + per_sheet]):
            x = (k % COLS) * TILE_W
            y = (k // COLS) * (TILE_H + LABEL_H)
            tile = Image.fromarray(frame).resize((TILE_W, TILE_H), Image.LANCZOS)
            sheet.paste(tile, (x, y + LABEL_H))
            draw.text((x + 4, y + 3), f"{(first + k) / SAMPLE_FPS:.1f}s", fill="black")
        sheet.save(os.path.join(sheet_dir, f"s{first // per_sheet}.jpg"), quality=85)

    print(len(frames), "frames")


if __name__ == "__main__":
    main()
