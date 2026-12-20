#!/usr/bin/env python3
"""Renders the README's pictures (docs/images/) from the widget's own QML, with invented data.

    python3 tools/make_screenshots.py [scene ...]

Scenes: popup (popup.png, new-session.png, confirm.png, style-picker.png), history (history.png), usage (usage.png), header (header.png), office
(office.gif), styles (office-<style>.png and office-<style>-stress.png for each office style), compact (compact.png, compact-floors.png, compact-768-<style>.png),
stations (stations.png), sky (sky.png), panel (panel-icon.png, panel-icon.gif), poses (poses.png). With no argument every scene is
rendered.

How it works. A temporary folder gets a copy of package/contents (ui, code, images) with a paths.js that points `binDir`
at tools/screenshots/fakebin, whose scripts print canned JSON instead of reading ~/.local/state/clawd-panel or running
a real service (the same idea as tests/test_widget_qml.py). The QML files in tools/screenshots/qml build the real Popup, Office
and CompactClawd on that copy and save what they draw with Item.grabToImage, under `qml` with the offscreen platform and
Qt Quick's software renderer: no desktop session is needed and nothing outside the temporary folder is touched. ffmpeg and
ImageMagick then crop, enlarge (nearest neighbour only) and label the grabs and assemble the GIFs. Nothing in a picture is
drawn by hand: every pixel of the widget comes from its QML.

The data is made up: no real project names, folders or accounts. Needs: Qt 6's `qml` with the plasma5support QML module,
ffmpeg and ImageMagick (`magick`).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "tools" / "screenshots"
IMAGES = Path(os.environ.get("CLAWD_SHOT_OUT") or ROOT / "docs" / "images")   # CLAWD_SHOT_OUT: write somewhere else
PACKAGE = ROOT / "package" / "contents"

QML_CANDIDATES = ("/usr/lib/qt6/bin/qml", "/usr/lib64/qt6/bin/qml", "/usr/lib/qt6/bin/qml6", "qml6", "qml")
PLASMA5SUPPORT = Path("/usr/lib/qt6/qml/org/kde/plasma/plasma5support")

# ---------------------------------------------------------------------------------------------------------------------
# The invented data
# ---------------------------------------------------------------------------------------------------------------------

NOW = 1_800_000_000  # a fixed "now" (epoch seconds); only ages are ever shown
ACCOUNTS = {"Personal": "#ffe08a", "Work": "#5aa9e6"}  # config/accounts.default.json
RANK = {"waiting": 5, "error": 4, "working": 3, "done": 2, "ready": 1, "idle": 0}


def agent(kind, activity, detail=None, waiting=False):
    """One entry of a session's `agents`: its type (general, explore or review), what it does (brief, think, read, write, bash, web),
    the one line of detail (a subagent that is being briefed says `Briefing`, as the hook writes it), and whether it asks for a
    permission."""
    if detail is None:
        detail = "Briefing" if activity == "brief" else "Thinking" if activity == "think" else ""
    return {"type": kind, "activity": activity, "detail": detail, "waiting": waiting}


def session(sid, project, account, state, detail, age, activity="none", subagents=0, stop_pending=False, agents=None):
    """One entry of `clawd-status sessions`: the session file the hook writes, plus station, rank and age_s. `agents` (a list of
    agent()) gives the session subagents of its own; the station is `meeting` only while one of them is being briefed."""
    shown = "idle" if state == "done" and age >= 600 else state
    listed = []
    if agents is not None:
        subagents = len(agents)
        for i, a in enumerate(agents):
            listed.append({"id": f"{sid}-{i + 1}", "type": a["type"], "activity": a["activity"], "detail": a["detail"][:80],
                           "waiting": a["waiting"], "since": NOW - age + i})
    briefing = any(a["activity"] == "brief" for a in listed) if agents is not None else subagents > 0
    if shown != "working":
        station = shown
    elif briefing:
        station = "meeting"
    else:
        station = activity if activity in ("think", "read", "write", "bash", "web") else "think"
    doc = {
        "session_id": sid,
        "cwd": f"/home/user/projects/{project}",
        "project": project,
        "state": shown,
        "activity": activity,
        "detail": detail,
        "since": NOW - age,
        "turn_started": NOW - age - 200,
        "subagents": subagents,
        "subagent_ids": [a["id"] for a in listed] if agents is not None else [f"agent-{i}" for i in range(subagents)],
        "subagent_started": [NOW - age] * subagents,
        "stop_pending": stop_pending,
        "waiting_agent": "" if state == "waiting" else None,
        "pid": 4000,
        "pid_start": "1000",
        "host": "konsole",
        "konsole": {"service": "org.kde.konsole-4000", "window": "/Windows/1", "session": "/Sessions/1"},
        "account": {"label": account, "color": ACCOUNTS[account]},
        "station": station,
        "rank": RANK[shown],
        "age_s": age,
    }
    doc["agents"] = listed       # the key is always there, as in `clawd-status sessions` (empty for a session without subagents)
    return doc


def document(sessions, quiet=False, usage=False):
    """The line `clawd-status sessions` prints: sessions most urgent first, longest in their state first. `usage` is whether the picture
    shows tokens and context: the popup's pictures do (the product as it is), the header's and the stations' fakes say it is off."""
    ordered = sorted(sessions, key=lambda s: (-s["rank"], s["since"], s["session_id"]))
    urgent = ordered[0]["state"] if ordered else None
    return {
        "sessions": ordered,
        "quiet": quiet,
        "history": True,
        "usage": usage,
        "most_urgent": urgent,
        "waiting": sum(1 for s in ordered if s["state"] == "waiting"),
    }


