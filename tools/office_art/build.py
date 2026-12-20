#!/usr/bin/env python3
"""build.py: draws the rooms of the office styles Wide, Two floors and Open plan.

    python3 tools/office_art/build.py [--check] [--out DIR]

Writes package/contents/images/office-wide.svg, office-floors.svg and office-open.svg (or into DIR). The rooms are built by rooms.py from
the shipped room's pieces and furniture.py's generators, checked by validate.py (whole cells on the 4 px grid, no gradients, only
the room's own planes as polygons), and written as the same bytes every time. The shipped room itself (office.svg, the Classic style)
is not drawn here: it comes from docs/reference/Office.dc.html through tools/extract_office_svg.py.

--check writes nothing: it exits 1 when a file in the package differs from what this would write, or a room fails the checks.
The sky of the windows is not in the pictures: the widget paints it (package/contents/code/skyparts.js for the tall window, office.mjs's
ribbonRects() for a ribbon), so the pictures have a dark opening there. `--metadata` prints each room's size, window openings and ceiling
lamps as JSON (tests/test_office_art.py compares them with package/contents/code/styles.mjs).
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rooms                      # noqa: E402
import validate                   # noqa: E402

ROOT = HERE.parent.parent
IMAGES = ROOT / "package" / "contents" / "images"


def file_name(key):
    return "office-%s.svg" % key


def build(out_dir=IMAGES):
    """{file name: (svg text, room, problems)}."""
    out = {}
    for key, room in rooms.build_all().items():
        text = room.svg.to_string()
        out[file_name(key)] = (text, room, validate.validate_svg(text, room.svg.w, room.svg.h))
    return out


def metadata():
    return {key: dict(width=r.w, height=r.h, windows=r.windows, lamps=r.lamps) for key, r in rooms.build_all().items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 when a file differs or a room fails the checks")
    ap.add_argument("--out", default=str(IMAGES), help="the folder to write to (default: package/contents/images)")
    ap.add_argument("--metadata", action="store_true", help="print the rooms' sizes, window openings and lamps as JSON and stop")
    args = ap.parse_args()
    if args.metadata:
        print(json.dumps(metadata(), indent=1, sort_keys=True))
        return 0
    out = Path(args.out)
    bad = 0
    for name, (text, room, problems) in build().items():
        for p in problems:
            print("%s: %s" % (name, p), file=sys.stderr)
        bad += len(problems)
        path = out / name
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                print("%s differs from what build.py draws" % path, file=sys.stderr)
                bad += 1
        elif not problems:
            out.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            print("wrote %s (%d x %d px, %d shapes)" % (path, room.w, room.h, len(room.svg.els)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
