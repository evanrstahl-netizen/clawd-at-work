"""Shared by the tests of `clawd-status usage`: synthetic transcripts and a throw-away state, config and home folder.

Every line written here is invented (nothing is copied from a real transcript). Their shape is what Claude Code 2.1.353 writes:
one JSON object per line, compact; an assistant response is written once for each of its content blocks, every one of
them carrying the response's `message.id` and the same `message.usage`; a compaction is a `system` line with the subtype
`compact_boundary`. A line that carries text of the conversation holds a marker where a test wants to prove the reader never
keeps it.
"""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATUS = ROOT / "bin" / "clawd-status"

SID = "0d2f0000-0000-4000-8000-000000000001"
SID2 = "0d2f0000-0000-4000-8000-000000000002"
SID3 = "0d2f0000-0000-4000-8000-000000000003"
NOW = 1_800_000_000
MODEL = "example-model-large"
SMALL = "example-model-small"
PERSONAL = {"label": "Personal", "color": "#ffe08a"}
WORK = {"label": "Work", "color": "#5aa9e6"}
MARKER = "MARKER-never-keep-9137"


def dumps(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n"


def usage_of(i=0, o=0, r=0, w=0):
    """A usage object, keys in the order Claude Code writes them."""
    return {"input_tokens": i, "cache_creation_input_tokens": w, "cache_read_input_tokens": r, "output_tokens": o,
            "output_tokens_details": {"thinking_tokens": 0}, "server_tool_use": {"web_search_requests": 0},
            "service_tier": "standard", "cache_creation": {"ephemeral_1h_input_tokens": w, "ephemeral_5m_input_tokens": 0},
            "iterations": [{"input_tokens": i, "output_tokens": o, "type": "message"}], "speed": "standard"}


def reply(mid, model=MODEL, i=0, o=0, r=0, w=0, blocks=1, side=False, text="an invented reply"):
    """One assistant response as `blocks` lines (one for each content block, as Claude Code writes it), as one string."""
    out = []
    for n in range(blocks):
        content = [{"type": "text", "text": f"{text} {n}"}] if n < blocks - 1 or blocks == 1 else \
            [{"type": "tool_use", "id": f"toolu_{mid}", "name": "Bash", "input": {"command": f"echo {text}"}}]
        out.append(dumps({
            "parentUuid": None, "isSidechain": side, "type": "assistant", "uuid": f"u-{mid}-{n}", "requestId": f"req_{mid}",
            "message": {"id": mid, "type": "message", "role": "assistant", "model": model, "content": content,
                        "stop_reason": None, "usage": usage_of(i, o, r, w)},
            "timestamp": "2027-01-01T00:00:00.000Z",
        }))
    return "".join(out)


def prompt(text="an invented prompt"):
    return dumps({"type": "user", "isSidechain": False, "message": {"role": "user", "content": text}, "uuid": "u-prompt"})


def tool_result(text="an invented tool output"):
    return dumps({"type": "user", "isSidechain": False, "uuid": "u-result", "toolUseResult": {"stdout": text},
                  "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_x", "content": text}]}})


def boundary():
    return dumps({"type": "system", "subtype": "compact_boundary", "content": "Conversation compacted", "isSidechain": False,
                  "compactMetadata": {"trigger": "auto", "preTokens": 900000, "postTokens": 30000}})


def other_lines():
    """Lines of the kinds a transcript also holds, none of which carries usage."""
    return "".join(dumps(o) for o in [
        {"type": "last-prompt", "lastPrompt": "an invented prompt"}, {"type": "mode", "mode": "normal"},
        {"type": "attachment", "attachment": {"type": "text", "text": "an invented attachment"}},
        {"type": "system", "subtype": "turn_duration", "durationMs": 1234},
        {"type": "file-history-snapshot", "snapshot": {}}, {"type": "ai-title", "aiTitle": "an invented title"},
    ])