# The popup: six sessions on six different stations, both account colours; four of them have subagents (docs-site asks for a permission
# at the door with one of its two, api-server waits on three that read and run tests, blog has one on the web, sandbox is briefing two).
POPUP_SESSIONS = [
    session("demo-docs-site", "docs-site", "Personal", "waiting", "Wants to run Bash: npm publish", 134,
            agents=[agent("general", "write", "Edit · index.md"), agent("general", "bash", "Wants to run Bash: npm publish", True)]),
    session("demo-api-server", "api-server", "Work", "working", "waiting on 3 subagents", 95, activity="think", stop_pending=True,
            agents=[agent("explore", "read", "Read · README.md"), agent("explore", "read", "Grep · TODO"), agent("general", "bash", "Bash · npm test")]),
    session("demo-blog", "blog", "Personal", "working", "Edit · index.md", 48, activity="write",
            agents=[agent("review", "web", "WebSearch · pixel fonts")]),
    session("demo-sandbox", "sandbox", "Work", "working", "Read · README.md", 12, activity="read",
            agents=[agent("explore", "brief"), agent("general", "brief")]),
    session("demo-sketchbook", "sketchbook", "Personal", "done", "Finished · 3 m 40 s", 260),
    session("demo-my-project", "my-project", "Work", "done", "Finished · 6 m 12 s", 1500),  # 10 minutes done: idle
]

# The history of the popup's six sessions, as `clawd-status history` would say it: every session's timeline (seconds before NOW
# in `h`), and five sessions that ended in the last 24 hours. Each timeline ends in the state the session is in (the `since` of
# POPUP_SESSIONS), so the picture agrees with the rows above it.
def h(state, start, end, detail):
    """A segment from `start` to `end` seconds before NOW (None: it goes on)."""
    return {"state": state, "from": NOW - start, "to": None if end is None else NOW - end, "detail": detail}


def timeline(sid, project, account, segments):
    totals = {"ready": 0, "working": 0, "waiting": 0, "done": 0, "error": 0}
    for seg in segments:
        totals[seg["state"]] += (NOW if seg["to"] is None else seg["to"]) - seg["from"]
    return {"session_id": sid, "project": project, "account": {"label": account, "color": ACCOUNTS[account]},
            "started_at": segments[0]["from"], "clipped": False, "segments": segments, "totals": totals}


HISTORY_LIVE = [
    timeline("demo-docs-site", "docs-site", "Personal", [
        h("ready", 3000, 2960, "New session"), h("working", 2960, 1500, "Edit · index.md"),
        h("waiting", 1500, 1440, "Wants to run Bash: git add ."), h("working", 1440, 900, "Bash · npm run build"),
        h("waiting", 900, 897, "Wants to run Bash: npm test"), h("working", 897, 134, "Bash · npm test"),
        h("waiting", 134, None, "Wants to run Bash: npm publish")]),
    timeline("demo-api-server", "api-server", "Work", [
        h("ready", 5400, 5360, "New session"), h("working", 5360, 3000, "Edit · routes.py"),
        h("waiting", 3000, 2760, "Wants to run Bash: pytest"), h("working", 2760, 1200, "Bash · pytest -q"),
        h("done", 1200, 95, "Finished · 22 m 40 s"), h("working", 95, None, "waiting on 3 subagents")]),
    timeline("demo-blog", "blog", "Personal", [
        h("ready", 2400, 2380, "New session"), h("working", 2380, 700, "Edit · index.md"),
        h("done", 700, 48, "Finished · 27 m 50 s"), h("working", 48, None, "Edit · index.md")]),
    timeline("demo-sandbox", "sandbox", "Work", [
        h("ready", 1000, 980, "New session"), h("working", 980, 400, "Read · README.md"),
        h("done", 400, 12, "Finished · 9 m 40 s"), h("working", 12, None, "Read · README.md")]),
    timeline("demo-sketchbook", "sketchbook", "Personal", [
        h("ready", 1940, 1900, "New session"), h("working", 1900, 260, "Edit · palette.json"), h("done", 260, None, "Finished · 3 m 40 s")]),
    timeline("demo-my-project", "my-project", "Work", [
        h("ready", 4050, 4000, "New session"), h("working", 4000, 1500, "Bash · npm test"), h("done", 1500, None, "Finished · 6 m 12 s")]),
]


def ended(sid, project, account, final_state, ended_ago, duration, working, waiting, detail, lost=False):
    return {"session_id": sid, "project": project, "account": {"label": account, "color": ACCOUNTS[account]}, "final_state": final_state,
            "detail": detail, "ended_at": NOW - ended_ago, "started_at": NOW - ended_ago - duration, "duration_s": duration,
            "working_s": working, "waiting_s": waiting, "lost": lost}


HISTORY_ENDED = [
    ended("old-blog", "blog", "Personal", "done", 480, 2460, 1500, 120, "Finished · 12 m 3 s"),
    ended("old-api-server", "api-server", "Work", "error", 5700, 11520, 8100, 600, "Error · rate_limit"),
    ended("old-sandbox", "sandbox", "Work", "working", 10800, 1260, 1100, 0, "Edit · notes.md", lost=True),
    ended("old-sketchbook", "sketchbook", "Personal", "done", 32400, 7500, 5200, 900, "Finished · 4 m 8 s"),
    ended("old-docs-site", "docs-site", "Work", "done", 79200, 2880, 2000, 300, "Finished · 7 m 30 s"),
]


