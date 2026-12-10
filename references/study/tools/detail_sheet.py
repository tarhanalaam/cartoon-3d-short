"""Put chosen 2 fps frames side by side at near-full size, to compare details between moments.

Usage:  python detail_sheet.py <study_dir> <out.jpg> <idx> [<idx> ...]

<study_dir> is a folder made by frame_sheets.py (it reads <study_dir>/f/f_NNN.jpg).
<idx> is a 2 fps frame index (idx / 2 = seconds). Add a crop box to zoom in:
    12:0,600,720,1280     frame 12, cropped to x0,y0,x1,y1 in 720x1280 pixels
Every tile is scaled to 900 px high and labelled with its time.
"""
import argparse
import os

from PIL import Image, ImageDraw

SAMPLE_FPS = 2   # must match frame_sheets.py
TILE_H = 900     # height of every tile on the sheet
LABEL_H = 20     # white strip above the tiles for the time labels
GAP = 6          # white gap between tiles


def load_tile(study_dir, item):
    """'12' or '12:x0,y0,x1,y1' -> (scaled image, time label)."""
    idx, _, box = item.partition(":")
    idx = int(idx)
    im = Image.open(os.path.join(study_dir, "f", f"f_{idx:03d}.jpg"))
    if box:
        im = im.crop(tuple(int(v) for v in box.split(",")))
    scale = TILE_H / im.height
    im = im.resize((int(im.width * scale), TILE_H), Image.LANCZOS)
    return im, f"{idx / SAMPLE_FPS:.1f}s"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("study_dir")
    ap.add_argument("out")
    ap.add_argument("items", nargs="+", metavar="idx[:x0,y0,x1,y1]")
    args = ap.parse_args()

    tiles = [load_tile(args.study_dir, it) for it in args.items]
    width = sum(t.width for t, _ in tiles) + GAP * (len(tiles) - 1)
    sheet = Image.new("RGB", (width, TILE_H + LABEL_H), "white")
    draw = ImageDraw.Draw(sheet)
    x = 0
    for tile, label in tiles:
        sheet.paste(tile, (x, LABEL_H))
        draw.text((x + 4, 4), label, fill="black")
        x += tile.width + GAP
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    sheet.save(args.out, quality=90)


if __name__ == "__main__":
    main()
