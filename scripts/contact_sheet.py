"""Contact sheet: a grid of stills, each labelled, for look checks.

usage: python scripts/contact_sheet.py out.jpg <cols> img1 img2 ... [--width 270] [--dark]

Each still is scaled to --width pixels wide and gets a label strip above it.
  default  white sheet, black label = the file name without extension (e.g. "x_240");
  --dark   dark sheet, white label = the last folder + file name (e.g. "5/00240.png"),
           for stills from several shot folders.
"""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw

LIGHT = {"bg": "white", "fg": "black", "strip": 18, "text_y": 3, "quality": 88}
DARK = {"bg": (20, 20, 24), "fg": (255, 255, 255), "strip": 16, "text_y": 2, "quality": 90}


def label(path, dark):
    p = Path(path)
    return f"{p.parent.name}/{p.name}" if dark else p.stem


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("cols", type=int)
    ap.add_argument("images", nargs="+")
    ap.add_argument("--width", type=int, default=270, help="cell width in pixels")
    ap.add_argument("--dark", action="store_true", help="dark sheet with folder/file labels")
    args = ap.parse_args()
    style = DARK if args.dark else LIGHT

    w = args.width
    ims = [Image.open(p).convert("RGB") for p in args.images]
    ims = [im.resize((w, int(im.height * w / im.width)), Image.LANCZOS) for im in ims]
    h = max(im.height for im in ims)
    cell_h = h + style["strip"]
    rows = (len(ims) + args.cols - 1) // args.cols

    sheet = Image.new("RGB", (args.cols * w, rows * cell_h), style["bg"])
    draw = ImageDraw.Draw(sheet)
    for i, (path, im) in enumerate(zip(args.images, ims)):
        x, y = (i % args.cols) * w, (i // args.cols) * cell_h
        sheet.paste(im, (x, y + style["strip"]))
        draw.text((x + 4, y + style["text_y"]), label(path, args.dark), fill=style["fg"])
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)  # a fresh video has no sheets folder yet
    sheet.save(args.out, quality=style["quality"])
    print(args.out, sheet.size)


if __name__ == "__main__":
    main()
