#!/usr/bin/env python3
"""extract_office_svg.py: turn the reference's office drawing into the widget's static room.

    tools/extract_office_svg.py [--reference FILE] [--svg-out FILE] [--sky-out FILE]

Reads the one long <svg> in docs/reference/Office.dc.html and writes

  package/contents/images/office.svg    the room, without the window's sky and without the mullions
  package/contents/code/skyparts.js     the removed shapes as grid rectangles, for Office.qml

The reference fills the window opening from its SKY table through {{...}} template holes: the sky and
its second band, the clouds, the sun or moon, the stars, the skyline and its lit windows. Those are the
elements whose attributes contain `{{`. They move into skyparts.js (`parts`, each with its fill, opacity
and, for the sun or moon, position as either a literal or the name of a field of sky()'s result), so the
widget can paint them with the colours of the local time of day.

The two mullions (the window's cross) are drawn after the sky in the reference. They are removed from the
room too and listed as `mullions`, so the widget draws the sky over the room and the mullions over the sky.
The frame, the sill and everything else stay in office.svg. The window frame's grey rectangle stays
too: the sky covers it.

The grid is 205 x 100 units of 4 px; the script checks that, that the sky elements are one block, and
that nothing else drawn after the sky touches the opening. It stops with a message when the reference
changes shape. Standard library only. Running it twice writes the same bytes.
"""
import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SVG_NS = "http://www.w3.org/2000/svg"
GRID_W, GRID_H, UNIT = 205, 100, 4
HOLE = re.compile(r"^\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}$")


def die(msg):
    print(f"extract_office_svg.py: {msg}", file=sys.stderr)
    raise SystemExit(1)


def local(tag):
    return tag.rsplit("}", 1)[-1]


def read_svg(path):
    text = path.read_text(encoding="utf-8")
    m = re.search(r"<svg\b.*?</svg>", text, re.S)
    if not m:
        die(f"no <svg> in {path}")
    chunk = m.group(0)
    if "xmlns=" not in chunk.split(">", 1)[0]:
        chunk = chunk.replace("<svg", f'<svg xmlns="{SVG_NS}"', 1)
    try:
        return ET.fromstring(chunk)
    except ET.ParseError as e:
        die(f"the <svg> in {path} does not parse: {e}")


def num(text):
    v = float(text)
    return int(v) if v == int(v) else v


def has_hole(el):
    return any("{{" in v for v in el.attrib.values())


def box(el):
    """The grid bounding box (x0, y0, x1, y1) of a rect or polygon, or None."""
    t = local(el.tag)
    if t == "rect":
        x, y = num(el.get("x", "0")), num(el.get("y", "0"))
        return (x, y, x + num(el.get("width")), y + num(el.get("height")))
    if t == "polygon":
        pts = [tuple(float(c) for c in p.split(",")) for p in el.get("points").split()]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return (min(xs), min(ys), max(xs), max(ys))
    return None


def value(raw, what):
    """A number stays a number; {{name}} becomes the string "name"; a colour stays text."""
    m = HOLE.match(raw)
    if m:
        return m.group(1)
    if "{{" in raw:
        die(f"{what}: a hole inside a longer value: {raw!r}")
    try:
        return num(raw)
    except ValueError:
        return raw


def part(el):
    if local(el.tag) != "rect":
        die(f"a window element that is not a rect: <{local(el.tag)}>")
    unknown = set(el.attrib) - {"x", "y", "width", "height", "fill", "opacity"}
    if unknown:
        die(f"a window rect has attributes this script does not carry: {sorted(unknown)}")
    p = {
        "x": value(el.get("x"), "x"),
        "y": value(el.get("y"), "y"),
        "w": value(el.get("width"), "width"),
        "h": value(el.get("height"), "height"),
        "fill": value(el.get("fill"), "fill"),
    }
    if el.get("opacity") is not None:
        p["opacity"] = value(el.get("opacity"), "opacity")
    return p


def js_value(v):
    if isinstance(v, str):
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return repr(v)


def js_part(p):
    return "  {" + ", ".join(f"{k}: {js_value(v)}" for k, v in p.items()) + "},"


