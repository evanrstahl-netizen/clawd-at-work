"""svgkit: a tiny toolkit for building the office rooms as SVG on the widget's 4 px grid.

A Svg is a list of grid-unit rects and polygons in paint order (one unit = 4 px, as in package/contents/images/office.svg).
`Original` loads the shipped office.svg and cuts it into pieces by paint-order index ranges (the file is flat, and the
reference draws one piece after the other), so the rooms can copy the real furniture and move it by whole cells.
Everything is a `rect` on the grid; the only polygons are floor lines, side walls and lamp cones, as in the widget.
Standard library only.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
ORIGINAL_SVG = ROOT / "package" / "contents" / "images" / "office.svg"
UNIT = 4

# floor dither rows of the shipped room (ofd0..2) and two more for the deeper floors of the big rooms
PATTERNS = {
    "ofd0": "#252a30", "ofd1": "#2a3037", "ofd2": "#30363e", "ofd3": "#363d46", "ofd4": "#3b434d",
}

PALETTE = {
    "wood": ["#7a6552", "#6b5748", "#5a4a3c", "#4a3a2e", "#3b2f26"],
    "purple": ["#7a6c96", "#6a5c86", "#5a4d72", "#4a3f5e", "#3b3350"],
    "grey": ["#c8ced4", "#8a939d", "#6b7480", "#4a5058"],
    "shadow": "#14171b",
}


def fnum(v):
    v = float(v)
    return str(int(v)) if v == int(v) else ("%.1f" % v).rstrip("0").rstrip(".")


class El:
    """One drawn shape: kind 'rect' (x, y, w, h) or 'polygon' (points), fill, opacity."""

    __slots__ = ("kind", "x", "y", "w", "h", "pts", "fill", "op")

    def __init__(self, kind, fill, op=None, x=0, y=0, w=0, h=0, pts=None):
        self.kind, self.fill, self.op = kind, fill, op
        self.x, self.y, self.w, self.h, self.pts = x, y, w, h, pts

    def bbox(self):
        if self.kind == "rect":
            return (self.x, self.y, self.x + self.w, self.y + self.h)
        xs = [p[0] for p in self.pts]
        ys = [p[1] for p in self.pts]
        return (min(xs), min(ys), max(xs), max(ys))

    def moved(self, dx, dy):
        if self.kind == "rect":
            return El("rect", self.fill, self.op, self.x + dx, self.y + dy, self.w, self.h)
        return El("polygon", self.fill, self.op, pts=[(px + dx, py + dy) for px, py in self.pts])

    def recolored(self, mapping):
        return El(self.kind, mapping.get(self.fill, self.fill), self.op, self.x, self.y, self.w, self.h, self.pts)

    def svg(self):
        op = "" if self.op is None else ' opacity="%s"' % ("%.2f" % self.op).rstrip("0").rstrip(".")
        if self.kind == "rect":
            return '<rect x="%s" y="%s" width="%s" height="%s" fill="%s"%s />' % (
                fnum(self.x), fnum(self.y), fnum(self.w), fnum(self.h), self.fill, op)
        pts = " ".join("%s,%s" % (fnum(px), fnum(py)) for px, py in self.pts)
        return '<polygon points="%s" fill="%s"%s />' % (pts, self.fill, op)


class Svg:
    """A scene's background: width and height in grid units, elements in paint order."""

    def __init__(self, w_units, h_units):
        self.w, self.h = w_units, h_units
        self.els = []

    # --- primitives ---
    def rect(self, x, y, w, h, fill, op=None):
        if w > 0 and h > 0:
            self.els.append(El("rect", fill, op, x, y, w, h))

    def poly(self, pts, fill, op=None):
        self.els.append(El("polygon", fill, op, pts=list(pts)))

    def add(self, els, dx=0, dy=0, recolor=None):
        """Append copies of `els` moved by whole cells (dx, dy in grid units)."""
        for e in els:
            e2 = e.moved(dx, dy) if (dx or dy) else e
            if recolor:
                e2 = e2.recolored(recolor)
            self.els.append(e2)

    def shadow(self, x, y, w, op=0.4):
        """A contact shadow one row high at grid (x, y), `w` wide."""
        self.rect(x, y, w, 1, PALETTE["shadow"], op)

    def to_string(self):
        head = '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" shape-rendering="crispEdges">' % (
            self.w * UNIT, self.h * UNIT, self.w, self.h)
        defs = ["<defs>"]
        for name, col in PATTERNS.items():
            defs.append('<pattern id="%s" width="2" height="1" patternUnits="userSpaceOnUse"><rect width="1" height="1" fill="%s" /></pattern>' % (name, col))
        defs.append("</defs>")
        return "\n".join([head] + defs + [e.svg() for e in self.els] + ["</svg>"]) + "\n"

    def save(self, path):
        Path(path).write_text(self.to_string(), encoding="utf-8")


class Original:
    """The shipped room, parsed into El objects in paint order."""

    def __init__(self, path=ORIGINAL_SVG):
        text = Path(path).read_text(encoding="utf-8")
        self.els = []
        for m in re.finditer(r"<(rect|polygon)\b([^>]*?)/?>", text):
            kind, attrs = m.group(1), dict(re.findall(r'([\w-]+)="([^"]*)"', m.group(2)))
            op = float(attrs["opacity"]) if "opacity" in attrs else None
            if kind == "rect":
                if "x" not in attrs:      # the 1x1 pattern tile inside <defs>
                    continue
                self.els.append(El("rect", attrs["fill"], op, float(attrs["x"]), float(attrs["y"]),
                                   float(attrs["width"]), float(attrs["height"])))
            else:
                pts = [tuple(float(c) for c in p.split(",")) for p in attrs["points"].split()]
                self.els.append(El("polygon", attrs["fill"], op, pts=pts))

    # The file's three <pattern> tiles are `<rect>` too; the catalog's indices count them (it was made by walking every
    # rect and polygon of the file), the parsed list does not.
    SKEW = 3

    def piece(self, first, last, box=None):
        """Elements first..last (paint-order indices of the file's rects and polygons, inclusive), optionally only those
        inside box (x0, y0, x1, y1)."""
        out = []
        for e in self.els[first - self.SKEW:last - self.SKEW + 1]:
            if box:
                b = e.bbox()
                if b[0] < box[0] or b[1] < box[1] or b[2] > box[2] or b[3] > box[3]:
                    continue
            out.append(e)
        return out


def bounds(els):
    bbs = [e.bbox() for e in els]
    return (min(b[0] for b in bbs), min(b[1] for b in bbs), max(b[2] for b in bbs), max(b[3] for b in bbs))
