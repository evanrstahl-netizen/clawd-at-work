"""scenes: the invented sessions of the mocks and the placement of their Clawds in a Layout.

Mock data rules (public project): invented project names only (docs-site, api-server, sketchbook, sandbox, my-project, blog), the
accounts Personal and Work, agent types general / explore / review, details like `Read · README.md`. Nothing from this machine.
"""
from layout import squeeze

ACCOUNT = {"Personal": "#ffe08a", "Work": "#5aa9e6"}          # config/accounts.default.json
# One accent per session, the second cue: a floor ring and the chip in the name tag. Chosen to be apart from the two scarf colours,
# from the Clawd's orange and from the state colours; the letter in the chip carries the identity where colour cannot.
ACCENT = {"A": "#ff6fb1", "B": "#4de3a8", "C": "#b48cff", "D": "#c8ef4a", "E": "#35d0e0", "F": "#f4f4f4"}

# lead pose per station; subagents: working everywhere, waiting at the door, ready (just arrived) in the meeting room
LEAD_POSE = {"think": "working", "read": "working", "write": "working", "bash": "working", "web": "working",
             "meeting": "briefing", "waiting": "waiting", "ready": "ready", "done": "done", "error": "error", "idle": "sleeping"}


def S(letter, project, account, lead, subs):
    return dict(letter=letter, project=project, account=account, lead=lead, subs=subs)


# (tag, agent type, station, detail)
NORMAL = [  # 4 sessions, 9 subagents
    S("A", "docs-site", "Personal", "think", [
        ("a1", "explore", "read", "Read · README.md"), ("a2", "explore", "read", "Grep · TODO"), ("a3", "general", "bash", "Bash · npm test")]),
    S("B", "api-server", "Work", "meeting", [
        ("b1", "explore", "meeting", "starting"), ("b2", "explore", "meeting", "starting"), ("b3", "review", "meeting", "starting")]),
    S("C", "blog", "Personal", "waiting", [
        ("c1", "general", "write", "Edit · index.md"), ("c2", "general", "waiting", "Wants to run Bash: npm publish")]),
    S("D", "sketchbook", "Work", "write", [
        ("d1", "review", "web", "WebSearch · pixel fonts")]),
]

STRESS = [  # 6 sessions, 24 subagents
    S("A", "docs-site", "Personal", "think", [
        ("a1", "explore", "read", "Read · README.md"), ("a2", "explore", "read", "Grep · TODO"), ("a3", "general", "bash", "Bash · npm test"),
        ("a4", "general", "bash", "Bash · npm run build"), ("a5", "review", "write", "Edit · index.md")]),
    S("B", "api-server", "Work", "meeting", [
        ("b1", "explore", "meeting", "starting"), ("b2", "explore", "meeting", "starting"), ("b3", "review", "meeting", "starting"),
        ("b4", "general", "meeting", "starting")]),
    S("C", "blog", "Personal", "waiting", [
        ("c1", "general", "write", "Edit · post.md"), ("c2", "general", "write", "Write · draft.md"), ("c3", "explore", "read", "Read · notes.md"),
        ("c4", "general", "waiting", "Wants to run Bash: npm publish")]),
    S("D", "sketchbook", "Work", "write", [
        ("d1", "explore", "web", "WebFetch · docs"), ("d2", "explore", "web", "WebSearch · pixel fonts"), ("d3", "general", "write", "Edit · palette.json"),
        ("d4", "explore", "read", "Glob · **/*.png")]),
    S("E", "sandbox", "Work", "bash", [
        ("e1", "general", "bash", "Bash · pytest"), ("e2", "general", "bash", "Bash · pytest -k io"), ("e3", "review", "bash", "Bash · git diff"),
        ("e4", "explore", "think", "thinking")]),
    S("F", "my-project", "Personal", "web", [
        ("f1", "explore", "web", "WebSearch · release notes"), ("f2", "explore", "read", "Read · CHANGELOG.md"), ("f3", "review", "think", "thinking")]),
]


