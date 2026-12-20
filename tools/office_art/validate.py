"""validate: the drawing rules of docs/INTERNALS.md ("The office drawing") as checks on a room's SVG text.

Everything is a `rect` on the 4 px grid (whole cells, inside the picture); the only polygons are the room's own planes (the floor's
lines, the side walls, the cones of the lamps); a fill is a #rrggbb colour or one of the floor's dither patterns; no gradient,
filter, transform, stroke, image, text or curve. validate_svg() returns the list of problems (empty when the picture is fine).
Standard library only.
"""
import re
import xml.etree.ElementTree as ET

UNIT = 4
SVG_NS = "http://www.w3.org/2000/svg"
ALLOWED_TAGS = {"svg", "defs", "pattern", "rect", "polygon"}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
PATTERN_FILL = re.compile(r"^url\(#ofd[0-9]\)$")
# the polygons a room may have: the floor's perspective lines, the side walls, the lamps' cones
PLANE_FILLS = {"#1b1f24": "floor line", "#22262d": "side wall", "#ffe08a": "lamp cone"}
FORBIDDEN_ATTRS = ("transform", "stroke", "filter", "mask", "clip-path", "style", "rx", "ry")


def local(tag):
    return tag.rsplit("}", 1)[-1]


def is_int(text):
    try:
        v = float(text)
    except (TypeError, ValueError):
        return False
    return v == int(v)


def validate_svg(text, grid_w=None, grid_h=None):
    """Problems of the SVG in `text`; (grid_w, grid_h) is the size it must have in grid units, when given."""
    problems = []
    if re.search(r"gradient|filter|feGaussian|<image|<use|<text|<path|<circle|<ellipse|<line|<style", text, re.I):
        problems.append("the file uses something other than rects and polygons (gradient, filter, image, text, path ...)")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        return problems + ["does not parse: %s" % e]
    if local(root.tag) != "svg":
        return problems + ["the root is not <svg>"]
    w, h = root.get("width"), root.get("height")
    if not (is_int(w) and is_int(h)) or int(float(w)) % UNIT or int(float(h)) % UNIT:
        problems.append("width and height must be whole multiples of %d px (%s x %s)" % (UNIT, w, h))
        return problems
    gw, gh = int(float(w)) // UNIT, int(float(h)) // UNIT
    if grid_w is not None and (gw, gh) != (grid_w, grid_h):
        problems.append("the picture is %d x %d units, the room is %d x %d" % (gw, gh, grid_w, grid_h))
    if root.get("viewBox") != "0 0 %d %d" % (gw, gh):
        problems.append("viewBox is %r, it should be '0 0 %d %d' (one unit = one 4 px cell)" % (root.get("viewBox"), gw, gh))
    if root.get("shape-rendering") != "crispEdges":
        problems.append("shape-rendering must be crispEdges")
    rects = polys = 0
    for el in root.iter():
        tag = local(el.tag)
        if tag not in ALLOWED_TAGS:
            problems.append("an element <%s>" % tag)
            continue
        for attr in FORBIDDEN_ATTRS:
            if el.get(attr) is not None:
                problems.append("<%s> has %s" % (tag, attr))
        if tag in ("svg", "defs", "pattern"):
            continue
        fill = el.get("fill") or ""
        if not (HEX.match(fill) or PATTERN_FILL.match(fill)):
            problems.append("<%s> fill %r is not #rrggbb or a floor pattern" % (tag, fill))
        op = el.get("opacity")
        if op is not None:
            try:
                if not 0 < float(op) <= 1:
                    problems.append("<%s> opacity %s is not in (0, 1]" % (tag, op))
            except ValueError:
                problems.append("<%s> opacity %r" % (tag, op))
        if tag == "rect":
            if el.get("x") is None:        # the 1 x 1 tile inside a <pattern>
                continue
            rects += 1
            vals = [el.get(k) for k in ("x", "y", "width", "height")]
            if not all(is_int(v) for v in vals):
                problems.append("a rect off the grid: %s" % (vals,))
                continue
            x, y, rw, rh = (int(float(v)) for v in vals)
            if rw <= 0 or rh <= 0:
                problems.append("an empty rect: %s" % (vals,))
            if x < 0 or y < 0 or x + rw > gw or y + rh > gh:
                problems.append("a rect outside the picture: %s in %d x %d" % (vals, gw, gh))
        else:
            polys += 1
            if fill not in PLANE_FILLS:
                problems.append("a polygon that is not a floor line, side wall or lamp cone (fill %s)" % fill)
            pts = el.get("points", "").split()
            if len(pts) < 3:
                problems.append("a polygon with %d points" % len(pts))
            for p in pts:
                try:
                    px, py = (float(c) for c in p.split(","))
                except ValueError:
                    problems.append("a polygon point %r" % p)
                    continue
                if round(px * 10) != px * 10 and abs(px * 10 - round(px * 10)) > 1e-6 or abs(py * 10 - round(py * 10)) > 1e-6:
                    problems.append("a polygon point off the tenth of a cell: %r" % p)
                if px < -0.001 or py < -0.001 or px > gw + 0.001 or py > gh + 0.001:
                    problems.append("a polygon point outside the picture: %r" % p)
    if rects == 0:
        problems.append("no rects")
    # the planes are few: lines (about 14 per bay), two side walls and a cone per lamp
    if polys > 140:
        problems.append("%d polygons: the planes of a room are few, the furniture is rects" % polys)
    return problems
