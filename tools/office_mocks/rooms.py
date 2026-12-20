"""rooms: the three mock offices (A wide, B two floors, C open plan) built from the shipped room's pieces and furniture.py.

Each build_X() returns a Layout (layout.py): the room's SVG, the labels and the slots where Clawds stand.
Units in the code below are grid units (4 px) unless a name ends in _px.
"""
from furniture import (shell, bookcase, desk, bench, board, console, crt, rug, mirror, bake_sky, window_ribbon, mat, lamp, books,
                       SHADOW)
from layout import Layout, shipped_lead_slots, slot_from_left_top
from pieces import piece, RANGES
from svgkit import El

# the order the shipped room paints its pieces in (the file is one flat list; see pieces.py)
SHIPPED_ORDER = ["door", "banner", "whiteboard", "plant_l", "plant_r", "bookshelf", "clock", "desks", "cabinet", "crt", "window",
                 "telescope", "rug", "glass", "chairs", "easel", "table", "coffee", "cooler", "lamp", "couch", "doormat"]

STATION_LABELS = [  # Office.qml's stationLabels
    (64, 6, "Whiteboard · thinking"), (226, 6, "Bookshelf · reading"), (376, 6, "Desks · writing"), (572, 6, "Terminal · shell"),
    (692, 6, "Window · web"), (16, 384, "Door · needs you"), (244, 384, "Meeting room · the lead briefs its subagents"),
    (516, 384, "Coffee · finished"), (728, 384, "Couch · idle"),
]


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


def build_A():
    """A. Wide: the shipped room (820 px) plus a 460 px wing, one floor, 1280 x 400."""
    L = Layout("A", "Wide", 320, 100)
    s = L.svg
    # --- bay 1: the shipped room, unchanged (its right wall is the partition) ---
    shell(s, 0, 205, 102.5, lamps=(53, 89, 139, 169))
    shipped_room(s)
    L.windows.append((0, 0))
    # --- bay 2: the wing, 205..320 ---
    shell(s, 205, 320, 262.5, side_l=False, side_r=True, lamps=(220, 258, 300))
    pillar(s, 205, 4)
    # wall row (base line y = 52): window, two bookcases, a terminal console, a plant
    window_ribbon(s, 210, 14, 17, 14)
    bookcase(s, 229, 52, 18, 30, 3, seed=1)
    bookcase(s, 249, 52, 18, 30, 3, seed=7)
    console(s, 269, 52, 28, 3, mon_w=7, mon_h=6)
    s.add(piece("plant_r"), 299 - 196, 0)
    # bullpen: two benches with laptops (the writers), a floor easel for thinking
    bench(s, 240, 74, 46, 4)
    bench(s, 240, 95, 46, 4)
    s.add(piece("easel"), 288 - 107, 84 - 85)
    # --- labels (px) ---
    for x, y, t in STATION_LABELS:
        L.label(x, y, t)
    L.label(842, 6, "Web")
    L.label(894, 6, "Library · reading")
    L.label(1046, 6, "Terminals · shell")
    L.label(846, 258, "Bullpen · writing")
    # --- slots ---
    L.lead = shipped_lead_slots()
    sub_row1 = 204
    L.sub = {
        "web": [(858, sub_row1, 2), (896, sub_row1, 2)],
        "read": [(934, sub_row1, 2), (972, sub_row1, 2), (1014, sub_row1, 2), (1052, sub_row1, 2)],
        "bash": [(1096, sub_row1, 2), (1134, sub_row1, 2), (1172, sub_row1, 2)],
        "write": [(983, 290, 2), (1027, 290, 2), (1071, 290, 2), (1115, 290, 2), (983, 380, 2), (1027, 380, 2), (1071, 380, 2), (1115, 380, 2)],
        "think": [(1170, 340, 2), (1212, 340, 2)],
        "meeting": [(276, 366, 2), (326, 366, 2), (376, 366, 2), (226, 366, 2)],
        "waiting": [(172, 366, 2), (212, 366, 2), (252, 366, 2)],
    }
    L.span = {
        "web": (850, 904, sub_row1, 2), "read": (926, 1060, sub_row1, 2), "bash": (1090, 1180, sub_row1, 2),
        "write": (975, 1125, 290, 2), "think": (1160, 1220, 340, 2), "meeting": (226, 376, 366, 2), "waiting": (172, 300, 366, 2),
    }
    return L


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


