"""Build Home Assistant brand images for the integration from official logo files.

Usage:
    python3 scripts/make_brand_images.py --mark MARK.png --logo WORDMARK.png \
        [--dark-logo WORDMARK_INVERTED.png]

    python3 scripts/make_brand_images.py --logo WORDMARK.png --mark-from-logo

--mark          Square logo mark (ideally 512px or larger).
--logo          Wordmark for light backgrounds.
--dark-logo     Wordmark for dark backgrounds (optional).
--mark-from-logo  Cut the mark out of the left side of --logo instead.

Writes custom_components/nexus_mods/brand/: icon.png, icon@2x.png, logo.png,
logo@2x.png and, if given, dark_logo.png and dark_logo@2x.png. Images are
trimmed to their visible pixels as Home Assistant's brand rules require.
Needs Pillow.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "custom_components" / "nexus_mods" / "brand"


def trim(img: Image.Image) -> Image.Image:
    img = img.convert("RGBA")
    bbox = img.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
    return img.crop(bbox) if bbox else img


def mark_from_logo(img: Image.Image) -> Image.Image:
    """Return the leftmost connected block of columns (the logo mark)."""
    img = trim(img)
    alpha = img.getchannel("A")
    width, height = img.size
    empty_run = 0
    for x in range(width):
        column_empty = all(alpha.getpixel((x, y)) <= 8 for y in range(height))
        empty_run = empty_run + 1 if column_empty else 0
        if empty_run >= 5:
            return trim(img.crop((0, 0, x, height)))
    return img


def square(img: Image.Image, size: int) -> Image.Image:
    img = trim(img)
    scale = size / max(img.size)
    resized = img.resize(
        (max(1, round(img.width * scale)), max(1, round(img.height * scale))),
        Image.LANCZOS,
    )
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(resized, ((size - resized.width) // 2, (size - resized.height) // 2))
    return canvas


def logo(img: Image.Image, shortest: int) -> Image.Image:
    img = trim(img)
    scale = shortest / min(img.size)
    return img.resize(
        (round(img.width * scale), round(img.height * scale)), Image.LANCZOS
    )


def save(img: Image.Image, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    img.save(OUT / name, optimize=True)
    print(f"wrote {OUT / name} {img.size}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mark", type=Path)
    parser.add_argument("--logo", type=Path, required=True)
    parser.add_argument("--dark-logo", type=Path)
    parser.add_argument("--mark-from-logo", action="store_true")
    args = parser.parse_args()

    wordmark = Image.open(args.logo)
    if args.mark:
        mark = Image.open(args.mark)
    elif args.mark_from_logo:
        mark = mark_from_logo(wordmark)
    else:
        parser.error("give --mark or --mark-from-logo")

    smallest = min(trim(mark).size)
    if smallest < 512:
        print(f"note: mark is only {smallest}px; icon@2x.png will be upscaled")

    save(square(mark, 256), "icon.png")
    save(square(mark, 512), "icon@2x.png")
    save(logo(wordmark, 128), "logo.png")
    save(logo(wordmark, 256), "logo@2x.png")
    if args.dark_logo:
        dark = Image.open(args.dark_logo)
        save(logo(dark, 128), "dark_logo.png")
        save(logo(dark, 256), "dark_logo@2x.png")


if __name__ == "__main__":
    main()
