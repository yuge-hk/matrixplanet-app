#!/usr/bin/env python3
"""Generate app icons (icns / ico / png) from one vector-ish master."""
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "matrixplanet" / "assets"
S = 1024

BG = (15, 18, 25, 255)
EDGE = (42, 47, 62, 255)
ACCENT = (228, 67, 50, 255)
WHITE = (232, 232, 236, 255)
MUTED = (120, 124, 140, 255)


def master() -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m, r = 72, 200
    d.rounded_rectangle([m, m, S - m, S - m], radius=r, fill=BG, outline=EDGE, width=8)

    # monitor bezel
    d.rounded_rectangle([168, 236, 856, 636], radius=44, fill=(22, 26, 36, 255),
                        outline=EDGE, width=8)
    # signal line on the screen
    pts = [(220, 486), (300, 486), (340, 414), (392, 556), (444, 452),
           (496, 520), (548, 470), (600, 470), (648, 430), (700, 500), (800, 500)]
    d.line(pts, fill=ACCENT, width=34, joint="curve")
    d.ellipse([780, 480, 820, 520], fill=ACCENT)

    # stand + base
    d.polygon([(452, 636), (572, 636), (614, 726), (410, 726)], fill=EDGE)
    d.rounded_rectangle([330, 726, 694, 784], radius=26, fill=EDGE)
    return img


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    img = master()
    img.save(ASSETS / "icon-1024.png")
    img.resize((512, 512), Image.LANCZOS).save(ASSETS / "icon-512.png")
    img.resize((256, 256), Image.LANCZOS).save(ASSETS / "icon-256.png")
    img.resize((128, 128), Image.LANCZOS).save(ASSETS / "icon-128.png")
    img.resize((64, 64), Image.LANCZOS).save(ASSETS / "icon-64.png")
    img.resize((32, 32), Image.LANCZOS).save(ASSETS / "icon-32.png")

    img.save(ASSETS / "icon.ico",
             sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

    iconset = ASSETS / "icon.iconset"
    iconset.mkdir(exist_ok=True)
    for size in (16, 32, 128, 256, 512):
        img.resize((size, size), Image.LANCZOS).save(iconset / f"icon_{size}x{size}.png")
        img.resize((size * 2, size * 2), Image.LANCZOS).save(iconset / f"icon_{size}x{size}@2x.png")
    try:
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(ASSETS / "icon.icns")],
                       check=True)
        print("icon.icns ok")
    except Exception as exc:
        print("iconutil skipped:", exc)
    print("icons written to", ASSETS)


if __name__ == "__main__":
    main()