def build_B():
    """B. Two floors: the shipped room on the ground floor (leads), a 240 px loft above it (subagents), a lift tower on the right.
    872 x 640."""
    L = Layout("B", "Two floors", 218, 160)
    s = L.svg
    GY = 60                     # the ground floor starts here (units); its y positions are the shipped room's + 60
    # --- the loft: 205 x 57 units, wall 24, floor 33 ---
    shell(s, 0, 205, 102.5, y0=0, wall_h=24, floor_h=33, lamps=(44, 100, 150))
    s.rect(0, 0, 205, 1, "#1a1d22")
    window_ribbon(s, 14, 5, 30, 11)
    for i in range(3):
        bookcase(s, 50 + 24 * i, 30, 22, 20, 2, seed=3 * i)
    board(s, 124, 6, 18, 12)
    console(s, 150, 30, 40, 4, mon_w=7, mon_h=6)
    for xb in (12, 56, 100, 144):
        bench(s, xb, 52, 40, 4)
    # the floor slab between the storeys (its front edge), with a shadow on the ground floor's wall
    s.rect(0, 56, 205, 1, "#14171b", 0.5)
    s.rect(0, 57, 205, 1, "#6b7480")
    s.rect(0, 58, 205, 1, "#4a5058")
    s.rect(0, 59, 205, 1, "#2f353c")
    # --- the ground floor: the shipped room ---
    shell(s, 0, 205, 102.5, y0=GY, lamps=(53, 89, 139, 169))
    shipped_room(s, 0, GY)
    s.rect(0, GY, 205, 3, SHADOW, 0.3)
    L.windows.append((0, GY))
    # --- the lift ---
    lift_tower(s, 205, 13, 0, 160, GY + 74, 36)
    # --- labels ---
    for x, y, t in STATION_LABELS:
        L.label(x, y + GY * 4, t)
    L.label(60, 6 + 0, "Window · web", color="#c8ced4")
    L.label(228, 6, "Library · reading")
    L.label(484, 6, "Board · thinking")
    L.label(612, 6, "Terminals · shell")
    L.label(16, 229, "Loft · the subagents' floor · Bullpen desks · writing", bold=True, color="#c8ced4")
    L.label(838, 6, "Lift", color="#c8ced4")
    # --- slots ---
    L.lead = shipped_lead_slots(0, GY * 4)
    r1 = 116
    L.sub = {
        "web": [(76, r1, 2), (116, r1, 2), (156, r1, 2)],
        "read": [(224, r1, 2), (264, r1, 2), (320, r1, 2), (360, r1, 2), (416, r1, 2), (456, r1, 2)],
        "think": [(520, r1, 2), (560, r1, 2)],
        "bash": [(620, r1, 2), (660, r1, 2), (700, r1, 2), (740, r1, 2)],
        "write": [(4 * xb + 20 + 40 * i, 206, 2) for xb in (12, 56, 100, 144) for i in range(4)],
        "meeting": [(276, 366 + GY * 4, 2), (326, 366 + GY * 4, 2), (376, 366 + GY * 4, 2), (226, 366 + GY * 4, 2)],
        "waiting": [(172, 366 + GY * 4, 2), (212, 366 + GY * 4, 2), (252, 366 + GY * 4, 2)],
        "lift": [(844, 4 * (GY + 74) + 62, 2)],
    }
    L.span = {
        "web": (60, 170, r1, 2), "read": (216, 464, r1, 2), "think": (510, 570, r1, 2), "bash": (612, 750, r1, 2),
        "write": (60, 740, 206, 2), "meeting": (226, 376, 366 + GY * 4, 2), "waiting": (172, 300, 366 + GY * 4, 2),
    }
    L.remap = {"b3": "lift"}
    return L