def history_document(live=None, ended_list=None, enabled=True):
    return {"enabled": enabled, "now": NOW, "since": NOW - 86400, "live": HISTORY_LIVE if live is None else live,
            "ended": HISTORY_ENDED if ended_list is None else ended_list,
            "ended_count": len(HISTORY_ENDED if ended_list is None else ended_list)}


# The tokens and the context of the popup's six sessions, as `clawd-status usage` would say them (see docs/INTERNALS.md): the model is
# made up, and so is every number. Context meters at different levels: 62 %, 96 % (the error colour), 83 % (the waiting colour),
# 24 %, a size with no window known, and a session that has just been compacted (no context to show).
def usage_session(sid, account, context, limit, tokens, split, agents=0):
    row = {"session_id": sid, "account": {"label": account, "color": ACCOUNTS[account]}, "model": "example-model-large",
           "tokens": tokens, "total_tokens": dict(zip(("input", "output", "cache_read", "cache_write"), split)),
           "agent_tokens": agents, "complete": True}
    if context is not None:
        row["context_tokens"] = context
    if limit is not None:
        row["context_limit"] = limit
    return row


USAGE_SESSIONS = [
    usage_session("demo-docs-site", "Personal", 124_000, 200_000, 1_800_000, (1_200_000, 84_000, 9_100_000, 310_000)),
    usage_session("demo-api-server", "Work", 192_000, 200_000, 520_000, (300_000, 60_000, 4_800_000, 160_000), agents=140_000),
    usage_session("demo-blog", "Personal", 166_000, 200_000, 910_000, (600_000, 40_000, 3_500_000, 270_000)),
    usage_session("demo-sandbox", "Work", 48_000, 200_000, 250_000, (170_000, 20_000, 1_300_000, 60_000)),
    usage_session("demo-sketchbook", "Personal", 88_000, None, 400_000, (250_000, 30_000, 2_100_000, 120_000)),
    usage_session("demo-my-project", "Work", None, 200_000, 100_000, (60_000, 10_000, 600_000, 30_000)),
]


def usage_document():
    def account(label):
        rows = [r for r in USAGE_SESSIONS if r["account"]["label"] == label]
        total = {k: sum(r["total_tokens"][k] for r in rows) for k in ("input", "output", "cache_read", "cache_write")}
        return {"label": label, "color": ACCOUNTS[label], "sessions": len(rows), "tokens": sum(r["tokens"] for r in rows), "total_tokens": total}
    accounts = sorted([account("Personal"), account("Work")], key=lambda a: -a["tokens"])
    return {"enabled": True, "now": NOW, "priced": False, "sessions": USAGE_SESSIONS, "accounts": accounts}


# The header at its busiest: every state at once (twelve sessions, projects repeat across accounts), so the summary is as
# long as it gets: "2 need you · 1 error · 4 working · 3 finished · 2 idle".
_NAMES = ["docs-site", "api-server", "sketchbook", "sandbox", "my-project", "blog"]
WORST_SESSIONS = [
    session(f"busy-{i}", _NAMES[i % len(_NAMES)], "Work" if i % 2 else "Personal", state, "Detail", 30 + 10 * i, activity=activity)
    for i, (state, activity) in enumerate(
        [("waiting", "none")] * 2 + [("error", "none")] + [("working", "think")] * 4 + [("done", "none")] * 3)
] + [session(f"busy-idle-{i}", _NAMES[i], "Personal", "done", "Finished · 20 m", 1500 + i) for i in range(2)]

# The Services section of the pictures: invented services, as the status script would list them.
SERVICES = {
    "services": [
        {"id": "render", "name": "Render server", "running": True, "unit": "render-demo.service", "busy": 3, "busy_known": True,
         "has_busy": True, "status": "", "can_start": True, "can_stop": True, "url": "http://127.0.0.1:8000"},
        {"id": "model", "name": "Model server", "running": False, "unit": None, "busy": None, "busy_known": False,
         "has_busy": False, "status": "", "can_start": True, "can_stop": True, "url": None},
        {"id": "docs", "name": "Docs preview", "running": True, "unit": None, "busy": None, "busy_known": False,
         "has_busy": False, "status": "2 pages changed", "can_start": False, "can_stop": False, "url": "http://127.0.0.1:8001"},
    ],
    "gpu": {"power_w": 412, "mem_gb": 18.2, "temp_c": 64},
}

PROFILES = ["Claude · Home", "Claude · docs-site", "Claude · api-server", "Claude · Home · Work"]