def main():
    repo = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--reference", type=Path, default=repo / "docs/reference/Office.dc.html")
    ap.add_argument("--svg-out", type=Path, default=repo / "package/contents/images/office.svg")
    ap.add_argument("--sky-out", type=Path, default=repo / "package/contents/code/skyparts.js")
    args = ap.parse_args()

    root = read_svg(args.reference)
    if root.get("viewBox") != f"0 0 {GRID_W} {GRID_H}":
        die(f"the reference's viewBox is {root.get('viewBox')!r}, expected '0 0 {GRID_W} {GRID_H}'")
    if (root.get("width"), root.get("height")) != (str(GRID_W * UNIT), str(GRID_H * UNIT)):
        die(f"the reference is {root.get('width')} x {root.get('height')} px, expected {GRID_W * UNIT} x {GRID_H * UNIT}")

    kids = list(root)
    shapes = [k for k in kids if local(k.tag) != "defs"]
    holes = [i for i, k in enumerate(shapes) if has_hole(k)]
    if not holes:
        die("no element with a {{...}} hole: nothing to extract")
    if holes != list(range(holes[0], holes[-1] + 1)):
        die(f"the template holes are not one block of elements: positions {holes}")
    first, last = holes[0], holes[-1]

    # The opening is the first sky rectangle: the window's biggest, filled with {{sky}}.
    opening = shapes[first]
    ob = box(opening)
    if opening.get("fill") != "{{sky}}" or ob is None:
        die("the first hole element is not the window's {{sky}} rectangle")

    # Mullions: what follows the sky and lies wholly inside the opening.
    mullion_idx = []
    for i in range(last + 1, len(shapes)):
        b = box(shapes[i])
        if b is None:
            continue
        inside = b[0] >= ob[0] and b[1] >= ob[1] and b[2] <= ob[2] and b[3] <= ob[3]
        touches = b[0] < ob[2] and b[2] > ob[0] and b[1] < ob[3] and b[3] > ob[1]
        if inside and i == last + 1 + len(mullion_idx):
            mullion_idx.append(i)
        elif touches:
            die(f"element {i} is drawn after the sky and touches the opening without being a mullion: "
                f"{ET.tostring(shapes[i], encoding='unicode')[:120]}")
    if not mullion_idx:
        die("no mullions found after the sky")

    sky_parts = [part(shapes[i]) for i in range(first, last + 1)]
    mullions = [part(shapes[i]) for i in mullion_idx]
    drop = set(range(first, last + 1)) | set(mullion_idx)

    # office.svg: the same root, the same order, minus the dropped shapes.
    ET.register_namespace("", SVG_NS)
    out = ET.Element(f"{{{SVG_NS}}}svg", {
        "width": str(GRID_W * UNIT), "height": str(GRID_H * UNIT), "viewBox": f"0 0 {GRID_W} {GRID_H}",
        "shape-rendering": "crispEdges",
    })
    for k in kids:
        if local(k.tag) == "defs":
            out.append(k)
    for i, k in enumerate(shapes):
        if i not in drop:
            out.append(k)
    body = ET.tostring(out, encoding="unicode")
    svg_text = re.sub(r"(<(?:rect|polygon|defs|pattern)\b)", r"\n\1", body).replace("</svg>", "\n</svg>") + "\n"
    svg_text = re.sub(r"\n</(defs|pattern)>", r"</\1>", svg_text)
    args.svg_out.parent.mkdir(parents=True, exist_ok=True)
    args.svg_out.write_text(svg_text, encoding="utf-8")

    lines = [
        "// Written by tools/extract_office_svg.py from docs/reference/Office.dc.html; do not edit.",
        "// The window's sky, as grid rectangles (1 unit = UNIT px), in drawing order. A value that is a string",
        "// not starting with '#' names a field of sky() in office.mjs: fill and opacity (orb, bld, dayOp, ...),",
        "// and for the sun or moon x and y (orbX, orbY). Office.qml paints `parts` over office.svg and",
        "// `mullions` over them.",
        ".pragma library",
        "",
        f"var UNIT = {UNIT};",
        f"var opening = {{x: {ob[0]}, y: {ob[1]}, w: {ob[2] - ob[0]}, h: {ob[3] - ob[1]}}};",
        "",
        "var parts = [",
        *[js_part(p) for p in sky_parts],
        "];",
        "",
        "var mullions = [",
        *[js_part(p) for p in mullions],
        "];",
        "",
    ]
    args.sky_out.parent.mkdir(parents=True, exist_ok=True)
    args.sky_out.write_text("\n".join(lines), encoding="utf-8")

    print(f"{args.svg_out}: {len(shapes) - len(drop)} shapes kept, {len(drop)} removed")
    print(f"{args.sky_out}: {len(sky_parts)} sky parts, {len(mullions)} mullions, opening {ob}")


if __name__ == "__main__":
    main()
