"""Side-by-side review sheet: our frames on top, the reference frames below, all at the same height.

usage: python scripts/compare_sheet.py out.jpg --ours a.jpg b.jpg ... --ref r1.jpg r2.jpg ... [--h 640]

Either row may be left out. Images in a row sit 8 px apart; the rows sit 16 px apart.
"""
import argparse
import os

from PIL import Image

GAP_X, GAP_Y = 8, 16


def make_row(paths, h):
    """One row of images, each scaled to height h."""
    ims = [Image.open(p).convert("RGB") for p in paths]
    ims = [im.resize((round(im.width * h / im.height), h), Image.LANCZOS) for im in ims]
    row = Image.new("RGB", (sum(im.width for im in ims) + GAP_X * (len(ims) - 1), h), "white")
    x = 0
    for im in ims:
        row.paste(im, (x, 0))
        x += im.width + GAP_X
    return row


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--ours", nargs="*", default=[])
    ap.add_argument("--ref", nargs="*", default=[])
    ap.add_argument("--h", type=int, default=640, help="row height in pixels")
    args = ap.parse_args()

    rows = [make_row(paths, args.h) for paths in (args.ours, args.ref) if paths]
    if not rows:
        ap.error("give --ours and/or --ref images")
    sheet = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows) + GAP_Y * (len(rows) - 1)),
                      "white")
    y = 0
    for row in rows:
        sheet.paste(row, (0, y))
        y += row.height + GAP_Y
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)  # a fresh video has no sheets folder yet
    sheet.save(args.out, quality=88)
    print(args.out, sheet.size)


if __name__ == "__main__":
    main()