def office_frame(api, blog):
    """The sessions of office.gif at one moment. api-server briefs two subagents at the meeting table, sends them to the library and the
    terminal, and takes them back; blog's one subagent finishes and walks out through the door, and a new one is briefed and sent to the
    desks. `api`: "brief" or "work"; `blog`: "write" (one subagent at the desks), "none" or "brief"."""
    sessions = [
        session("demo-sketchbook", "sketchbook", "Personal", "working", "Thinking", 190, activity="think"),
        session("demo-sandbox", "sandbox", "Work", "done", "Finished · 3 m 40 s", 260),
        session("demo-my-project", "my-project", "Work", "done", "Finished · 6 m 12 s", 1500),  # idle on the couch
        session("demo-docs-site", "docs-site", "Personal", "waiting", "Wants to run Bash: npm publish", 134),
    ]
    if api == "brief":
        agents = [agent("explore", "brief"), agent("general", "brief")]
    elif api == "read":
        agents = [agent("explore", "read", "Read · README.md"), agent("general", "brief")]
    else:
        agents = [agent("explore", "read", "Read · README.md"), agent("general", "bash", "Bash · npm test")]
    sessions.append(session("demo-api-server", "api-server", "Work", "working", "waiting on 2 subagents", 95, activity="think", agents=agents))
    blog_agents = {"write": [agent("review", "write", "Edit · index.md")], "none": [], "brief": [agent("review", "brief")]}[blog]
    sessions.append(session("demo-blog", "blog", "Personal", "working", "Edit · index.md", 48, activity="write", agents=blog_agents))
    return document(sessions)["sessions"]


# office.gif: [seconds after the start, frame]. The last frame is the first again, so the clip loops.
OFFICE_FRAMES = [
    office_frame("brief", "write"),
    office_frame("read", "write"),       # api-server's first subagent walks to the library
    office_frame("work", "write"),       # the second to the terminal, and its lead leaves the meeting room for the whiteboard
    office_frame("work", "none"),        # blog's subagent is done: it walks to the door and goes
    office_frame("work", "brief"),       # a new one is briefed at the meeting table
    office_frame("work", "write"),       # and sent to the desks
    office_frame("brief", "write"),      # api-server's subagents come back to the meeting table
]
OFFICE_EVENTS = [(0.4, 1), (0.9, 2), (2.0, 3), (4.0, 4), (4.3, 5), (4.8, 6)]
OFFICE_LOOP_S = 6.6        # the clip's length: every walk is over (1.4 s each) and the sprites have settled
OFFICE_FPS = 10
OFFICE_RECORD_S = 7.0

# the office styles' pictures: a normal load (4 sessions, 9 subagents) and a stress load (6 sessions, 24 subagents)
def _scene(specs):
    out = []
    for i, (project, account, station, subs) in enumerate(specs):
        waiting = station == "waiting"
        activity = station if station in ("think", "read", "write", "bash", "web") else "think"
        agents = [agent(kind, act, det, w) for kind, act, det, w in subs]
        out.append(session(f"sc-{i}", project, account, "waiting" if waiting else "working",
                           "Wants to run Bash: npm publish" if waiting else "Working", 60 + 25 * i, activity=activity, agents=agents))
    return document(out)["sessions"]


STYLE_NORMAL = _scene([
    ("docs-site", "Personal", "think", [("explore", "read", "Read · README.md", False), ("explore", "read", "Grep · TODO", False),
                                        ("general", "bash", "Bash · npm test", False)]),
    ("api-server", "Work", "think", [("explore", "brief", "", False), ("explore", "brief", "", False), ("review", "brief", "", False)]),
    ("blog", "Personal", "waiting", [("general", "write", "Edit · index.md", False), ("general", "bash", "Wants to run Bash: npm publish", True)]),
    ("sketchbook", "Work", "write", [("review", "web", "WebSearch · pixel fonts", False)]),
])
STYLE_STRESS = _scene([
    ("docs-site", "Personal", "think", [("explore", "read", "Read · README.md", False), ("explore", "read", "Grep · TODO", False),
                                        ("general", "bash", "Bash · npm test", False), ("general", "bash", "Bash · npm run build", False),
                                        ("review", "write", "Edit · index.md", False)]),
    ("api-server", "Work", "think", [("explore", "brief", "", False), ("explore", "brief", "", False), ("review", "brief", "", False),
                                     ("general", "brief", "", False)]),
    ("blog", "Personal", "waiting", [("general", "write", "Edit · post.md", False), ("general", "write", "Write · draft.md", False),
                                     ("explore", "read", "Read · notes.md", False), ("general", "bash", "Wants to run Bash: npm publish", True)]),
    ("sketchbook", "Work", "write", [("explore", "web", "WebFetch · docs", False), ("explore", "web", "WebSearch · pixel fonts", False),
                                     ("general", "write", "Edit · palette.json", False), ("explore", "read", "Glob · **/*.png", False)]),
    ("sandbox", "Work", "bash", [("general", "bash", "Bash · pytest", False), ("general", "bash", "Bash · pytest -k io", False),
                                 ("review", "bash", "Bash · git diff", False), ("explore", "think", "", False)]),
    ("my-project", "Personal", "web", [("explore", "web", "WebSearch · release notes", False), ("explore", "read", "Read · CHANGELOG.md", False),
                                       ("review", "think", "", False)]),
])
STYLE_IDS = ["open", "classic", "wide", "floors"]

# stations.png: one Clawd at each of the eleven places
STATIONS = document([
    session("st-think", "sketchbook", "Personal", "working", "Thinking", 40, activity="think"),
    session("st-read", "sandbox", "Work", "working", "Read · README.md", 50, activity="read"),
    session("st-write", "blog", "Personal", "working", "Edit · index.md", 60, activity="write"),
    session("st-bash", "my-project", "Work", "working", "Bash · npm test", 70, activity="bash"),
    session("st-web", "notes", "Personal", "working", "WebSearch · pixel fonts", 80, activity="web"),
    session("st-meeting", "api-server", "Work", "working", "waiting on 3 subagents", 90, activity="think", stop_pending=True,
            agents=[agent("explore", "brief"), agent("explore", "brief"), agent("review", "brief")]),
    session("st-waiting", "docs-site", "Personal", "waiting", "Wants to run Bash: npm publish", 100),
    session("st-ready", "demo-app", "Work", "ready", "New session", 110),
    session("st-done", "website", "Personal", "done", "Finished · 3 m 40 s", 120),
    session("st-error", "scripts", "Work", "error", "Error · rate_limit", 130),
    session("st-idle", "tools", "Personal", "done", "Finished · 6 m 12 s", 1500),
])["sessions"]