def build_C():
    """C. Big open plan: a deeper floor (three depth rows), stations enlarged into zones. 1040 x 560."""
    L = Layout("C", "Open plan", 260, 140)
    s = L.svg
    shell(s, 0, 260, 130, floor_h=94, lamps=(20, 62, 139, 217, 242))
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
    L.windows.append((54, 0))
    # --- floor: the reading rug (library), a console mat (terminals), the doormat, the meeting room ---
    rug(s, 62, 68, 140, 84, 63, 142, base="#3b2f26", outer="#5a4a3c", inner="#4a3a2e")
    for x in (147, 171, 195):       # a standing pad in front of each terminal
        rug(s, 64, x, x + 22, 76, x - 1, x + 23, base="#2f353c", outer="#4a5058", inner="#3b424b", fringe=False)
    s.add(piece("doormat"))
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
    # --- labels ---
    L.label(96, 6, "Whiteboard · thinking")
    L.label(264, 6, "Library corner · reading")
    L.label(572, 6, "Terminal row · shell")
    L.label(884, 6, "Window · web")
    L.label(8, 262, "Door · needs you")
    L.label(340, 480, "Desk island · writing")
    L.label(72, 546, "Meeting room · the lead briefs its subagents")
    L.label(724, 546, "Coffee · finished")
    L.label(912, 546, "Couch · idle")
    # --- slots ---
    R1, R2 = 228, 308
    L.lead = {
        "think": [(130, R1, 3), (214, R1, 3), (190, R2, 3)],
        "read": [(300, R1, 3), (384, R1, 3), (340, R2, 3)],
        "bash": [(620, R1, 3), (704, R1, 3), (660, R2, 3)],
        "web": [(904, R1, 3), (940, R2, 3), (900, R2, 3)],
        "write": [(376, 452, 4), (480, 452, 4), (580, 452, 4)],
        "meeting": [(256, 524, 4)],
        "waiting": [(88, 364, 4), (188, 364, 4)],
        "ready": [(500, 524, 4), (600, 524, 4)],
        "done": [(760, 524, 4), (860, 524, 4)],
        "error": [(560, 530, 4)],
        "idle": [(952, 528, 4)],
    }
    L.sub = {
        "think": [(190, R1, 2), (226, R1, 2), (152, R2, 2), (192, R2, 2), (232, R2, 2)],
        "read": [(372, R1, 2), (412, R1, 2), (452, R1, 2), (492, R1, 2), (532, R1, 2),
                 (400, R2, 2), (440, R2, 2), (480, R2, 2), (520, R2, 2), (360, R2, 2)],
        "bash": [(700, R1, 2), (740, R1, 2), (780, R1, 2), (820, R1, 2),
                 (700, R2, 2), (740, R2, 2), (780, R2, 2), (820, R2, 2), (860, R2, 2)],
        "web": [(976, R1, 2), (930, R2, 2), (970, R2, 2)],
        "write": [(470, 452, 3), (528, 452, 3), (586, 452, 3), (644, 452, 3), (700, 452, 3)],
        "meeting": [(84, 526, 3), (140, 526, 3), (196, 526, 3), (36, 526, 3)],
        "waiting": [(176, 364, 3), (236, 364, 3), (296, 364, 3)],
    }
    L.span = {
        "think": (150, 236, R1, 2), "read": (360, 540, R1, 2), "bash": (700, 830, R1, 2), "web": (960, 990, R1, 2),
        "write": (470, 700, 452, 3), "meeting": (36, 196, 526, 3), "waiting": (176, 296, 364, 3),
    }
    return L


BUILDERS = {"A": build_A, "B": build_B, "C": build_C}