def place(layout, sessions, tags="full", hover=None, extra_figs=None):
    """The figures (dicts for Mock.qml) of `sessions` placed in `layout`.

    tags: "full" (leads: project name; subagents: chip + short tag), "chip" (subagents: chip only), "none" (subagents: no tag, a pennant
    on the shoulder instead). hover: a subagent tag (e.g. "a2") shown in full with its detail, as a hover would."""
    figs = []
    used_lead = {}
    for ses in sessions:
        st = ses["lead"]
        n = used_lead.get(st, 0)
        used_lead[st] = n + 1
        cx, feet, px = layout.lead[st][min(n, len(layout.lead[st]) - 1)]
        figs.append(dict(kind="lead", sid=ses["project"], pose=LEAD_POSE[st], px=px, x=cx - 12 * px, y=feet - 15 * px,
                         scarf=ACCOUNT[ses["account"]], tag=ses["project"], chip=ses["letter"], ring=ACCENT[ses["letter"]]))
    # subagents by station, in session order
    by_station = {}
    for ses in sessions:
        for tag, typ, st, detail in ses["subs"]:
            st = layout.remap.get(tag, st)
            by_station.setdefault(st, []).append((ses, tag, typ, st, detail))
    for st, group in by_station.items():
        slots = layout.sub.get(st, [])
        if len(group) <= len(slots):
            pos = slots[:len(group)]
        else:
            pos = squeeze(slots, layout.span[st], len(group))
        for (ses, tag, typ, _st, detail), (cx, feet, px) in zip(group, pos):
            pose = {"waiting": "waiting", "meeting": "ready"}.get(st, "working")
            f = dict(kind="sub", sid=tag, pose=pose, px=px, x=cx - 12 * px, y=feet - 15 * px, scarf=ACCOUNT[ses["account"]],
                     tag=tag, chip=ses["letter"], ring=ACCENT[ses["letter"]], station=st, typ=typ, detail=detail, project=ses["project"])
            if tags == "chip":
                f["tagMode"] = "chip"
            elif tags == "none":
                f["tagMode"] = "none"
                f["pennant"] = True
            if hover == tag:
                f["tagMode"] = "full"
                f["hover"] = True
                f["tag"] = "%s · %s" % (tag, detail)
                f["zbias"] = 5000
            figs.append(f)
    return figs


PLACE_TEXT = {"read": "at the library", "bash": "at the terminals", "write": "at the desks", "web": "at the window",
              "think": "at the whiteboard", "meeting": "in the meeting room", "waiting": "at the door", "lift": "in the lift"}
LEAD_DETAIL = {"waiting": ("waiting", "Wants to run Bash: npm publish"), "meeting": ("working", "briefing its subagents"),
               "think": ("working", "waiting on %d subagents"), "write": ("working", "Edit · index.md"), "bash": ("working", "Bash · npm test"),
               "web": ("working", "WebSearch · release notes"), "read": ("working", "Read · README.md")}
STATE_RANK = {"waiting": 0, "working": 1}


def popup_rows(sessions, open_project):
    """The session list of the popup mock: most urgent first, the row of `open_project` open with its subagent lines."""
    rows = []
    for i, ses in enumerate(sessions):
        state, detail = LEAD_DETAIL[ses["lead"]]
        if "%d" in detail:
            detail = detail % len(ses["subs"])
        subs = []
        for j, (tag, typ, st, d) in enumerate(ses["subs"]):
            subs.append(dict(tag=tag, type=typ, detail=("Just started" if st == "meeting" else d), place=PLACE_TEXT[st],
                             state=("waiting" if st == "waiting" else "working"), age=15 + 20 * j + 7 * i))
        rows.append(dict(project=ses["project"], account=ses["account"], color=ACCOUNT[ses["account"]], state=state, detail=detail,
                         age=40 + 55 * i, letter=ses["letter"], accent=ACCENT[ses["letter"]], subs=subs, open=(ses["project"] == open_project)))
    rows.sort(key=lambda r: STATE_RANK[r["state"]])
    return rows


def summary(sessions):
    waiting = sum(1 for s in sessions if s["lead"] == "waiting")
    working = len(sessions) - waiting
    n_sub = sum(len(s["subs"]) for s in sessions)
    parts = []
    if waiting:
        parts.append("%d needs you" % waiting if waiting == 1 else "%d need you" % waiting)
    if working:
        parts.append("%d working" % working)
    parts.append("%d subagents" % n_sub)
    return " · ".join(parts)


def squeezed(layout, sessions):
    """How many subagents of `sessions` do not get a place of their own in `layout` (they are squeezed in between others)."""
    n = {}
    for ses in sessions:
        for tag, typ, st, detail in ses["subs"]:
            st = layout.remap.get(tag, st)
            n[st] = n.get(st, 0) + 1
    return {st: c - len(layout.sub.get(st, [])) for st, c in n.items() if c > len(layout.sub.get(st, []))}