# ---------------------------------------------------------------------------------------------------------------------
# Running QML
# ---------------------------------------------------------------------------------------------------------------------

def die(message):
    print(f"make_screenshots: {message}", file=sys.stderr)
    sys.exit(1)


def find_tool(names):
    for name in names:
        found = shutil.which(name) or (name if os.access(name, os.X_OK) else None)
        if found:
            return found
    return None


class Stage:
    """The temporary folder: a copy of the package, the fake scripts, the harness QML, and the folders QML writes to."""

    def __init__(self, root):
        self.root = Path(root)
        self.out = self.root / "out"
        self.fake = self.root / "fake"
        for name in ("out", "fake", "home", "run", "state", "config"):
            (self.root / name).mkdir()
        (self.root / "run").chmod(0o700)
        contents = self.root / "pkg" / "contents"
        contents.mkdir(parents=True)
        for sub in ("ui", "code", "images"):
            shutil.copytree(PACKAGE / sub, contents / sub, ignore=shutil.ignore_patterns("paths.js"))
        shutil.copytree(SHOTS / "fakebin", self.root / "fakebin")
        shutil.copytree(SHOTS / "qml", self.root / "qml")
        (contents / "code" / "paths.js").write_text(
            f'.pragma library\n\nvar binDir = {json.dumps(str(self.root / "fakebin"))};\n', encoding="utf-8")

    def write_fake(self, name, text):
        (self.fake / name).write_text(text, encoding="utf-8")

    def configure(self, **values):
        """Writes qml/config.js, the settings the QML files read."""
        values = {"out": str(self.out), "style": "open", **values}
        lines = [".pragma library", ""] + [f"var {key} = {json.dumps(value)};" for key, value in values.items()]
        (self.root / "qml" / "config.js").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def qml_env(self):
        # Only what Qt needs: no desktop session, no KDE platform theme, and a home folder that is empty.
        return {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": str(self.root / "home"),
            "XDG_RUNTIME_DIR": str(self.root / "run"),
            "QT_QPA_PLATFORM": "offscreen",
            "QT_QUICK_BACKEND": "software",
            "QT_QUICK_CONTROLS_STYLE": "Basic",
            "QT_FORCE_STDERR_LOGGING": "1",
            "LC_ALL": "C.UTF-8",
            "CLAWD_SHOT_DIR": str(self.fake),
            "CLAWD_STATE_DIR": str(self.root / "state"),
            "CLAWD_CONFIG_DIR": str(self.root / "config"),
        }

    def run_qml(self, qml, scene, timeout=240):
        """Runs qml/<scene>.qml and returns its log lines. Anything Qt complains about is an error."""
        r = subprocess.run([qml, str(self.root / "qml" / f"{scene}.qml")], env=self.qml_env(), capture_output=True,
                           text=True, timeout=timeout)
        lines = (r.stdout + r.stderr).splitlines()
        noise = re.compile(r"^(Detected locale|Qt depends on a UTF-8|If this causes problems|for more information)")
        bad = [ln for ln in lines if re.search(r"Warning|Error|error|capture:|Unable to assign|Binding loop", ln)
               and not noise.match(ln)]
        if r.returncode != 0 or bad:
            die(f"scene '{scene}' failed (exit {r.returncode}):\n" + "\n".join((bad or lines)[-30:]))
        return lines


def geometry(lines, name):
    """The "GEOM <name> x y w h" line a scene logged, as four integers."""
    for line in lines:
        m = re.search(r"GEOM " + re.escape(name) + r" (-?\d+) (-?\d+) (\d+) (\d+)", line)
        if m:
            return tuple(int(g) for g in m.groups())
    die(f"the scene logged no geometry for '{name}'")


def magick(*args):
    r = subprocess.run(["magick", *map(str, args)], capture_output=True, text=True)
    if r.returncode != 0:
        die(f"magick {' '.join(map(str, args))} failed:\n{r.stderr}")


def matte(stem, out):
    """Makes `out` (a PNG with transparency) from <stem>-black.png and <stem>-white.png, two grabs of the same item on a black
    and on a white backdrop (see Capture.saveMatted): a pixel's alpha is 1 - (white - black) and its colour black / alpha."""
    stem = Path(stem)
    alpha = stem.parent / (stem.name + "-alpha.png")
    colour = stem.parent / (stem.name + "-colour.png")
    black, white = stem.parent / (stem.name + "-black.png"), stem.parent / (stem.name + "-white.png")
    magick(white, black, "-compose", "difference", "-composite", "-negate", "-colorspace", "Gray", alpha)
    magick(black, alpha, "-fx", "u/max(v,0.004)", colour)
    magick(colour, alpha, "-alpha", "off", "-compose", "CopyOpacity", "-composite", out)


def sans_font():
    r = subprocess.run(["fc-match", "-f", "%{file}", "sans-serif"], capture_output=True, text=True)
    return r.stdout.strip() or "DejaVu-Sans"


