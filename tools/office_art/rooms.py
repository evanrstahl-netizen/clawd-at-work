"""rooms: the three office rooms of the office styles (Wide, Two floors, Open plan), built from the shipped room's pieces and
furniture.py's generators. `build_all()` returns one Room each: its SVG, its size, where its windows' openings are (the widget
paints their sky) and where its ceiling lamps hang. build.py writes them to package/contents/images/office-<id>.svg.

Units in the code below are grid units (4 px) unless a name ends in _px. The drawing rules are docs/INTERNALS.md's "The office
drawing": one vanishing point, light from the upper left, lit tops and dark sides, a contact shadow under everything, whole cells.
The shipped room is the base of every room: `shipped_room()` draws its furniture from the pieces of pieces.py (copied out of
package/contents/images/office.svg), and shell() redraws its walls and floor (tests/test_office_art.py checks that the two
together reproduce office.svg pixel for pixel).
"""
from furniture import shell, bookcase, bench, board, console, rug, window_ribbon, SHADOW
from pieces import piece
from svgkit import Svg

# the order the shipped room paints its pieces in (the file is one flat list; see pieces.py)
SHIPPED_ORDER = ["door", "banner", "whiteboard", "plant_l", "plant_r", "bookshelf", "clock", "desks", "cabinet", "crt", "window",
                 "telescope", "rug", "glass", "chairs", "easel", "table", "coffee", "cooler", "lamp", "couch", "doormat"]

# the shipped window's opening, in grid units: the sky is painted over it (skyparts.js), 20 x 22 at (173, 9)
TALL = (173, 9, 20, 22)


class Room:
    """One room: `svg` (an Svg, w x h grid units), `windows` (the openings the widget paints a sky into: dicts kind, x, y, w, h in px)
    and `lamps` (the boxes of the ceiling lamps: dicts x0, x1, y0, y1 in px)."""

    def __init__(self, key, w_units, h_units):
        self.key = key
        self.svg = Svg(w_units, h_units)
        self.w, self.h = w_units * 4, h_units * 4
        self.windows = []
        self.lamps = []

    def shell(self, *args, lamps=(), **kw):
        shell(self.svg, *args, lamps=lamps, **kw)
        y0 = kw.get("y0", 0) * 4
        for xc in lamps:
            # the fixture and its cord: 5 cells (20 px) from the wall's top; a label must keep out of the box with 4 px to spare
            self.lamps.append(dict(x0=(xc - 1) * 4, x1=(xc - 1) * 4 + 12, y0=y0, y1=y0 + 24))

    def tall_window(self, dx=0, dy=0):
        """The shipped window's opening, moved by whole cells (its frame comes with the piece)."""
        x, y, w, h = TALL
        self.windows.append(dict(kind="tall", x=(x + dx) * 4, y=(y + dy) * 4, w=w * 4, h=h * 4))

    def ribbon(self, x, y, w, h):
        """A ribbon window with its frame at x, y, w, h (grid units): the opening is one cell inside it."""
        window_ribbon(self.svg, x, y, w, h)
        self.windows.append(dict(kind="ribbon", x=(x + 1) * 4, y=(y + 1) * 4, w=(w - 2) * 4, h=(h - 2) * 4))


def shipped_room(s, dx=0, dy=0, skip=(), only=None):
    """The shipped room's furniture (not its shell) at an offset of whole cells."""
    for name in SHIPPED_ORDER:
        if name in skip or (only is not None and name not in only):
            continue
        s.add(piece(name), dx, dy)


def pillar(s, x, w, y0=0, y1=46, base=True):
    """A structural pillar standing against the back wall (it hides the seam between two bays' floor lines)."""
    s.rect(x, y0, w, y1 - y0, "#2f353c")
    s.rect(x, y0, 1, y1 - y0, "#3a414b")
    s.rect(x + w - 1, y0, 1, y1 - y0, "#20242a")
    s.rect(x - 1, y1 - 1, w + 2, 2, "#3a414b")
    s.rect(x - 1, y1 + 1, w + 4, 2, SHADOW, 0.4)


