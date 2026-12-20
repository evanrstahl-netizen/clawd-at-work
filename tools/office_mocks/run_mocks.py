#!/usr/bin/env python3
"""run_mocks.py: renders the office-expansion mocks (spike, branch feat/office-mocks).

    python3 tools/office_mocks/run_mocks.py [--out DIR] [--work DIR] [--only scenes,tags,popups,overview]

Writes the six scene pictures (A-wide, B-floors, C-open, each normal and stress), tags-compare.png, the popups and overview.png.
Needs Qt 6's qml with the offscreen platform and Pillow (the same QML setup as tools/make_screenshots.py). Every Clawd is the
widget's own ClawdSprite; the rooms are SVGs built by rooms.py from the shipped room's pieces (pieces.py) and furniture.py's
generators; scenes.py holds the invented sessions and the placement.
"""
import argparse
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from stage import Stage          # noqa: E402
import rooms                     # noqa: E402
import scenes                    # noqa: E402

_TMP = Path(tempfile.gettempdir()) / "clawd-office-mocks"
DEFAULT_OUT = _TMP / "out"         # the pictures (not committed: this branch keeps only the source)
DEFAULT_WORK = _TMP / "stage"      # a copy of the widget's QML and the rendered SVGs

LAYOUTS = {"A": "A-wide", "B": "B-floors", "C": "C-open"}


def scene_dict(layout, figures):
    return dict(w=layout.w, h=layout.h, svg="%s.svg" % layout.key, windows=[dict(dx=a, dy=b) for a, b in layout.windows],
                labels=layout.labels, deco=layout.deco, figures=figures)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--work", default=str(DEFAULT_WORK))
    ap.add_argument("--only", default="", help="comma list of: scenes, tags, popups, overview (default all)")
    args = ap.parse_args()
    todo = set(args.only.split(",")) if args.only else {"scenes", "tags", "popups", "overview"}
    st = Stage(args.work)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    built = {k: rooms.BUILDERS[k]() for k in rooms.BUILDERS}
    for k, L in built.items():
        L.svg.save(st.root / "images" / ("%s.svg" % k))
    if "scenes" in todo:
        for key, L in built.items():
            for kind, data in (("normal", scenes.NORMAL), ("stress", scenes.STRESS)):
                name = "%s-%s" % (LAYOUTS[key], kind)
                p = st.render(scene_dict(L, scenes.place(L, data)), name)
                (out / p.name).write_bytes(p.read_bytes())
                print("wrote", out / p.name)
    if "tags" in todo:
        import compose
        panels = []
        crops = {"C": ((330, 176, 650, 262), "Library corner (C, stress): the busiest row"),
                 "A": ((830, 170, 1190, 262), "Bullpen wing wall row (A, stress): the worst case")}
        for key, (box, title) in crops.items():
            cols = []
            for mode, cap in (("full", "Tags on every figure: [chip] a1"), ("chip", "Subagents: chip only"), ("none", "Subagents: no tag, a pennant; one shown hovered")):
                hover = None
                if mode == "none":
                    hover = "a2" if key == "C" else "a2"
                name = "tags-%s-%s" % (key, mode)
                p = st.render(scene_dict(built[key], scenes.place(built[key], scenes.STRESS, tags=mode, hover=hover)), name)
                cols.append((p, box, cap))
            panels.append((title, cols))
        compose.tags_compare(out / "tags-compare.png", panels)
        print("wrote", out / "tags-compare.png")
    if "popups" in todo:
        for key, fname, open_project in (("C", "popup-C-open", "docs-site"), ("A", "popup-A-wide", "docs-site"), ("B", "popup-B-floors", "docs-site")):
            L = built[key]
            for kind, data in (("normal", scenes.NORMAL), ("stress", scenes.STRESS)):
                src = out / ("%s-%s.png" % (LAYOUTS[key], kind))
                (st.root / "scenes" / src.name).write_bytes(src.read_bytes())
                pd = dict(scene=src.name, sceneW=L.w, sceneH=L.h, summary=scenes.summary(data), sessions=scenes.popup_rows(data, open_project))
                name = fname + ("" if kind == "normal" else "-stress")
                p, size = st.render_popup(pd, name)
                (out / p.name).write_bytes(p.read_bytes())
                print("wrote", out / p.name, size)
    if "overview" in todo:
        import compose
        from PIL import Image
        items = []
        table = [["", "A  Wide", "B  Two floors", "C  Open plan"]]
        cells = {"scene": [], "popup": [], "places": [], "stress": []}
        for key, fname, desc in (("A", "popup-A-wide", "1 floor: the shipped room plus a wing (bullpen)"),
                                 ("B", "popup-B-floors", "2 floors: leads below, a loft for subagents, a lift"),
                                 ("C", "popup-C-open", "open plan: three depth rows, stations as zones")):
            L = built[key]
            w, h = Image.open(out / (fname + ".png")).size
            places = sum(len(v) for k, v in L.sub.items() if k not in ("meeting", "waiting", "lift"))
            sq = sum(scenes.squeezed(L, scenes.STRESS).values())
            cells["scene"].append("%d x %d" % (L.w, L.h))
            cells["popup"].append("%d x %d" % (w, h))
            cells["places"].append(str(places))
            cells["stress"].append(str(sq))
            items.append((out / ("%s-normal.png" % LAYOUTS[key]), "%s  %s   %d x %d" % (key, L.title, L.w, L.h), [desc]))
        table += [["scene (px)"] + cells["scene"], ["popup (px)"] + cells["popup"], ["subagent places"] + cells["places"],
                  ["squeezed at 24"] + cells["stress"]]
        legend = [
            "Every layout gets the same two scenes: 4 sessions with 9 subagents (the pictures above) and 6 sessions with 24 (the stress pictures).",
            "Scarf = account (yellow Personal, blue Work); two sessions can share one. Floor ring + lettered chip in the tag = session (A to F): a lead and its subagents match.",
            "Leads are drawn at px 3-4, subagents at px 2-3. A lead's tag is the project name, a subagent's is a1, a2 ... (the hover and no-tag treatments are in tags-compare.png).",
            "Meeting room: api-server (B) is briefing and its subagents have just started (in B one is stepping into the lift). Door: blog (C) needs you; its subagent c2 asked for a permission and waits beside it.",
            "Popup sizes are the whole popup with the session list (one row open, listing its subagents) and the three Services rows. This sheet is at 50 %.",
        ]
        compose.overview(out / "overview.png", items, table, legend)
        print("wrote", out / "overview.png")


if __name__ == "__main__":
    main()
