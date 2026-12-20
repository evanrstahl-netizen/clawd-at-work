#!/usr/bin/env python3
"""verify_shell.py: shell() + the catalog's pieces must redraw package/contents/images/office.svg pixel for pixel (needs rsvg-convert, Pillow)."""
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

sys.path.insert(0, str(Path(__file__).resolve().parent))
from furniture import shell            # noqa: E402
from rooms import shipped_room         # noqa: E402
from svgkit import ORIGINAL_SVG, Svg   # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    s = Svg(205, 100)
    shell(s, 0, 205, 102.5, lamps=(53, 89, 139, 169))
    shipped_room(s)
    mine, orig = Path(tmp, "mine.svg"), Path(tmp, "o.png")
    s.save(mine)
    subprocess.run(["rsvg-convert", str(mine), "-o", str(Path(tmp, "mine.png"))], check=True)
    subprocess.run(["rsvg-convert", str(ORIGINAL_SVG), "-o", str(orig)], check=True)
    diff = ImageChops.difference(Image.open(Path(tmp, "mine.png")).convert("RGB"), Image.open(orig).convert("RGB")).getbbox()
    print("identical" if diff is None else "DIFFERENT in %s" % (diff,))
    sys.exit(0 if diff is None else 1)