# ---------------------------------------------------------------------------------------------------------------------
# The scenes
# ---------------------------------------------------------------------------------------------------------------------

def scene_popup(stage, qml):
    stage.write_fake("sessions.json", json.dumps(document(POPUP_SESSIONS, usage=True), ensure_ascii=False))
    stage.write_fake("usage.json", json.dumps(usage_document(), ensure_ascii=False))
    stage.write_fake("services.json", json.dumps(SERVICES))
    stage.write_fake("history.json", json.dumps(history_document(), ensure_ascii=False))
    stage.write_fake("profiles.txt", "\n".join(PROFILES) + "\n")
    (stage.fake / "service").mkdir()
    (stage.fake / "service" / "stop-render.out").write_text("busy 3\n")
    (stage.fake / "service" / "stop-render.rc").write_text("4\n")
    stage.configure(selected="demo-api-server")
    log = stage.run_qml(qml, "popup")

    # popup.png: the popup as it is, in the default style, with the row that has agents opened
    matte(stage.out / "popup-raw", stage.out / "popup-raw.png")
    matte(stage.out / "menu-raw", stage.out / "menu-raw.png")
    matte(stage.out / "confirm-raw", stage.out / "confirm-raw.png")
    matte(stage.out / "styles-raw", stage.out / "styles-raw.png")
    shutil.copy(stage.out / "popup-raw.png", IMAGES / "popup.png")
    width = geometry(log, "popup")[2]
    # new-session.png: the header and the top of the office, with the menu over them
    _, card_y, _, card_h = geometry(log, "menu")
    magick(stage.out / "menu-raw.png", "-crop", f"{width}x{card_y + card_h + 20}+0+0", "+repage", IMAGES / "new-session.png")
    # style-picker.png: the same with the Office style menu
    _, card_y, _, card_h = geometry(log, "stylemenu")
    magick(stage.out / "styles-raw.png", "-crop", f"{width}x{card_y + card_h + 20}+0+0", "+repage", IMAGES / "style-picker.png")
    # confirm.png: the Services section with the question under it
    _, sy, _, sh = geometry(log, "services")
    magick(stage.out / "confirm-raw.png", "-crop", f"{width}x{sh + 28}+0+{sy - 14}", "+repage", IMAGES / "confirm.png")


def scene_styles(stage, qml):
    """office-<style>.png and office-<style>-stress.png: the office in each style under a normal and under a stress load."""
    for style in STYLE_IDS:
        for kind, sessions in (("normal", STYLE_NORMAL), ("stress", STYLE_STRESS)):
            name = f"office-{style}" + ("" if kind == "normal" else "-stress")
            (stage.root / "qml" / "scenario.js").write_text(
                ".pragma library\n\n" + "\n".join(f"var {k} = {json.dumps(v, ensure_ascii=False)};" for k, v in
                                                  {"normal": STYLE_NORMAL, "stress": STYLE_STRESS}.items()) + "\n", encoding="utf-8")
            stage.configure(style=style, kind=kind, name=name)
            stage.run_qml(qml, "styles")
            shutil.copy(stage.out / f"{name}.png", IMAGES / f"{name}.png")


def scene_compact(stage, qml):
    """compact.png: the default style on a 1920 x 1080 screen (a short list, Services folded); compact-floors.png: Two floors, the
    tallest room, which needs the office at 0.75 there; compact-768-<style>.png: each style on a 1366 x 768 screen (the office at
    0.5, centred on its band, with its tags and labels as real text)."""
    stage.write_fake("sessions.json", json.dumps(document(POPUP_SESSIONS, usage=True), ensure_ascii=False))
    stage.write_fake("usage.json", json.dumps(usage_document(), ensure_ascii=False))
    stage.write_fake("services.json", json.dumps(SERVICES))
    stage.write_fake("history.json", json.dumps(history_document(), ensure_ascii=False))
    shots = [("open", 1920, 1080, "compact"), ("floors", 1920, 1080, "compact-floors")]
    shots += [(style, 1366, 768, f"compact-768-{style}") for style in STYLE_IDS]
    for style, w, h, name in shots:
        stage.configure(style=style, selected="", availableWidth=w, availableHeight=h - 44)
        log = stage.run_qml(qml, "compact")
        print("  " + name + ": " + next(ln for ln in log if "COMPACT level" in ln).split("qml: ")[-1])
        matte(stage.out / "compact-raw", stage.out / "compact-raw.png")
        shutil.copy(stage.out / "compact-raw.png", IMAGES / f"{name}.png")


def scene_history(stage, qml):
    """history.png: the session list with the first row opened (its timeline) and the Recently finished list opened."""
    stage.write_fake("sessions.json", json.dumps(document(POPUP_SESSIONS, usage=True), ensure_ascii=False))
    stage.write_fake("usage.json", json.dumps(usage_document(), ensure_ascii=False))
    stage.write_fake("services.json", json.dumps(SERVICES))
    stage.write_fake("history.json", json.dumps(history_document(), ensure_ascii=False))
    stage.configure(selected="demo-docs-site", style="classic")
    log = stage.run_qml(qml, "history")
    matte(stage.out / "history-raw", stage.out / "history-raw.png")
    _, top, _, _ = geometry(log, "list")
    _, y, _, h = geometry(log, "recent")
    bottom = y + h
    magick(stage.out / "history-raw.png", "-crop", f"852x{bottom - top + 20}+0+{top - 8}", "+repage", IMAGES / "history.png")


