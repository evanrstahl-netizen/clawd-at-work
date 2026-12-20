"""furniture: generators for the mock offices, in the shipped room's drawing conventions (docs/INTERNALS.md, "The office drawing").

All coordinates are grid units (1 unit = 4 px) and everything is a whole-cell rect, apart from the room's own planes (floor lines,
side walls, lamp cones). Light comes from the upper left: tops are the lightest tone, faces towards the light a little darker,
fronts the middle tone, faces away (right side of something left of the vanishing point) the darkest. Every piece stands on a
contact shadow (#14171b, 30-50 %), one or two rows high, a little wider than the piece and shifted to the right.

The tones are the ones the shipped room uses (read off package/contents/images/office.svg).
"""
from svgkit import El, PALETTE

SHADOW = PALETTE["shadow"]
BOOKS = ["#7a5da8", "#4f7a4a", "#c9a24a", "#3a6a8c", "#a85d5d", "#D97757", "#8a939d"]


# ---------------------------------------------------------------------------------------------------------------------
# the room shell
# ---------------------------------------------------------------------------------------------------------------------

# Floor bands, from the back wall to the viewer: (height, fill). The shipped room has the first four (54 units); the deeper mocks add two
# lighter ones. The dither row on the last row of a band uses the next band's colour, as the shipped room does.
BAND_TABLE = [(6, "#20242a"), (10, "#252a30"), (14, "#2a3037"), (24, "#30363e"), (18, "#363d46"), (22, "#3b434d")]
PATTERN_OF = {"#252a30": "ofd0", "#2a3037": "ofd1", "#30363e": "ofd2", "#363d46": "ofd3", "#3b434d": "ofd4"}


def floor_bands(depth):
    """Band heights for a floor `depth` units deep: the shipped 6/10/14/24 split (scaled when the floor is shallower), then the deeper bands."""
    full = [b for b in BAND_TABLE]
    if depth >= 54:
        out, left = [], depth
        for h, fill in full:
            take = min(h, left)
            out.append((take, fill))
            left -= take
            if left <= 0:
                break
        if left > 0:
            out[-1] = (out[-1][0] + left, out[-1][1])
        return out
    scale = depth / 54.0
    out, acc = [], 0
    for h, fill in full[:4]:
        hh = max(2, round(h * scale))
        out.append((hh, fill))
        acc += hh
    out[-1] = (out[-1][0] + (depth - acc), out[-1][1])
    return out


def clip_poly(pts, xmin, xmax):
    """Sutherland-Hodgman clip of a polygon against x >= xmin and x <= xmax."""
    def clip(points, inside, cut):
        out = []
        for i in range(len(points)):
            a, b = points[i], points[(i + 1) % len(points)]
            ia, ib = inside(a), inside(b)
            if ia:
                out.append(a)
            if ia != ib:
                out.append(cut(a, b))
        return out
    pts = clip(pts, lambda p: p[0] >= xmin, lambda a, b: (xmin, a[1] + (b[1] - a[1]) * (xmin - a[0]) / (b[0] - a[0])))
    if not pts:
        return []
    pts = clip(pts, lambda p: p[0] <= xmax, lambda a, b: (xmax, a[1] + (b[1] - a[1]) * (xmax - a[0]) / (b[0] - a[0])))
    return pts


def lamp(s, xc, y0=0, y_cone_end=46):
    """A ceiling lamp over x = xc: cone, cord, fixture (the shipped lamps)."""
    s.poly([(xc - 1, y0 + 5), (xc + 2, y0 + 5), (xc + 11, y_cone_end), (xc - 10, y_cone_end)], "#ffe08a", 0.05)
    s.rect(xc, y0, 1, 3, "#6b7480")
    s.rect(xc - 1, y0 + 3, 3, 2, "#ffe08a")