def lift_tower(s, x, w, y0, y1, cab_y, loft_y):
    """A glass lift shaft on the building's right side: rails, cables, a cab at cab_y (its top) and a landing door at loft_y."""
    s.rect(x, y0, w, y1 - y0, "#1d2026")
    s.rect(x, y0, w, 6, "#3a414b")
    s.rect(x, y0 + 6, w, 1, "#14171b")
    s.rect(x + 1, y0 + 6, 1, y1 - y0 - 6, "#6b7480")
    s.rect(x + w - 2, y0 + 6, 1, y1 - y0 - 6, "#4a5058")
    s.rect(x + w - 1, y0, 1, y1 - y0, "#14171b")
    # cable to the cab
    s.rect(x + w // 2, y0 + 7, 1, cab_y - y0 - 7, "#8a939d")
    # the cab: body, lit top edge, doors, a call light, contact shadow
    cw = w - 4
    cx = x + 2
    s.rect(cx, cab_y, cw, 16, "#59626d")
    s.rect(cx, cab_y, cw, 1, "#8a939d")
    s.rect(cx + 1, cab_y + 2, cw - 2, 13, "#2a2f36")
    s.rect(cx + 1, cab_y + 14, cw - 2, 2, "#4a5058")
    s.rect(cx + 2, cab_y + 1, cw - 4, 1, "#27ae60")
    s.rect(cx, cab_y + 16, cw + 1, 1, SHADOW, 0.5)
    # the landing at the loft: a doorway in the shaft's wall, with a floor lamp over it
    s.rect(x + 2, loft_y, w - 4, 16, "#0f1215")
    s.rect(x + 2, loft_y, w - 4, 1, "#8a939d")
    s.rect(x + 2, loft_y + 1, 1, 15, "#6b7480")
    s.rect(x + 2 + (w - 4) // 2 - 1, loft_y - 3, 3, 2, "#27ae60")
    # up / down marks
    s.rect(x + w // 2 - 1, loft_y + 20, 3, 1, "#8a939d")
    s.rect(x + w // 2, loft_y + 19, 1, 1, "#8a939d")
    s.rect(x + w // 2 - 1, loft_y + 24, 3, 1, "#8a939d")
    s.rect(x + w // 2, loft_y + 25, 1, 1, "#8a939d")



def build_wide():
    """Wide: the shipped room (820 px) plus a 460 px wing, one floor, 1280 x 400."""
    r = Room("wide", 320, 100)
    s = r.svg
    # --- bay 1: the shipped room, unchanged (its right wall is the partition) ---
    r.shell(0, 205, 102.5, lamps=(53, 89, 139, 169))
    shipped_room(s)
    r.tall_window()
    # --- bay 2: the wing, 205..320 ---
    r.shell(205, 320, 262.5, side_l=False, side_r=True, lamps=(220, 258, 300))
    pillar(s, 205, 4)
    # wall row (base line y = 52): window, two bookcases, a terminal console, a plant
    r.ribbon(210, 14, 17, 14)
    bookcase(s, 229, 52, 18, 30, 3, seed=1)
    bookcase(s, 249, 52, 18, 30, 3, seed=7)
    console(s, 269, 52, 28, 3, mon_w=7, mon_h=6)
    s.add(piece("plant_r"), 299 - 196, 0)
    # bullpen: two benches with laptops (the writers), a floor easel for thinking
    bench(s, 240, 74, 46, 4)
    bench(s, 240, 95, 46, 4)
    s.add(piece("easel"), 288 - 107, 84 - 85)
    return r


def build_floors():
    """Two floors: the shipped room on the ground floor (leads), a 272 px loft above it (subagents), a lift tower on the right.
    872 x 672."""
    r = Room("floors", 218, 168)
    s = r.svg
    GY = 68                     # the ground floor starts here (units); its y positions are the shipped room's + 68
    # --- the loft: 205 x 65 units, wall 24, floor 41 (the benches stand at the back, a second row of writers in front of them) ---
    r.shell(0, 205, 102.5, y0=0, wall_h=24, floor_h=41, lamps=(44, 100, 150))
    s.rect(0, 0, 205, 1, "#1a1d22")
    r.ribbon(14, 5, 30, 11)
    for i in range(3):
        bookcase(s, 50 + 24 * i, 30, 22, 20, 2, seed=3 * i)
    board(s, 124, 6, 18, 12)
    console(s, 150, 30, 40, 4, mon_w=7, mon_h=6)
    for xb in (12, 56, 100, 144):
        bench(s, xb, 52, 40, 4)
    # the floor slab between the storeys (its front edge), with a shadow on the ground floor's wall
    s.rect(0, 64, 205, 1, "#14171b", 0.5)
    s.rect(0, 65, 205, 1, "#6b7480")
    s.rect(0, 66, 205, 1, "#4a5058")
    s.rect(0, 67, 205, 1, "#2f353c")
    # --- the ground floor: the shipped room ---
    r.shell(0, 205, 102.5, y0=GY, lamps=(53, 89, 139, 169))
    shipped_room(s, 0, GY)
    s.rect(0, GY, 205, 3, SHADOW, 0.3)
    r.tall_window(0, GY)
    # --- the lift ---
    lift_tower(s, 205, 13, 0, 168, GY + 74, 36)
    return r


def build_open():
    """Open plan: a deeper floor (three depth rows), stations enlarged into zones. 1040 x 560."""
    r = Room("open", 260, 140)
    s = r.svg
    r.shell(0, 260, 130, floor_h=94, lamps=(20, 62, 139, 217, 244))
    # --- the wall: door, whiteboard, library (two shelves), terminals (three), window ---
    s.add(piece("door"))
    s.add(piece("plant_l"))
    s.add(piece("whiteboard"), 8, 0)
    s.add(piece("bookshelf"), 11, 0)
    s.add(piece("bookshelf"), 49, 0)
    s.add(piece("cabinet"), 5, 0)
    for dx in (4, 28, 52):
        s.add(piece("crt"), dx, 0)
    s.add(piece("window"), 54, 0)
    s.add(piece("telescope"), 54, 0)
    s.add(piece("banner"), 55, 0)
    s.add(piece("plant_r"), 55, 0)
    r.tall_window(54, 0)
    # --- floor: the reading rug (library), a console mat (terminals), the doormat, the meeting room ---
    rug(s, 62, 68, 140, 84, 63, 142, base="#3b2f26", outer="#5a4a3c", inner="#4a3a2e")
    for x in (147, 171, 195):       # a standing pad in front of each terminal
        rug(s, 64, x, x + 22, 76, x - 1, x + 23, base="#2f353c", outer="#4a5058", inner="#3b424b", fringe=False)
    s.add(piece("doormat"), 0, -6)         # the lobby: the mat is up by the door, where the leads that need you stand
    for name in ("rug", "glass", "chairs", "easel", "table"):
        s.add(piece(name), -48, 40)
    # --- the desk island (writing) ---
    s.add(piece("desks_only"), -6, 56)
    s.add(piece("desks_only"), 42, 56)
    # --- coffee, water, lamp, couch ---
    s.add(piece("coffee"), 52, 56)
    s.add(piece("cooler"), 52, 56)
    s.add(piece("lamp"), 50, 46)
    s.add(piece("couch"), 50, 46)
    return r


BUILDERS = {"open": build_open, "wide": build_wide, "floors": build_floors}


def build_all():
    """{id: Room} for the three rooms, in the order of BUILDERS."""
    return {k: b() for k, b in BUILDERS.items()}
