#!/usr/bin/env python3
"""Shrink screen images (screenshots, design exports) for a flow-tree page.

Usage:
    python3 prep_images.py OUT_DIR image1.png image2.jpg ... [--max 1400] [--names pdp,cart]

Writes each image into OUT_DIR as WebP (or PNG/JPEG if this Pillow has no WebP),
with its longer side at most --max pixels, and prints "images" entries to paste
into the flow JSON. Fill in each "alt" with what the screen shows.
Names default to the input file names, cleaned up; --names sets them in order.
Needs Pillow (pip install pillow).
"""
import argparse
import json
import os
import re
import sys

try:
    from PIL import Image, ImageOps, features
except ImportError:
    sys.exit("Pillow is missing: pip install pillow (or copy PNG/JPEG/WebP files as they are).")


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", os.path.splitext(os.path.basename(name))[0].lower()).strip("-") or "screen"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out_dir")
    ap.add_argument("images", nargs="+")
    ap.add_argument("--max", type=int, default=1400, help="longest side in pixels (default 1400)")
    ap.add_argument("--names", help="comma-separated output names, in the same order as the images")
    a = ap.parse_args()

    names = a.names.split(",") if a.names else [slug(p) for p in a.images]
    if len(names) != len(a.images):
        sys.exit("--names needs one name per image.")
    os.makedirs(a.out_dir, exist_ok=True)
    webp = features.check("webp")
    entries, total = [], 0
    for path, name in zip(a.images, names):
        try:
            im = ImageOps.exif_transpose(Image.open(path))
        except Exception as e:  # HEIC/AVIF without plugins, broken files
            print(f"skipped {path}: {e}. Convert it to PNG or JPEG first.", file=sys.stderr)
            continue
        im.thumbnail((a.max, a.max))
        alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
        if webp:
            out = os.path.join(a.out_dir, name + ".webp")
            im.convert("RGBA" if alpha else "RGB").save(out, "WEBP", quality=82, method=6)
        elif alpha:
            out = os.path.join(a.out_dir, name + ".png")
            im.convert("RGBA").save(out, "PNG", optimize=True)
        else:
            out = os.path.join(a.out_dir, name + ".jpg")
            im.convert("RGB").save(out, "JPEG", quality=84, optimize=True)
        size = os.path.getsize(out)
        total += size
        print(f"{out}  {im.width}x{im.height}  {size // 1024} KB", file=sys.stderr)
        entries.append({"src": os.path.join(os.path.basename(os.path.normpath(a.out_dir)), os.path.basename(out)), "alt": "", "caption": ""})
    print(f"total {total // 1024} KB", file=sys.stderr)
    print(json.dumps(entries, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