def shell(s, x0, x1, vp, y0=0, wall_h=46, floor_h=54, side_l=True, side_r=True, lamps=(), wall="#2b3038", lines=True, sw=10):
    """One room bay between x0 and x1 (the shipped room is shell(s, 0, 205, 102.5)): back wall with its wainscot starting at y0,
    floor bands and perspective lines to the vanishing point vp, side walls `sw` wide, baseboard and ceiling lamps."""
    w = x1 - x0
    yf = y0 + wall_h               # where the floor starts
    ye = yf + floor_h              # the front edge of the floor
    s.rect(x0, y0, w, wall_h, wall)
    ix0 = x0 + (sw if side_l else 0)
    ix1 = x1 - (sw if side_r else 0)
    wain = 12 if wall_h >= 40 else 8
    s.rect(ix0, yf - wain, ix1 - ix0, wain, "#242930")
    s.rect(ix0, yf - wain - 1, ix1 - ix0, 1, "#3a414b")
    x = ix0 + 4
    while x < ix1 - 1:
        s.rect(x, yf - wain + 2, 1, wain - 4, "#20242a")
        x += 12
    # floor bands
    y = yf
    bands = floor_bands(floor_h)
    for i, (h, fill) in enumerate(bands):
        s.rect(x0, y, w, h, fill)
        y += h
    y = yf
    for i, (h, fill) in enumerate(bands):
        y += h
        if i + 1 < len(bands):
            s.rect(x0, y - 1, w, 1, "url(#%s)" % PATTERN_OF[bands[i + 1][1]])
    # perspective lines
    if lines:
        fac = 1 + 0.3243 * (floor_h / 54.0)
        cv = vp - 2.46          # the lines of the shipped room converge a little left of its middle
        k = int((x0 - vp) // 18.5) - 2
        while True:
            xb = vp + 18.5 * k
            k += 1
            if xb > x1 + 2:
                break
            xe = cv + (xb - cv) * fac
            quad = [(xb, yf), (xb + 0.6, yf), (xe, ye), (xe - 0.8, ye)]
            c = clip_poly(quad, x0, x1)
            if len(c) >= 3:
                s.poly([(round(px, 1), round(py, 1)) for px, py in c], "#1b1f24", 0.7)
    if side_l:
        s.poly([(x0, y0), (x0 + sw, y0), (x0 + sw, yf), (x0, yf + 12)], "#22262d")
        s.rect(x0 + sw, y0, 1, wall_h, "#1a1d22")
    if side_r:
        s.poly([(x1, y0), (x1 - sw, y0), (x1 - sw, yf), (x1, yf + 12)], "#22262d")
        s.rect(x1 - sw - 1, y0, 1, wall_h, "#1a1d22")
    s.rect(ix0 + 1, yf - 2, ix1 - ix0 - 2, 2, "#3a414b")
    for xc in lamps:
        lamp(s, xc, y0, yf)


# ---------------------------------------------------------------------------------------------------------------------
# furniture
# ---------------------------------------------------------------------------------------------------------------------

def books(s, x0, x1, yb, h, seed=0):
    """A run of books standing on y = yb (their bottom), between x0 and x1."""
    x = x0
    i = seed
    while x + 2 <= x1:
        w = 2 if (i % 3) else 3
        if x + w > x1:
            break
        s.rect(x, yb - h, w, h, BOOKS[i % len(BOOKS)])
        s.rect(x, yb - h + 1, w, 1, "#fcfcfc", 0.25)
        x += w + (1 if i % 4 == 2 else 0)
        i += 1


def bookcase(s, x, yb, w, h, rows, seed=0, side="right"):
    """A bookcase like the shipped one: frame #4a3a2e with a lit top, compartments #241c16, books on each shelf.
    x, w: left edge and width of the front; yb: floor line (bottom of the contact shadow); h: height of the front."""
    top = yb - 2 - h
    s.rect(x - 1, yb - 2, w + 5, 2, SHADOW, 0.5)
    for i in range(3):
        if side == "right":
            s.rect(x + w + i, top + i, 1, h, "#2e241d")
        else:
            s.rect(x - 1 - i, top + i, 1, h, "#3b2f26")
    s.rect(x, top, w, h, "#4a3a2e")
    s.rect(x, top - 1, w, 1, "#6b5443")
    ch = (h - 4 - (rows - 1) * 2) // rows
    y = top + 2
    for r in range(rows):
        s.rect(x + 2, y, w - 4, ch, "#241c16")
        books(s, x + 2, x + w - 2, y + ch, max(3, ch - 3), seed + r * 3)
        y += ch + 2


def desk(s, x, yb, w, monitors=1, drawer=True, kind="monitor"):
    """A small desk, like the shipped one at about 2/3 size: x..x+w, floor line yb (the contact shadow is the two rows above it).
    On top: `monitors` screens (kind "monitor", 20 units tall in all) or laptops (kind "laptop", 18 units)."""
    s.rect(x - 1, yb - 2, w + 4, 2, SHADOW, 0.5)
    s.rect(x + 1, yb - 5, 2, 3, "#3b2f26")
    s.rect(x + w - 3, yb - 5, 2, 3, "#3b2f26")
    s.rect(x, yb - 8, w, 3, "#5a4a3c")
    s.rect(x, yb - 5, w, 1, "#4a3a2e")
    s.rect(x + 2, yb - 11, w - 4, 1, "#7a6552")
    s.rect(x + 1, yb - 10, w - 2, 2, "#7a6552")
    s.rect(x, yb - 9, w, 1, "#8f7961")
    if drawer and w >= 14:
        s.rect(x + w // 2 - 2, yb - 7, 4, 2, "#4a3a2e")
        s.rect(x + w // 2 - 1, yb - 6, 2, 1, "#c9a24a")
    n = monitors
    pitch = (w - 2) / n if n else 0
    for i in range(n):
        if kind == "monitor":
            mx = int(x + 1 + i * pitch + (pitch - 8) / 2)
            s.rect(mx, yb - 20, 8, 8, "#6b7480")
            s.rect(mx + 1, yb - 19, 6, 6, "#0f2a3a")
            s.rect(mx + 2, yb - 18, 3, 1, "#5aa9e6")
            s.rect(mx + 2, yb - 16, 4, 1, "#D97757")
            s.rect(mx + 2, yb - 14, 2, 1, "#4f9a4a")
            s.rect(mx + 3, yb - 12, 2, 1, "#6b7480")
            s.rect(mx + 1, yb - 11, 6, 1, "#c8ced4")
        else:
            mx = int(x + 1 + i * pitch + (pitch - 8) / 2)
            s.rect(mx, yb - 18, 8, 6, "#6b7480")
            s.rect(mx + 1, yb - 17, 6, 4, "#0f2a3a")
            s.rect(mx + 2, yb - 16, 3, 1, "#5aa9e6")
            s.rect(mx + 2, yb - 14, 4, 1, "#D97757")
            s.rect(mx - 1, yb - 12, 10, 1, "#c8ced4")


def bench(s, x, yb, w, n, kind="laptop"):
    """A long writing bench (a wide desk with `n` work places along it)."""
    desk(s, x, yb, w, monitors=n, drawer=False, kind=kind)
    for i in range(1, n):
        px = int(x + i * (w / n)) - 1
        s.rect(px, yb - 7, 3, 2, "#4a3a2e")
        s.rect(px + 1, yb - 6, 1, 1, "#c9a24a")


def board(s, x, y, w, h):
    """A small wall whiteboard: grey frame with a lit top-left edge, white face with a few lines, a tray."""
    s.rect(x + 1, y + h, w, 1, SHADOW, 0.4)
    s.rect(x, y, w, h, "#8a939d")
    s.rect(x, y, w, 1, "#c8ced4")
    s.rect(x, y, 1, h, "#c8ced4")
    s.rect(x + w - 1, y, 1, h, "#6b7480")
    s.rect(x + 1, y + 1, w - 2, h - 2, "#eef1f4")
    s.rect(x + 3, y + 3, w - 8, 1, "#D97757")
    s.rect(x + 3, y + 5, w - 6, 1, "#3a6a8c")
    s.rect(x + 3, y + 7, w - 10, 1, "#3a6a8c")
    s.rect(x + w - 4, y + 2, 2, 2, "#ffe08a")
    s.rect(x + 1, y + h, w - 2, 1, "#c8ced4")


def crt(s, x, yb, w=12, h=10, tower=True, tower_h=8):
    """A terminal: a CRT (green text) on a small tower, like the shipped one at about 60 %."""
    s.rect(x - 1, yb - 2, w + 5, 2, SHADOW, 0.5)
    tw = w - 3
    if tower:
        ty = yb - 2 - tower_h
        s.rect(x + 1, ty, tw, tower_h, "#3b424b")
        s.rect(x + 1, ty - 1, tw, 1, "#59626d")
        s.rect(x + 1, ty, 1, tower_h, "#4a5058")
        s.rect(x + tw, ty, 1, tower_h, "#2f353c")
        s.rect(x + 2, ty + 3, 1, 1, "#27ae60")
        s.rect(x + 4, ty + 3, 1, 1, "#f67400")
        s.rect(x + 2, ty + 5, tw - 3, 1, "#2a2f36")
        my = ty - 1 - h
    else:
        my = yb - 2 - h
    s.rect(x, my, w, h, "#8a939d")
    s.rect(x, my, w, 1, "#c8ced4")
    s.rect(x + 1, my + 1, w - 2, h - 3, "#06140c")
    s.rect(x + 2, my + 2, 2, 1, "#27ae60")
    s.rect(x + 5, my + 2, w - 8, 1, "#27ae60")
    s.rect(x + 2, my + 4, w - 6, 1, "#27ae60")
    s.rect(x + 2, my + 6, 3, 1, "#27ae60")
    s.rect(x + 6, my + 6, 2, 1, "#7dff9a")


def console(s, x, yb, w, n, mon_w=9, mon_h=7):
    """A terminal console: a low dark cabinet with `n` small CRT screens on it (a terminal bank), like a server desk."""
    s.rect(x - 1, yb - 2, w + 4, 2, SHADOW, 0.5)
    s.rect(x, yb - 12, w, 10, "#3b424b")
    s.rect(x, yb - 12, w, 1, "#59626d")
    s.rect(x, yb - 12, 1, 10, "#4a5058")
    s.rect(x + w - 1, yb - 12, 1, 10, "#2f353c")
    for i in range(n):
        cx = int(x + 2 + i * (w - 4) / n)
        # rack face: led + slot
        s.rect(cx + 1, yb - 9, 1, 1, "#27ae60")
        s.rect(cx + 3, yb - 9, 1, 1, "#f67400")
        s.rect(cx + 1, yb - 6, int((w - 4) / n) - 3, 1, "#2a2f36")
    pitch = (w - 2) / n
    for i in range(n):
        mx = int(x + 1 + i * pitch + (pitch - mon_w) / 2)
        my = yb - 13 - mon_h
        s.rect(mx, my, mon_w, mon_h, "#8a939d")
        s.rect(mx, my, mon_w, 1, "#c8ced4")
        s.rect(mx + 1, my + 1, mon_w - 2, mon_h - 2, "#06140c")
        s.rect(mx + 2, my + 2, 3, 1, "#27ae60")
        s.rect(mx + 2, my + 4, mon_w - 5, 1, "#27ae60")
        s.rect(mx + 3, my + mon_h, 3, 1, "#6b7480")


def rug(s, yt, xl_t, xr_t, yb, xl_b, xr_b, base="#3b3350", outer="#5a4d72", inner="#4a3f5e", fringe=True):
    """A rug lying on the floor in perspective: edges follow the floor's lines (stairs of one-cell steps), a rim ring,
    a row of thickness and a fringe, like the shipped meeting-room rug."""
    h = yb - yt
    def edge(y, which):
        t = (y - yt) / float(h)
        return (round(xl_t + (xl_b - xl_t) * t), round(xr_t + (xr_b - xr_t) * t))
    # runs of constant (l, r) to keep the rect count small
    y = yt
    while y < yb:
        l, r = edge(y, 0)
        y2 = y + 1
        while y2 < yb and edge(y2, 0) == (l, r):
            y2 += 1
        s.rect(l, y, r - l, y2 - y, base)
        y = y2
    # outer rim: left and right edge cells, and the top row
    for y in range(yt, yb):
        l, r = edge(y, 0)
        s.rect(l, y, 1, 1, outer)
        s.rect(r - 1, y, 1, 1, outer)
    l, r = edge(yt, 0)
    s.rect(l, yt, r - l, 1, outer)
    l, r = edge(yb - 1, 0)
    s.rect(l, yb - 1, r - l, 1, outer)
    # inner ring
    for y in range(yt + 2, yb - 2):
        l, r = edge(y, 0)
        s.rect(l + 2, y, 1, 1, inner)
        s.rect(r - 3, y, 1, 1, inner)
    l, r = edge(yt + 2, 0)
    s.rect(l + 2, yt + 2, r - l - 4, 1, inner)
    l, r = edge(yb - 3, 0)
    s.rect(l + 2, yb - 3, r - l - 4, 1, inner)
    l, r = edge(yb - 1, 0)
    s.rect(l, yb, r - l, 1, "#241e33")
    if fringe:
        for x in range(l + 1, r - 1, 2):
            s.rect(x, yb + 1, 1, 1, "#8a7ba6")
    s.rect(l + 1, yb + 2, r - l + 2, 1, SHADOW, 0.3)


def mirror(els, axis_x):
    """The elements flipped left-right about x = axis_x (a right-wall copy of a left-wall piece)."""
    out = []
    for e in els:
        if e.kind == "rect":
            out.append(El("rect", e.fill, e.op, 2 * axis_x - (e.x + e.w), e.y, e.w, e.h))
        else:
            out.append(El("polygon", e.fill, e.op, pts=[(2 * axis_x - px, py) for px, py in e.pts]))
    return out


def bake_sky(s, x, y, w, h):
    """A daytime sky painted into the SVG (for windows that are not the shipped one): two bands, clouds, the sun, a skyline."""
    s.rect(x, y, w, h, "#5aa9e6")
    s.rect(x, y + h // 2, w, h - h // 2, "#a8d8f8")
    s.rect(x + 2, y + 2, 6, 2, "#fcfcfc", 0.9)
    s.rect(x + 4, y + 1, 3, 1, "#fcfcfc", 0.9)
    s.rect(x + w - 6, y + 1, 4, 4, "#ffe08a")
    bx = x
    i = 0
    hs = [5, 8, 4, 6, 7, 4]
    ws = [4, 3, 5, 4, 3, 5]
    while bx < x + w:
        bw = min(ws[i % 6], x + w - bx)
        s.rect(bx, y + h - hs[i % 6] * h // 12 - 1, bw, hs[i % 6] * h // 12 + 1, "#5f7896")
        bx += bw + 1
        i += 1


def window_ribbon(s, x, y, w, h):
    """A wide low window (a ribbon of sky with mullions every 14 units) in the shipped window's frame tones."""
    s.rect(x, y, w, h, "#8a939d")
    s.rect(x, y, w, 1, "#c8ced4")
    bake_sky(s, x + 1, y + 1, w - 2, h - 2)
    mx = x + 14
    while mx < x + w - 2:
        s.rect(mx, y + 1, 1, h - 2, "#8a939d")
        mx += 14
    s.rect(x - 1, y + h, w + 2, 1, "#c8ced4")
    s.rect(x - 1, y + h + 1, w + 2, 1, "#6b7480")
    s.rect(x, y + h + 2, w + 3, 1, SHADOW, 0.4)


def mat(s, x, y, w, h, fill="#3a2f26", edge="#5a4a3c"):
    """A flat doormat-like pad on the floor with a lit edge and a contact shadow (zone floor marker)."""
    s.rect(x, y, w, h, fill)
    s.rect(x, y, w, 1, edge)
    s.rect(x, y + h - 1, w, 1, "#2a2019")
    s.rect(x + 1, y + h, w, 1, SHADOW, 0.35)