def scene_usage(stage, qml):
    """usage.png: the session list as it is, with its context meters and the tokens of each account under it, and under that the list
    again with the first row opened (its timeline, and the line that splits its tokens)."""
    stage.write_fake("sessions.json", json.dumps(document(POPUP_SESSIONS, usage=True), ensure_ascii=False))
    stage.write_fake("services.json", json.dumps(SERVICES))
    stage.write_fake("history.json", json.dumps(history_document(), ensure_ascii=False))
    stage.write_fake("usage.json", json.dumps(usage_document(), ensure_ascii=False))
    stage.configure(selected="demo-docs-site")
    log = stage.run_qml(qml, "usage")
    font = sans_font()
    parts = []
    for raw, list_name, footer_name, caption in (
            ("usage-closed-raw", "list", "footer", "The context of each session as a meter, and the tokens of each account under the list"),
            ("usage-open-raw", "list2", "footer2", "An opened row: its timeline, then how its tokens split")):
        matte(stage.out / raw, stage.out / f"{raw}.png")
        lx, top, lw, _ = geometry(log, list_name)
        _, y, _, h = geometry(log, footer_name)
        part = stage.root / f"{raw}-part.png"
        # the popup is as wide as its office (the list sits one margin in from each side), so the crop is the list and its margins
        magick(stage.out / f"{raw}.png", "-crop", f"{int(round(2 * lx + lw))}x{int(round(y + h - top + 20))}+0+{int(round(top - 8))}", "+repage", "-background", "#ffffff00",
               "-gravity", "North", "-splice", "0x30", "-font", font, "-fill", "#7d8590", "-pointsize", "14", "-annotate", "+0+4", caption, part)
        parts.append(part)
    magick(*parts, "-append", "+repage", IMAGES / "usage.png")


def configure_scenario(stage):
    scenario = {
        "frames": OFFICE_FRAMES,
        "events": [{"at": at, "frame": frame} for at, frame in OFFICE_EVENTS],
        "duration": OFFICE_RECORD_S,
        "stations": STATIONS,
    }
    (stage.root / "qml" / "scenario.js").write_text(
        ".pragma library\n\n" + "\n".join(f"var {k} = {json.dumps(v, ensure_ascii=False)};" for k, v in scenario.items()) + "\n",
        encoding="utf-8")


def frame_times(lines, prefix):
    """{frame number: milliseconds since the recording began} from the "FRAME <prefix> <n> <ms>" lines."""
    times = {}
    for line in lines:
        m = re.search(r"FRAME " + re.escape(prefix) + r" (\d+) (\d+)", line)
        if m:
            times[m.group(1)] = int(m.group(2))
    if not times:
        die(f"the scene recorded no frames ({prefix})")
    return times


def pick_frames(times, start_ms, count, step_ms, folder, prefix):
    """Copies, for each of `count` moments start + k * step, the recorded frame nearest to it into folder/f<k>.png and
    returns how far the nearest one was from its moment at worst (ms)."""
    folder.mkdir()
    worst = 0
    for k in range(count):
        want = start_ms + k * step_ms
        number, at = min(times.items(), key=lambda item: abs(item[1] - want))
        worst = max(worst, abs(at - want))
        shutil.copy(Path(folder).parent / "out" / f"{prefix}-{number}.png", folder / f"f{k:03d}.png")
    return worst


def make_gif(folder, fps, out, colors=128):
    palette = f"split[a][b];[a]palettegen=max_colors={colors}:stats_mode=full[p];[b][p]paletteuse=dither=none"
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(folder / "f%03d.png"),
                        "-vf", palette, "-loop", "0", str(out)], capture_output=True, text=True)
    if r.returncode != 0:
        die("ffmpeg failed:\n" + r.stderr)


def scene_office(stage, qml):
    configure_scenario(stage)
    stage.configure(style="open")
    log = stage.run_qml(qml, "office")
    times = frame_times(log, "office")
    count = round(OFFICE_LOOP_S * OFFICE_FPS)
    worst = pick_frames(times, 0, count, 1000 / OFFICE_FPS, stage.root / "seq", "office")
    print(f"  {len(times)} frames grabbed, {count} used, the nearest to its moment by at most {worst:.0f} ms")
    make_gif(stage.root / "seq", OFFICE_FPS, IMAGES / "office.gif", colors=96)


def scene_stations(stage, qml):
    configure_scenario(stage)
    stage.configure(style="open")
    stage.run_qml(qml, "stations")
    shutil.copy(stage.out / "stations-raw.png", IMAGES / "stations.png")


def scene_sky(stage, qml):
    stage.configure()
    log = stage.run_qml(qml, "sky")
    phases = dict(re.findall(r"PHASE (\w+) (\w+)", "\n".join(log)))
    for asked, got in phases.items():
        if asked != got:
            die(f"asked for the {asked} sky and sky() gave {got}")
    font = sans_font()
    # the window and a little wall around it, from the 820 x 400 office: x 676..788, y 24..132
    crop = "104x108+680+24"
    tiles = []
    for name, title, span in (("dawn", "Dawn", "05:30 to 08:00"), ("day", "Day", "08:00 to 17:00"),
                              ("dusk", "Dusk", "17:00 to 20:00"), ("night", "Night", "20:00 to 05:30")):
        tile = stage.root / f"tile-{name}.png"
        magick(stage.out / f"sky-{name}-raw.png", "-crop", crop, "+repage", "-filter", "point", "-resize", "200%",
               "-background", "#202326", "-gravity", "South", "-splice", "0x56",
               "-font", font, "-fill", "#fcfcfc", "-pointsize", "18", "-annotate", "+0+28", title,
               "-fill", "#a1a9b1", "-pointsize", "14", "-annotate", "+0+8", span,
               "-bordercolor", "#202326", "-border", "12x12", tile)
        tiles.append(tile)
    magick(*tiles, "+append", "+repage", IMAGES / "sky.png")


