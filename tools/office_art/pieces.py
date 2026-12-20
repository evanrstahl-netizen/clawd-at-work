"""The catalog of the shipped room's furniture: paint-order index ranges into package/contents/images/office.svg.

The file is flat (the reference draws one piece after the other), so a piece is a run of elements. The ranges were found
by walking the file and checked by rendering each piece alone (`python3 pieces.py preview OUT.png`, needs rsvg-convert).
"""
from svgkit import Original, bounds

RANGES = {
    "door": (57, 97),
    "banner": (98, 117),
    "whiteboard": (118, 154),
    "plant_l": (155, 169),
    "plant_r": (170, 184),
    "bookshelf": (185, 258),
    "clock": (259, 269),
    "bin": (270, 272),
    "desks_only": (273, 303),
    "desks": (270, 303),
    "cabinet": [(304, 313), (320, 321)],
    "crt": [(314, 319), (322, 333)],
    "window": (334, 340),
    "telescope": (341, 350),
    "rug": (351, 479),
    "glass": (480, 520),
    "chairs": (521, 538),
    "easel": (539, 564),
    "table": (565, 582),
    "coffee": (583, 621),
    "cooler": (622, 633),
    "lamp": (634, 656),
    "couch": (657, 683),
    "doormat": (684, 690),
}

_orig = None


def orig():
    global _orig
    if _orig is None:
        _orig = Original()
    return _orig


def piece(name):
    r = RANGES[name]
    runs = r if isinstance(r, list) else [r]
    out = []
    for a, b in runs:
        out += orig().piece(a, b)
    return out


def piece_box(name):
    return bounds(piece(name))


if __name__ == "__main__":
    import subprocess
    import sys
    from svgkit import Svg
    if len(sys.argv) > 1 and sys.argv[1] == "preview":
        out = sys.argv[2]
        s = Svg(230, 110)
        s.rect(0, 0, 230, 110, "#30363e")
        x = 2
        y = 2
        for name in RANGES:
            els = piece(name)
            bx0, by0, bx1, by1 = bounds(els)
            w, h = bx1 - bx0, by1 - by0
            if x + w + 2 > 228:
                x = 2
                y += 40
            s.add(els, x - bx0, y - by0)
            print(name, (bx0, by0, bx1, by1), "->", (x, y))
            x += w + 3
        svg = out + ".svg"
        s.save(svg)
        subprocess.run(["rsvg-convert", "-z", "3", svg, "-o", out], check=True)
