#!/usr/bin/env python3
"""Generate the TUK Soporte icons from tuk/logo.png into tuk/icons/.

Run locally (needs Pillow); the outputs are versioned. Output paths mirror the
upstream paths listed in apply_tuk.ICON_TARGETS, which the ``icons`` patch
copies over the checkout.
"""
from __future__ import annotations

import base64
import io
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from apply_tuk import ICON_TARGETS  # noqa: E402

LOGO = HERE / "logo.png"
OUT = HERE / "icons"
RESAMPLE = Image.Resampling.LANCZOS
# every size Windows asks for at 100-200% scaling (same list as rdgen) plus 16/32/48/256
ICO_SIZES = [256, 128, 96, 64, 48, 40, 32, 24, 20, 16]
ICNS_SIZES = [16, 32, 64, 128, 256, 512, 1024]


def resized(logo: Image.Image, size: int) -> Image.Image:
    return logo.resize((size, size), RESAMPLE)


def png_bytes(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def write_ico(logo: Image.Image, dest: Path) -> None:
    ims = [resized(logo, s) for s in ICO_SIZES]
    ims[0].save(dest, format="ICO", sizes=[(s, s) for s in ICO_SIZES], append_images=ims[1:])


def write_icns(logo: Image.Image, dest: Path) -> None:
    ims = [resized(logo, s) for s in ICNS_SIZES]
    ims[-1].save(dest, format="ICNS", append_images=ims[:-1])


def write_svg(logo: Image.Image, dest: Path, size: int) -> None:
    b64 = base64.b64encode(png_bytes(resized(logo, size))).decode("ascii")
    dest.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" '
        'xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{size}" height="{size}" viewBox="0 0 {size} {size}">'
        f'<image width="{size}" height="{size}" '
        f'href="data:image/png;base64,{b64}" '
        f'xlink:href="data:image/png;base64,{b64}"/></svg>\n',
        encoding="utf-8",
    )


def main() -> int:
    logo = Image.open(LOGO).convert("RGBA")
    for rel, spec in ICON_TARGETS.items():
        dest = OUT / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if spec == "ico":
            write_ico(logo, dest)
        elif spec == "icns":
            write_icns(logo, dest)
        elif rel.endswith(".svg"):
            write_svg(logo, dest, spec[0])
        elif rel.endswith(".ico"):
            resized(logo, spec[0]).save(dest, format="ICO", sizes=[spec])
        else:
            resized(logo, spec[0]).save(dest, format="PNG", optimize=True)
        print(f"wrote {dest.relative_to(HERE.parent)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