def scene_panel(stage, qml):
    stage.configure()
    log = stage.run_qml(qml, "panel")
    font = sans_font()
    labels = ["No sessions", "Ready", "Working", "Needs you", "Finished", "Error"]
    # The grab is 430 x 64: six icon cells, each 60 wide, 10 apart, the first at x = 10. Each cell and 5 px either side of it
    # is enlarged to twice its size, given its label, and the six are joined again.
    tiles = []
    for i, label in enumerate(labels):
        tile = stage.root / f"cell-{i}.png"
        magick(stage.out / "panel-raw.png", "-filter", "point", "-resize", "200%", "-crop", f"140x128+{(10 + 70 * i - 5) * 2}+0",
               "+repage", "-background", "#232629", "-gravity", "South", "-splice", "0x44", "-font", font, "-fill", "#c8ced4",
               "-pointsize", "15", "-annotate", "+0+14", label, tile)
        tiles.append(tile)
    magick(*tiles, "+append", "-bordercolor", "#232629", "-border", "10x0", "+repage", IMAGES / "panel-icon.png")

    # the moving pair: working and waiting, one cycle (4 ticks of 160 ms = 640 ms) at 12.5 frames a second
    times = frame_times(log, "panelanim")
    worst = pick_frames(times, 400, 8, 80, stage.root / "seq", "panelanim")
    print(f"  {len(times)} frames grabbed, 8 used, the nearest to its moment by at most {worst} ms")
    for frame in sorted((stage.root / "seq").glob("f*.png")):
        magick(frame, "-filter", "point", "-resize", "400%", frame)
    make_gif(stage.root / "seq", 12.5, IMAGES / "panel-icon.gif", colors=32)


def scene_header(stage, qml):
    stage.write_fake("services.json", json.dumps(SERVICES))
    stage.write_fake("profiles.txt", "\n".join(PROFILES) + "\n")
    font = sans_font()
    strips = []
    # (Keep open and Quiet on?, file name, caption, the sessions)
    for pinned, name, caption, sessions, away in (
            (False, "header-off", "Normal", POPUP_SESSIONS, False),
            (True, "header-on", "Keep open and Quiet switched on (Quiet hides the GPU line)", POPUP_SESSIONS, False),
            (False, "header-long", "Every state at once, with the GPU line: the summary is never cut", WORST_SESSIONS, False),
            (False, "header-away", "Opened after 20 minutes away: what changed, for 15 seconds", POPUP_SESSIONS, True)):
        stage.write_fake("sessions.json", json.dumps(document(sessions, quiet=pinned), ensure_ascii=False))
        stage.write_fake("history.json", json.dumps(history_document(), ensure_ascii=False))
        stage.configure(pinned=pinned, name=name, away=away, now=NOW, style="classic")
        stage.run_qml(qml, "header")
        matte(stage.out / name, stage.out / f"{name}.png")
        strip = stage.root / f"{name}-strip.png"
        magick(stage.out / f"{name}.png", "-crop", "852x78+0+0", "+repage", "-background", "#ffffff00", "-gravity", "North",
               "-splice", "0x30", "-font", font, "-fill", "#7d8590", "-pointsize", "14", "-annotate", "+0+4", caption, strip)
        strips.append(strip)
    magick(*strips, "-append", "+repage", IMAGES / "header.png")


def scene_poses(stage, qml):
    stage.configure()
    stage.run_qml(qml, "poses")
    shutil.copy(stage.out / "poses.png", IMAGES / "poses.png")


SCENES = {
    "popup": scene_popup,
    "styles": scene_styles,
    "compact": scene_compact,
    "history": scene_history,
    "usage": scene_usage,
    "header": scene_header,
    "office": scene_office,
    "stations": scene_stations,
    "sky": scene_sky,
    "panel": scene_panel,
    "poses": scene_poses,
}


def main():
    wanted = sys.argv[1:] or list(SCENES)
    for name in wanted:
        if name not in SCENES:
            die(f"unknown scene '{name}' (scenes: {', '.join(SCENES)})")
    qml = find_tool(QML_CANDIDATES)
    if qml is None:
        die("Qt 6's qml is not installed (looked for: " + ", ".join(QML_CANDIDATES) + ")")
    if not PLASMA5SUPPORT.exists():
        die(f"the plasma5support QML module is missing ({PLASMA5SUPPORT})")
    for tool in ("ffmpeg", "magick"):
        if shutil.which(tool) is None:
            die(f"{tool} is not installed")
    IMAGES.mkdir(parents=True, exist_ok=True)
    for name in wanted:
        print(f"scene {name} ...", flush=True)
        with tempfile.TemporaryDirectory(prefix="clawd-shots-") as tmp:
            SCENES[name](Stage(tmp), qml)
    print("done: " + str(IMAGES))


if __name__ == "__main__":
    main()