class UsageCase(unittest.TestCase):
    """A throw-away state folder (sessions, usage), config folder and home, a folder of transcripts, and `look()`."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.state = self.tmp / "state"
        self.config = self.tmp / "config"
        self.home = self.tmp / "home"
        self.claude = self.tmp / "claude" / "projects" / "-home-user-projects-demo"
        for d in (self.state, self.config, self.home, self.claude, self.state / "sessions"):
            d.mkdir(parents=True)
        self.sessions = self.state / "sessions"
        self.cache = self.state / "usage"
        self.pid = os.getpid()

    # ---- transcripts and sessions ----

    def tpath(self, sid=SID):
        return self.claude / f"{sid}.jsonl"

    def write(self, text, sid=SID):
        path = self.tpath(sid)
        path.write_text(text, encoding="utf-8")
        return path

    def append(self, text, sid=SID):
        with open(self.tpath(sid), "a", encoding="utf-8") as f:
            f.write(text)

    def agent_dir(self, sid=SID):
        d = self.claude / sid / "subagents"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def write_agent(self, text, name="agent-a1", sid=SID):
        path = self.agent_dir(sid) / f"{name}.jsonl"
        path.write_text(text, encoding="utf-8")
        return path

    def session(self, sid=SID, transcript="default", model=MODEL, limit=1000000, account=PERSONAL, pid=None, pid_start=None, **extra):
        """A session file as the hook writes it (only the fields `usage` reads, and the `usage` key)."""
        from tests.test_hook import proc_start
        pid = self.pid if pid is None else pid
        if pid_start is None:
            pid_start = proc_start(pid)
        doc = {"session_id": sid, "cwd": "/home/user/projects/demo", "project": "demo", "state": "working", "activity": "think",
               "detail": "Thinking", "since": NOW - 60, "turn_started": NOW - 60, "subagents": 0, "agents": [], "pid": pid,
               "pid_start": pid_start, "host": "other", "konsole": None, "account": account,
               "usage": {"transcript": str(self.tpath(sid)) if transcript == "default" else transcript, "model": model,
                         "context_limit": limit}}
        doc.update(extra)
        (self.sessions / f"{sid}.json").write_text(json.dumps(doc), encoding="utf-8")
        return doc

    # ---- running it ----

    def env(self, **extra):
        env = {"PATH": os.environ["PATH"], "HOME": str(self.home), "CLAWD_STATE_DIR": str(self.state),
               "CLAWD_CONFIG_DIR": str(self.config), "CLAWD_NOW": str(NOW)}
        env.update(extra)
        return env

    def run_usage(self, *args, timeout=60, **env):
        return subprocess.run([str(STATUS), "usage", *args], capture_output=True, env=self.env(**env), timeout=timeout)

    def look(self, *args, **env):
        """One `clawd-status usage`: exits 0, prints one line of JSON and nothing on stderr. Returns the document."""
        done = self.run_usage(*args, **env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr, b"")
        text = done.stdout.decode("utf-8")
        self.assertTrue(text.endswith("\n") and text.count("\n") == 1, repr(text[:200]))
        return json.loads(text)

    def one(self, doc, sid=SID):
        found = [s for s in doc["sessions"] if s["session_id"] == sid]
        self.assertEqual(len(found), 1, doc)
        return found[0]

    def cache_doc(self, sid=SID):
        return json.loads((self.cache / f"{sid}.json").read_text(encoding="utf-8"))

    def all_state_text(self):
        """Every byte under the state folder that is not the session files, as text: what a look has left behind."""
        out = []
        for path in sorted(self.state.rglob("*")):
            if path.is_file() and self.sessions not in path.parents:
                out.append(path.read_text(encoding="utf-8", errors="replace"))
        return "\n".join(out)

    def prices(self, models, **top):
        doc = dict(top, models=models)
        (self.config / "prices.json").write_text(json.dumps(doc), encoding="utf-8")


def split_tokens(**kw):
    return {"input": kw.get("i", 0), "output": kw.get("o", 0), "cache_read": kw.get("r", 0), "cache_write": kw.get("w", 0)}
