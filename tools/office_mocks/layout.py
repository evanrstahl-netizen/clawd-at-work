"""layout: what a mock office is, as the placement code and the QML harness need it.

A Layout holds the room drawing (an Svg), where the shipped window's sky is painted, the labels, and the *slots*: the places
where a Clawd stands, per station. A slot is (cx, feet, px): the x of the Clawd's middle and the y of its feet in px, and the
sprite pixel size. The sprite's top-left is then (cx - 12 px, feet - 15 px).

Leads use `lead[station]` (the first free slot, the next lead at the station the next one). Subagents use `sub[station]`. When a
station has more Clawds than slots they are squeezed along `span[station]`, so the mock shows the crowding as it would be.
"""
from svgkit import Svg

# the shipped room's places (office.mjs STATIONS: left, top), px 3 in the back row and 4 in the front row
SHIPPED = {
    "think": (88, 184), "read": (240, 184), "write": (376, 184), "bash": (576, 184), "web": (688, 184),
    "meeting": (400, 304), "waiting": (40, 304), "ready": (148, 304), "done": (512, 304), "error": (616, 316), "idle": (720, 284),
}


def slot_from_left_top(left, top, px):
    return (left + 12 * px, top + 15 * px, px)


def shipped_lead_slots(dx=0, dy=0, second_dx=None):
    """The shipped room's lead places (the n-th Clawd at a station steps +80 px in the back row, -100 px in the front row)."""
    out = {}
    for name, (left, top) in SHIPPED.items():
        px = 4 if top > 250 else 3
        step = -100 if top > 250 else 80
        out[name] = [slot_from_left_top(left + n * step + dx, top + dy, px) for n in range(3)]
    return out


class Layout:
    def __init__(self, key, title, w_units, h_units):
        self.key = key
        self.title = title
        self.w = w_units * 4
        self.h = h_units * 4
        self.svg = Svg(w_units, h_units)
        self.windows = []       # (dx, dy) in grid units of the shipped window's sky
        self.labels = []        # dict(x, y, text, ...)
        self.deco = []          # flat rects in px
        self.lead = {}          # station -> [slot, ...]
        self.sub = {}           # station -> [slot, ...]
        self.span = {}          # station -> (x0, x1, feet, px) for squeezing
        self.extra = {}         # anything the notes want (capacities, ...)
        self.remap = {}         # subagent tag -> station, where a layout has a place the plain mapping lacks

    def label(self, x, y, text, **kw):
        d = dict(x=x, y=y, text=text)
        d.update(kw)
        self.labels.append(d)

    def rect_px(self, x, y, w, h, color, opacity=1):
        self.deco.append(dict(x=x, y=y, w=w, h=h, color=color, opacity=opacity))

    def sub_capacity(self):
        return {k: len(v) for k, v in self.sub.items()}


def squeeze(slots, span, n):
    """n positions along span = (x0, x1, feet, px) for a station that is over capacity."""
    x0, x1, feet, px = span
    if n <= 1:
        return [((x0 + x1) // 2, feet, px)]
    step = (x1 - x0) / (n - 1)
    return [(round(x0 + i * step), feet + (7 if i % 2 else 0), px) for i in range(n)]
