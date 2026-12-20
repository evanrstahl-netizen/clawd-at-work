"""Tests for bin/clawd-status: session files and service probes -> one JSON document for the widget.

Every run uses temp state, config and home folders and a clean environment, so the real folders are never
touched. The service probes (systemctl, nvidia-smi) are the stand-ins in tests/fakebin_status, and the busy and status
commands of the services are small scripts the tests write,
found first on PATH; the real ones are never run.
"""
import fcntl
import json
import os
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATUS = ROOT / "bin" / "clawd-status"
FAKEBIN = ROOT / "tests" / "fakebin_status"
# the services.json that ships with the repo (install.sh copies it); the service tests start from it
EXAMPLE = json.loads((ROOT / "config" / "services.example.json").read_text())

SID = "11111111-2222-4333-8444-555555555555"
T0 = 1_000_000

EMPTY = {"sessions": [], "quiet": False, "history": True, "usage": True, "most_urgent": None, "waiting": 0}
SESSION_KEYS = {
    "session_id", "cwd", "project", "state", "activity", "detail", "since", "turn_started",
    "subagents", "pid", "pid_start", "host", "konsole", "account",
}
RANK = {"waiting": 5, "error": 4, "working": 3, "done": 2, "ready": 1, "idle": 0}

RENDER_UNIT = "render-server-test.service"
RENDER_LINE = f"{RENDER_UNIT} loaded active running [systemd-run] python serve.py --port 8000 (extra) words"
MODEL_UNIT = "model-server-test.scope"
MODEL_LINE = f"{MODEL_UNIT} loaded active running [systemd-run] model-server --model /tmp/m.bin"
NONE = {"services": [], "gpu": None}


def proc_start(pid):
    """Field 22 of /proc/<pid>/stat (the comm field may hold spaces, so split after the last ')')."""
    stat = Path(f"/proc/{pid}/stat").read_text()
    return stat[stat.rindex(")") + 2:].split()[19]


def session(sid=SID, **over):
    """What the hook writes, for this (live) test process, with fields replaced."""
    doc = {
        "session_id": sid, "cwd": "/tmp/work", "project": "work", "state": "working", "activity": "think",
        "detail": "Thinking", "since": T0 - 5, "turn_started": T0 - 5, "subagents": 0,
        "pid": os.getpid(), "pid_start": proc_start(os.getpid()), "host": "other", "konsole": None,
        "account": {"label": "Other", "color": "#c8ced4"},
    }
    doc.update(over)
    return doc


class StatusCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.state = self.tmp / "state"
        self.config = self.tmp / "config"
        self.home = self.tmp / "home"
        for d in (self.state, self.config, self.home):
            d.mkdir()
        self.sessions = self.state / "sessions"
        self.notified = self.state / "notified"
        self.calls_log = self.tmp / "calls.jsonl"

    def env(self, now=T0, path=None, **extra):
        env = {
            "PATH": path or f"{FAKEBIN}:{os.environ['PATH']}",
            "HOME": str(self.home),
            "CLAWD_STATE_DIR": str(self.state),
            "CLAWD_CONFIG_DIR": str(self.config),
            "LC_ALL": "C.UTF-8",
            "FAKE_STATUS_LOG": str(self.calls_log),
        }
        if now is not None:  # None: the script reads the real clock
            env["CLAWD_NOW"] = str(now)
        env.update(extra)
        return env

    def run_status(self, *args, now=T0, path=None, **extra):
        return subprocess.run([str(STATUS), *args], capture_output=True, env=self.env(now, path, **extra), timeout=60)

    def doc(self, *args, now=T0, path=None, **extra):
        """Run clawd-status and return its one JSON document; exit 0, one line, nothing on stderr."""
        done = self.run_status(*args, now=now, path=path, **extra)
        self.assertEqual(done.stderr, b"")
        self.assertEqual(done.returncode, 0)
        self.assertTrue(done.stdout.endswith(b"\n"))
        self.assertEqual(done.stdout.count(b"\n"), 1, "the document must be one line")
        return json.loads(done.stdout)

    def bare_path(self, names, fakes=()):
        """A PATH folder holding only the named real tools (and the named fakes), so nothing else can be started."""
        folder = self.tmp / f"bin{len(list(self.tmp.glob('bin*')))}"
        folder.mkdir()
        for name in names:
            (folder / name).symlink_to(shutil.which(name))
        for name in fakes:
            (folder / name).symlink_to(FAKEBIN / name)
        return str(folder)

    # --- session files ---

    def write_session(self, sid=SID, **over):
        self.sessions.mkdir(parents=True, exist_ok=True)
        doc = session(sid, **over)
        (self.sessions / f"{sid}.json").write_text(json.dumps(doc) + "\n")
        (self.sessions / f".{sid}.lock").write_text("")
        return doc

    def write_rate(self, sid=SID):
        self.notified.mkdir(exist_ok=True)
        (self.notified / sid).write_text(f"{T0 - 100}\n")

    def listed(self, doc):
        return [s["session_id"] for s in doc["sessions"]]

    def calls(self):
        if not self.calls_log.exists():
            return []
        return [json.loads(line) for line in self.calls_log.read_text().splitlines()]


def sid(n):
    return f"00000000-0000-4000-8000-{n:012d}"


class SessionDocument(StatusCase):
    def test_empty_dir(self):
        self.assertEqual(self.doc("sessions"), EMPTY)  # no sessions folder yet
        self.sessions.mkdir()
        self.assertEqual(self.doc("sessions"), EMPTY)
        self.assertEqual(list(self.doc("sessions")), ["sessions", "quiet", "history", "usage", "most_urgent", "waiting"])

    def test_a_session_keeps_the_file_and_gains_the_derived_keys(self):
        written = self.write_session(
            state="working", activity="bash", since=T0 - 42, detail="Bash · ls",
            host="konsole", konsole={"service": ":1.9", "window": "/Windows/2", "session": "/Sessions/5"},
            account={"label": "Work", "color": "#5aa9e6"},
        )
        doc = self.doc("sessions")
        self.assertEqual(len(doc["sessions"]), 1)
        got = doc["sessions"][0]
        self.assertEqual(set(got), SESSION_KEYS | {"station", "rank", "age_s", "agents"})
        self.assertEqual(got["agents"], [])      # a file without records (the previous hook's) has no agents
        for key in SESSION_KEYS:
            self.assertEqual(got[key], written[key], key)
        self.assertEqual((got["station"], got["rank"], got["age_s"]), ("bash", 3, 42))

    def test_done_becomes_idle_after_600s(self):
        for age, state, station, rank in ((599, "done", "done", 2), (600, "idle", "idle", 0), (5000, "idle", "idle", 0)):
            with self.subTest(age=age):
                self.write_session(state="done", activity="none", since=T0 - age)
                got = self.doc("sessions")["sessions"][0]
                self.assertEqual((got["state"], got["station"], got["rank"], got["age_s"]), (state, station, rank, age))

    def test_only_done_ever_becomes_idle(self):
        for state in ("working", "waiting", "error", "ready"):
            with self.subTest(state=state):
                self.write_session(state=state, since=T0 - 5000)
                got = self.doc("sessions")["sessions"][0]
                self.assertEqual((got["state"], got["age_s"]), (state, 5000))

    def test_station_mapping(self):
        # (state, activity, subagents, since age) -> station
        rows = [
            ("working", "think", 0, 5, "think"),
            ("working", "read", 0, 5, "read"),
            ("working", "write", 0, 5, "write"),
            ("working", "bash", 0, 5, "bash"),
            ("working", "web", 0, 5, "web"),
            ("working", "none", 0, 5, "think"),
            ("working", "something-new", 0, 5, "think"),
            ("working", 7, 0, 5, "think"),
            # subagents that are only counted (no records, as in a file from the previous hook) are not in the meeting room:
            # the station follows the session's own activity, as for a session without subagents (see test_hook_agents)
            ("working", "bash", 1, 5, "bash"),
            ("working", "write", 3, 5, "write"),
            ("working", "none", 2, 5, "think"),
            ("waiting", "none", 0, 5, "waiting"),
            ("waiting", "write", 2, 5, "waiting"),
            ("done", "none", 0, 5, "done"),
            ("done", "bash", 1, 5, "done"),
            ("done", "none", 0, 600, "idle"),
            ("error", "none", 0, 5, "error"),
            ("ready", "none", 0, 5, "ready"),
        ]
        for state, activity, subagents, age, station in rows:
            with self.subTest(state=state, activity=activity, subagents=subagents, age=age):
                self.write_session(state=state, activity=activity, subagents=subagents, since=T0 - age)
                self.assertEqual(self.doc("sessions")["sessions"][0]["station"], station)

    def test_sort_by_rank(self):
        # written in no particular order: waiting 5, error 4, working 3, done 2, ready 1, idle 0
        rows = [("done", 10), ("idle", 700), ("working", 10), ("ready", 10), ("error", 10), ("waiting", 10)]
        for n, (state, age) in enumerate(rows):
            self.write_session(sid(n), state="done" if state == "idle" else state, since=T0 - age)
        doc = self.doc("sessions")
        self.assertEqual([s["state"] for s in doc["sessions"]], ["waiting", "error", "working", "done", "ready", "idle"])
        self.assertEqual([s["rank"] for s in doc["sessions"]], [5, 4, 3, 2, 1, 0])
        self.assertTrue(all(s["rank"] == RANK[s["state"]] for s in doc["sessions"]))

    def test_sort_within_a_rank_puts_the_longest_in_its_state_first(self):
        for n, age in enumerate((10, 300, 60)):
            self.write_session(sid(n), state="waiting", since=T0 - age)
        self.assertEqual(self.listed(self.doc("sessions")), [sid(1), sid(2), sid(0)])
        # the same since: by session id, so the order never flickers
        for n in (13, 12, 11):
            self.write_session(sid(n), state="error", since=T0 - 8)
        doc = self.doc("sessions")
        self.assertEqual(self.listed(doc), [sid(1), sid(2), sid(0), sid(11), sid(12), sid(13)])

    def test_most_urgent_and_waiting_count(self):
        self.write_session(sid(1), state="working")
        self.write_session(sid(2), state="waiting")
        self.write_session(sid(3), state="done", since=T0 - 20)
        self.write_session(sid(4), state="waiting", since=T0 - 90)
        doc = self.doc("sessions")
        self.assertEqual((doc["most_urgent"], doc["waiting"]), ("waiting", 2))
        for sub in (sid(2), sid(4)):
            (self.sessions / f"{sub}.json").unlink()
        doc = self.doc("sessions")
        self.assertEqual((doc["most_urgent"], doc["waiting"]), ("working", 0))
        (self.sessions / f"{sid(1)}.json").unlink()
        self.assertEqual(self.doc("sessions")["most_urgent"], "done")

    def test_most_urgent_follows_the_idle_rewrite(self):
        self.write_session(sid(1), state="done", since=T0 - 4000)
        self.assertEqual(self.doc("sessions")["most_urgent"], "idle")
        self.write_session(sid(2), state="ready")
        self.assertEqual(self.doc("sessions")["most_urgent"], "ready")

    def test_quiet_follows_the_flag_file(self):
        self.assertIs(self.doc("sessions")["quiet"], False)
        (self.state / "quiet").write_text("")
        self.assertIs(self.doc("sessions")["quiet"], True)
        self.write_session()
        self.assertIs(self.doc("sessions")["quiet"], True)
        (self.state / "quiet").unlink()
        self.assertIs(self.doc("sessions")["quiet"], False)

    def test_history_follows_the_no_history_file(self):
        # whether the history is on is told here too, so the widget knows before it ever asks for a history (it keeps room for
        # the timeline and the Recently finished line only when it is on)
        self.assertIs(self.doc("sessions")["history"], True)
        (self.state / "no-history").write_text("")
        self.assertIs(self.doc("sessions")["history"], False)
        self.write_session()
        self.assertIs(self.doc("sessions")["history"], False)
        self.assertIs(self.doc("sessions", path=self.bare_path(["jq"]))["history"], False)   # a builtin test, nothing started
        (self.state / "no-history").unlink()
        self.assertIs(self.doc("sessions")["history"], True)

    def test_age_is_never_negative(self):
        self.write_session(since=T0 + 50)
        self.assertEqual(self.doc("sessions")["sessions"][0]["age_s"], 0)

    def test_the_real_clock_is_used_without_clawd_now(self):
        self.write_session(state="done", since=int(time.time()) - 30)
        got = self.doc("sessions", now=None)["sessions"][0]
        self.assertEqual(got["state"], "done")
        self.assertIn(got["age_s"], range(30, 35))

    def test_awkward_strings_survive(self):
        text = 'quote " backslash \\ newline \n tab \t é …   end'
        self.write_session(cwd=text, detail=text, project=text)
        got = self.doc("sessions")["sessions"][0]
        self.assertEqual((got["cwd"], got["detail"], got["project"]), (text, text, text))

    def test_unknown_commands_print_usage_and_exit_2(self):
        for args in ((), ("bogus",), ("sessions", "--gpu"), ("services", "--bogus"), ("services", "--gpu", "x")):
            with self.subTest(args=args):
                done = self.run_status(*args)
                self.assertEqual(done.returncode, 2)
                self.assertEqual(done.stdout, b"")
                self.assertIn(b"usage", done.stderr.lower())


class Pruning(StatusCase):
    def exited_pid(self):
        child = subprocess.Popen(["true"])
        child.wait()
        return child.pid

    def test_prunes_dead_pid(self):
        pids = {"exited": self.exited_pid(), "beyond pid_max": int(Path("/proc/sys/kernel/pid_max").read_text()) + 1}
        for label, pid in pids.items():
            with self.subTest(pid=label):
                self.write_session(sid(1), pid=pid, pid_start="12345")
                self.write_rate(sid(1))
                self.write_session(sid(2))
                self.write_rate(sid(2))
                doc = self.doc("sessions")
                self.assertEqual(self.listed(doc), [sid(2)])
                self.assertEqual(doc["waiting"], 0)
                # the dead one's files are all gone ...
                self.assertFalse((self.sessions / f"{sid(1)}.json").exists())
                self.assertFalse((self.sessions / f".{sid(1)}.lock").exists())
                self.assertFalse((self.notified / sid(1)).exists())
                # ... and the live one's are untouched
                self.assertTrue((self.sessions / f"{sid(2)}.json").exists())
                self.assertTrue((self.sessions / f".{sid(2)}.lock").exists())
                self.assertTrue((self.notified / sid(2)).exists())

    def test_a_dead_session_after_a_live_one_is_still_pruned(self):
        # the process check must not carry anything over from the session before it
        self.write_session(sid(1), state="waiting")
        self.write_session(sid(2), state="working", pid=self.exited_pid())
        self.write_session(sid(3), state="done", pid_start="1")
        doc = self.doc("sessions")
        self.assertEqual(self.listed(doc), [sid(1)])
        self.assertEqual(sorted(p.name for p in self.sessions.iterdir()), [f".{sid(1)}.lock", f"{sid(1)}.json"])

    def test_prunes_reused_pid(self):
        # the pid exists (this process) but it is not the process that wrote the file
        self.write_session(pid_start=str(int(proc_start(os.getpid())) + 1))
        self.write_rate()
        self.assertEqual(self.doc("sessions"), EMPTY)
        self.assertEqual(sorted(p.name for p in self.sessions.iterdir()), [])
        self.assertFalse((self.notified / SID).exists())

    def test_keeps_live_pid(self):
        self.write_session()
        self.write_rate()
        doc = self.doc("sessions")
        self.assertEqual(self.listed(doc), [SID])
        self.assertEqual(sorted(p.name for p in self.sessions.iterdir()), [f".{SID}.lock", f"{SID}.json"])
        self.assertTrue((self.notified / SID).exists())

    def test_without_a_start_time_a_live_pid_is_enough(self):
        # the hook writes "" when it could not read /proc/<pid>/stat
        self.write_session(pid_start="")
        self.assertEqual(self.listed(self.doc("sessions")), [SID])
        self.write_session(pid=self.exited_pid(), pid_start="")
        self.assertEqual(self.doc("sessions"), EMPTY)

    def test_process_name_with_spaces_and_parentheses(self):
        # field 22 must be read after the LAST ")" of the stat line
        exe = self.tmp / "a b) c (d"
        shutil.copy(shutil.which("sleep"), exe)
        child = subprocess.Popen([str(exe), "60"])
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        deadline = time.time() + 5
        while time.time() < deadline and Path(f"/proc/{child.pid}/comm").read_text().strip() != "a b) c (d":
            time.sleep(0.01)
        self.assertEqual(Path(f"/proc/{child.pid}/comm").read_text().strip(), "a b) c (d")
        right = proc_start(child.pid)
        self.write_session(sid(1), pid=child.pid, pid_start=right)
        self.assertEqual(self.listed(self.doc("sessions")), [sid(1)])
        self.write_session(sid(1), pid=child.pid, pid_start=str(int(right) + 1))
        self.assertEqual(self.doc("sessions"), EMPTY)

    def test_prunes_orphan_locks_after_60s(self):
        self.sessions.mkdir()
        old, young, border = (self.sessions / f".{sid(n)}.lock" for n in (1, 2, 3))
        for lock, age in ((old, 61), (young, 59), (border, 60)):
            lock.write_text("")
            os.utime(lock, (T0 - age, T0 - age))
        # a lock whose session file exists stays however old it is
        self.write_session(sid(4))
        os.utime(self.sessions / f".{sid(4)}.lock", (T0 - 5000, T0 - 5000))
        doc = self.doc("sessions")
        self.assertEqual(self.listed(doc), [sid(4)])
        self.assertFalse(old.exists())
        self.assertTrue(young.exists())
        self.assertTrue(border.exists())  # "older than 60 s" means more than 60
        self.assertTrue((self.sessions / f".{sid(4)}.lock").exists())

    def test_a_lock_for_a_pruned_session_goes_with_it_not_by_age(self):
        self.write_session(pid_start="1")
        os.utime(self.sessions / f".{SID}.lock", (T0 - 1, T0 - 1))  # a young lock
        self.doc("sessions")
        self.assertEqual(list(self.sessions.iterdir()), [])

    def test_only_lock_files_of_the_hooks_shape_are_candidates(self):
        self.sessions.mkdir()
        keep = [
            self.sessions / "notes.lock",  # no leading dot
            self.sessions / ".a b.lock",  # not a session id
            self.sessions / f".{sid(1)}.12345.tmp",
            self.sessions / ".hidden",
        ]
        for path in keep:
            path.write_text("")
            os.utime(path, (T0 - 5000, T0 - 5000))
        self.doc("sessions")
        self.assertTrue(all(p.exists() for p in keep))

    def test_corrupt_file_skipped(self):
        self.write_session(sid(1))
        self.write_session(sid(5), state="waiting")
        broken = {
            sid(2): '{"session_id": "x", "state": "work',  # half written, no newline
            sid(3): "",
            sid(4): "[]",
            sid(6): '"text"',
            sid(7): json.dumps(session(sid(7))) + '{"extra":1}',  # two documents
            sid(8): json.dumps({k: v for k, v in session(sid(8)).items() if k != "state"}),
            sid(9): json.dumps(session(sid(9), state="sleeping")),
            sid(10): json.dumps(session(sid(10), since="soon")),
            sid(11): json.dumps(session(sid(11), session_id="someone-else")),
            sid(12): json.dumps({k: v for k, v in session(sid(12)).items() if k != "pid"}),
            sid(13): json.dumps(session(sid(13), pid="12")),
            sid(14): json.dumps(session(sid(14), pid=-4)),
            sid(15): "\x00\x01 not json at all \xff",
        }
        for name, text in broken.items():
            (self.sessions / f"{name}.json").write_text(text, encoding="utf-8", errors="surrogateescape")
        doc = self.doc("sessions")
        self.assertEqual(self.listed(doc), [sid(5), sid(1)])
        self.assertEqual((doc["most_urgent"], doc["waiting"]), ("waiting", 1))
        # what it cannot understand it leaves alone
        for name in broken:
            self.assertTrue((self.sessions / f"{name}.json").exists(), name)

    def test_other_files_are_not_sessions(self):
        self.write_session(sid(1))
        for name in ("notes.json", "a b.json", ".hidden.json", "x.json.bak", f"{sid(2)}.tmp", "sub"):
            path = self.sessions / name
            if name == "sub":
                path.mkdir()
            else:
                path.write_text(json.dumps(session(sid(2))))
        # named like sessions but not files: reading a fifo would block the poll for good
        (self.sessions / f"{sid(3)}.json").mkdir()
        os.mkfifo(self.sessions / f"{sid(4)}.json")
        self.assertEqual(self.listed(self.doc("sessions")), [sid(1)])
        self.assertEqual(len(list(self.sessions.iterdir())), 10)


class StartsNothingSlow(StatusCase):
    """`sessions` runs every second: in the steady state it may start jq and nothing else."""

    def test_steady_state_needs_only_jq(self):
        for n in range(3):
            self.write_session(sid(n), state=("working", "waiting", "done")[n])
        self.write_rate(sid(0))
        path = self.bare_path(["jq"])
        doc = self.doc("sessions", path=path)
        self.assertEqual(self.listed(doc), [sid(1), sid(0), sid(2)])
        self.assertEqual(self.doc("sessions", path=path, now=T0 + 5000)["sessions"][2]["state"], "idle")

    def test_no_session_files_start_nothing_at_all(self):
        self.assertEqual(self.doc("sessions", path=self.bare_path([])), EMPTY)
        self.sessions.mkdir()
        self.assertEqual(self.doc("sessions", path=self.bare_path([])), EMPTY)

    def test_pruning_needs_only_rm_and_stat(self):
        self.write_session(sid(1), pid_start="1")
        self.write_session(sid(2))
        orphan = self.sessions / f".{sid(3)}.lock"
        orphan.write_text("")
        os.utime(orphan, (T0 - 100, T0 - 100))
        doc = self.doc("sessions", path=self.bare_path(["jq", "rm", "stat"]))
        self.assertEqual(self.listed(doc), [sid(2)])
        self.assertEqual(sorted(p.name for p in self.sessions.iterdir()), [f".{sid(2)}.lock", f"{sid(2)}.json"])


# --- what the process tree adds to the hook's picture (the overlay) ---

UP = 500_000.0   # seconds the fake machine has been up at T0 (the fake /proc's uptime file)
SPID = 4242      # the Claude Code process of the sessions in the overlay tests
MCP_PID = 4300   # one of its long-lived children (an MCP server)


def tick(epoch):
    """Field 22 of a stat line (clock ticks since boot) for a process that started at this fake epoch second."""
    return round(UP * 100) + (epoch - T0) * 100


def stat_line(pid, comm, state, ppid, start):
    # fields 1-4, then 17 fields nobody reads (5-21), then the start time (22)
    return f"{pid} ({comm}) {state} {ppid} " + " ".join(["0"] * 17) + f" {start} 0 0\n"


# The script argument of the shell Claude Code starts for a Bash tool call, up to the command, as captured from Claude Code
# 2.1.353 (zsh and bash; only the home folder, the snapshot's name and the guard's folder are made up). What follows is
# `eval '<command>' < /dev/null && pwd -P >| <file>`, the command in single quotes with each ' written as '"'"'.
PRELUDES = {
    "/usr/bin/zsh": "".join([
        'source /home/user/.claude/shell-snapshots/snapshot-zsh-0a1b2c3d4e5f.sh 2>/dev/null || true && ',
        '\\builtin setopt NO_EXTENDED_GLOB NO_BARE_GLOB_QUAL NO_BRACE_CCL NO_MAGIC_EQUAL_SUBST NO_RC_QUOTES NO_EQUALS 2>/dev/null || true && ',
        "{ \\builtin unalias -- 'which'; \\builtin unset -f -- 'which'; } >/dev/null 2>&1 || true && ",
        "{ \\builtin unalias -- 'unsetenv'; \\builtin unset -f -- 'unsetenv'; } >/dev/null 2>&1 || true && ",
        '{ \'eval\' \'case ":${LD_LIBRARY_PATH:-/}:" in *[:\\;[:cntrl:]][!/]*) __cc_lib_rest="${LD_LIBRARY_PATH}:"; __cc_lib_kept=; __cc_lib_drop=; while :; do case "$__cc_lib_rest" in \'"\'"\'\'"\'"\') break;; esac; __cc_lib_size=${#__cc_lib_rest}; __cc_lib_entry="${__cc_lib_rest%%[:;[:cntrl:]]*}"; __cc_lib_rest="${__cc_lib_rest#"$__cc_lib_entry"?}"; case $((${#__cc_lib_rest} < __cc_lib_size)) in 0*) __cc_lib_drop=1; break;; esac; case "$__cc_lib_entry" in /*|\'"\'"\'$ORIGIN\'"\'"\'|\'"\'"\'$ORIGIN/\'"\'"\'*|\'"\'"\'${ORIGIN}\'"\'"\'|\'"\'"\'${ORIGIN}/\'"\'"\'*) __cc_lib_kept="${__cc_lib_kept:+${__cc_lib_kept}:}$__cc_lib_entry";; *) __cc_lib_drop=1;; esac; done; case "$__cc_lib_drop" in \'"\'"\'\'"\'"\') ;; *) ( LD_LIBRARY_PATH= ) 2>/dev/null && ',
        'LD_LIBRARY_PATH="${__cc_lib_kept:-/dev/null/none}";; esac; unset -v __cc_lib_rest __cc_lib_kept __cc_lib_entry __cc_lib_size __cc_lib_drop;; esac\' 2>/dev/null || :; } && ',
        '{ { \\builtin test -x /home/user/.claude/rm-guard/0123456789abcdef0123456789abcdef/rm && ',
        'PATH="/bin:${PATH-}" /home/user/.claude/rm-guard/0123456789abcdef0123456789abcdef/rm -f >/dev/null && ',
        '\\builtin test -x /bin/sh && ',
        '\\builtin export PATH=/home/user/.claude/rm-guard/0123456789abcdef0123456789abcdef"${PATH:+:$PATH}" && ',
        '\\builtin shopt -s checkhash; } 2>/dev/null || :; } && ',
        '',
    ]),
    "/bin/bash": "".join([
        'source /home/user/.claude/shell-snapshots/snapshot-bash-0a1b2c3d4e5f.sh 2>/dev/null || true && ',
        '\\builtin shopt -u extglob failglob 2>/dev/null || true && ',
        "{ \\builtin unalias -- 'which'; \\builtin unset -f -- 'which'; } >/dev/null 2>&1 || true && ",
        "{ \\builtin unalias -- 'unsetenv'; \\builtin unset -f -- 'unsetenv'; } >/dev/null 2>&1 || true && ",
        '{ \'eval\' \'case ":${LD_LIBRARY_PATH:-/}:" in *[:\\;[:cntrl:]][!/]*) __cc_lib_rest="${LD_LIBRARY_PATH}:"; __cc_lib_kept=; __cc_lib_drop=; while :; do case "$__cc_lib_rest" in \'"\'"\'\'"\'"\') break;; esac; __cc_lib_size=${#__cc_lib_rest}; __cc_lib_entry="${__cc_lib_rest%%[:;[:cntrl:]]*}"; __cc_lib_rest="${__cc_lib_rest#"$__cc_lib_entry"?}"; case $((${#__cc_lib_rest} < __cc_lib_size)) in 0*) __cc_lib_drop=1; break;; esac; case "$__cc_lib_entry" in /*|\'"\'"\'$ORIGIN\'"\'"\'|\'"\'"\'$ORIGIN/\'"\'"\'*|\'"\'"\'${ORIGIN}\'"\'"\'|\'"\'"\'${ORIGIN}/\'"\'"\'*) __cc_lib_kept="${__cc_lib_kept:+${__cc_lib_kept}:}$__cc_lib_entry";; *) __cc_lib_drop=1;; esac; done; case "$__cc_lib_drop" in \'"\'"\'\'"\'"\') ;; *) ( LD_LIBRARY_PATH= ) 2>/dev/null && ',
        'LD_LIBRARY_PATH="${__cc_lib_kept:-/dev/null/none}";; esac; unset -v __cc_lib_rest __cc_lib_kept __cc_lib_entry __cc_lib_size __cc_lib_drop;; esac\' 2>/dev/null || :; } && ',
        '{ { \\builtin test -x /home/user/.claude/rm-guard/0123456789abcdef0123456789abcdef/rm && ',
        'PATH="/bin:${PATH-}" /home/user/.claude/rm-guard/0123456789abcdef0123456789abcdef/rm -f >/dev/null && ',
        '\\builtin test -x /bin/sh && ',
        '\\builtin export PATH=/home/user/.claude/rm-guard/0123456789abcdef0123456789abcdef"${PATH:+:$PATH}" && ',
        '\\builtin shopt -s checkhash; } 2>/dev/null || :; } && ',
        '',
    ]),
}


def wrapper(command, shell="/usr/bin/zsh"):
    """The command line of the Bash tool's shell for this command, as Claude Code starts it."""
    quoted = "'" + command.replace("'", "'\"'\"'") + "'"
    return [shell, "-c", f"{PRELUDES[shell]}eval {quoted} < /dev/null && pwd -P >| /tmp/claude-1a2b-cwd"]


def shown(command):
    """What the hook writes as the detail of a permission prompt for this Bash command: the line breaks and blanks folded
    into single spaces, then cut to 80 characters (79 and an ellipsis)."""
    detail = "Wants to run Bash: " + " ".join(command.split())
    return detail if len(detail) <= 80 else detail[:79] + "\u2026"


class RawNumber:
    """A number written into a session file as its own text (json.dumps cannot write 1e400 or 4e18 the way a hand does)."""

    def __init__(self, text):
        self.text = text


class FakeProc:
    """A folder laid out like /proc (what CLAWD_PROC_DIR points the script at): `uptime` and, per process, `stat`,
    `cmdline` and `task/<pid>/children`."""

    def __init__(self, root):
        self.root = root
        self.parents = {}
        root.mkdir()
        self.set_uptime(UP)

    def set_uptime(self, seconds):
        (self.root / "uptime").write_text(f"{seconds:.2f} {seconds * 3:.2f}\n")

    def add(self, pid, start, parent=None, comm="zsh", state="S", args=None, listed=True, thread=None):
        """A process. `thread`: the thread of the parent that lists it (the parent's own pid, the main thread, by default)."""
        self.parents[pid] = (parent, thread or parent) if listed else None
        folder = self.root / str(pid)
        (folder / "task" / str(pid)).mkdir(parents=True, exist_ok=True)
        (folder / "stat").write_text(stat_line(pid, comm, state, parent or 1, start))
        children = folder / "task" / str(pid) / "children"
        if not children.exists():
            children.write_text("")
        (folder / "comm").write_text(comm + "\n")
        if args is not None:
            (folder / "cmdline").write_bytes(b"".join(a.encode() + b"\0" for a in args))
        if parent is not None and listed:
            self.list_children(parent)

    def list_children(self, parent):
        """Rewrite the lists of children of the parent's threads from what has been added (and not removed) under it."""
        threads = {parent}
        for q in self.parents.values():
            if q is not None and q[0] == parent:
                threads.add(q[1])
        for thread in threads:
            kids = [p for p, q in self.parents.items() if q == (parent, thread)]
            folder = self.root / str(parent) / "task" / str(thread)
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "children").write_text("".join(f"{p} " for p in kids))

    def remove(self, pid):
        """The process is gone: its folder and its place in its parent's list."""
        entry = self.parents.pop(pid, None)
        shutil.rmtree(self.root / str(pid))
        if entry is not None:
            self.list_children(entry[0])


class Overlay(StatusCase):
    """The hook cannot see a prompt being approved or a turn being interrupted. `clawd-status` looks at the Claude Code
    process's children (and at when the hook last wrote the session file) and corrects what it reports, never the file."""

    def setUp(self):
        super().setUp()
        self.build_proc()

    def build_proc(self):
        self.proc = FakeProc(self.tmp / "proc")
        self.claude_start = tick(T0 - 100_000)
        self.proc.add(SPID, self.claude_start, parent=None, comm="claude")
        # an MCP server: started with the session, so long before any prompt
        self.proc.add(MCP_PID, tick(T0 - 99_990), parent=SPID, comm="node-MainThread", args=["node", "/opt/mcp/server.js"])

    def reset(self):
        """Back to the start of the test: no session files, a fresh fake /proc."""
        shutil.rmtree(self.sessions, ignore_errors=True)
        shutil.rmtree(self.proc.root)
        self.build_proc()

    def put(self, sid_=SID, mtime=None, **over):
        """A session of the fake Claude Code process; `mtime` is when the hook last wrote it (None: not set)."""
        doc = self.write_session(sid_, pid=SPID, pid_start=str(self.claude_start), **over)
        if mtime is not None:
            os.utime(self.sessions / f"{sid_}.json", (mtime, mtime))
        return doc

    def status(self, now=T0, **extra):
        return self.doc("sessions", now=now, CLAWD_PROC_DIR=str(self.proc.root), **extra)

    def one(self, **extra):
        got = self.status(**extra)["sessions"]
        self.assertEqual(len(got), 1)
        return got[0]

    def ask(self, command="git push origin main", since=T0 - 100, sid_=SID, **over):
        """A session waiting on a Bash prompt, as the hook writes it."""
        return self.put(sid_, state="waiting", activity="none", detail=shown(command), since=since, waiting_agent="", **over)

    def run_bash(self, command, started, pid=5001, **kw):
        self.proc.add(pid, started, parent=SPID, args=wrapper(command), **kw)

    def busy(self, detail="Bash · sleep 40", activity="bash", mtime=T0 - 120, **over):
        """A session the hook last saw starting a tool, `mtime` being that moment."""
        fields = {"state": "working", "activity": activity, "detail": detail, "since": mtime - 100, "turn_started": mtime - 100}
        fields.update(over)
        return self.put(mtime=mtime, **fields)

    def assertUnchanged(self, got, state):
        self.assertEqual(got["state"], state)
        for key in ("state_source", "hook_state", "inferred", "stale", "stale_s"):
            self.assertNotIn(key, got)

    # --- a prompt that was approved ---

    def test_an_approved_bash_command_that_is_running_shows_as_working(self):
        written = self.ask()
        self.run_bash("git push origin main", tick(T0 - 60))
        got = self.one()
        self.assertEqual((got["state"], got["activity"], got["station"], got["rank"]), ("working", "bash", "bash", 3))
        self.assertEqual((got["state_source"], got["hook_state"], got["inferred"]), ("inferred", "waiting", "approved"))
        self.assertEqual(got["detail"], "Running Bash: git push origin main")
        # the state shown began when the command's shell was first seen, not when the prompt did (which is the hook's)
        self.assertEqual((got["since"], got["age_s"], got["hook_since"]), (T0, 0, T0 - 100))
        self.assertEqual(self.one(now=T0 + 3)["age_s"], 3)
        # what the hook wrote is not touched
        self.assertEqual(json.loads((self.sessions / f"{SID}.json").read_text()), written)

    def test_the_overlay_never_writes_to_the_session_file(self):
        self.ask()
        self.run_bash("git push origin main", tick(T0 - 60))
        path = self.sessions / f"{SID}.json"
        os.utime(path, (T0 - 90, T0 - 90))
        before = (path.read_bytes(), path.stat().st_mtime_ns, sorted(p.name for p in self.sessions.iterdir()))
        self.assertEqual(self.one()["state"], "working")
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns, sorted(p.name for p in self.sessions.iterdir())), before)

    # The shell of an approved command is gone the moment the command ends, but the hook needs a few tens of milliseconds
    # to write what the end fires (PostToolUse): a poll in between would show the prompt again for a second. So the verdict
    # is kept for 5 s after the last time the shell was seen, in $CLAWD_STATE_DIR/approved/<session id>: "<since> <first seen>
    # <last seen> <the command as the prompt shows it>". It holds for that prompt (its since and its command) and no other.

    def memory(self, sid_=SID):
        return self.state / "approved" / sid_

    def remembered(self, command="git push origin main", since=T0 - 100, first=T0, seen=T0):
        return f"{since} {first} {seen} {shown(command)[len('Wants to run Bash: '):]}\n"

    def forget(self):
        """Wipe what the last runs remembered, so that a test can ask the same question again."""
        shutil.rmtree(self.state / "approved", ignore_errors=True)

    def test_the_verdict_holds_for_5_seconds_after_the_command_ends(self):
        self.ask()
        self.run_bash("git push origin main", tick(T0 - 50))
        self.assertEqual(self.one()["state"], "working")
        self.assertEqual(self.memory().read_text(), self.remembered())
        self.proc.remove(5001)
        for later, state in ((1, "working"), (5, "working"), (6, "waiting"), (60, "waiting")):
            with self.subTest(later=later):
                got = self.one(now=T0 + later)
                self.assertEqual(got["state"], state)
                if state == "working":
                    self.assertEqual((got["inferred"], got["detail"]), ("approved", "Running Bash: git push origin main"))
                    self.assertEqual((got["since"], got["age_s"]), (T0, later))   # held: the age still counts from the first sight
                else:
                    self.assertUnchanged(got, "waiting")
        # holding is not seeing: it does not renew itself
        self.assertEqual(self.memory().read_text(), self.remembered())

    def test_seeing_the_shell_again_renews_the_hold(self):
        self.ask()
        self.run_bash("git push origin main", tick(T0 - 50))
        self.assertEqual(self.one()["state"], "working")
        self.assertEqual(self.one(now=T0 + 4)["state"], "working")
        self.assertEqual(self.memory().read_text(), self.remembered(seen=T0 + 4))   # the first sight stays the first

    def test_the_hold_is_for_that_prompt_only(self):
        self.ask(since=T0 - 100)
        self.run_bash("git push origin main", tick(T0 - 50))
        self.assertEqual(self.one()["state"], "working")
        self.proc.remove(5001)
        # the next prompt of the session began later, so the memory of the one before does not apply
        self.ask(since=T0 - 1)
        self.assertUnchanged(self.one(now=T0 + 1), "waiting")
        # nor does it apply to a session that did not have the shell
        self.ask(sid_=sid(2), since=T0 - 100)
        got = {s["session_id"]: s["state"] for s in self.status(now=T0 + 1)["sessions"]}
        self.assertEqual(got[sid(2)], "waiting")

    def test_the_hold_needs_the_process_to_be_the_same(self):
        self.ask()
        self.run_bash("git push origin main", tick(T0 - 50))
        self.assertEqual(self.one()["state"], "working")
        self.proc.remove(5001)
        self.write_session(state="waiting", pid=SPID, pid_start=str(self.claude_start + 1), since=T0 - 100,
                           detail="Wants to run Bash: git push origin main")
        self.assertEqual(self.status(now=T0 + 1), EMPTY)

    def test_a_damaged_memory_is_no_memory(self):
        self.ask()
        self.memory().parent.mkdir()
        good = self.remembered(first=T0 - 3, seen=T0 - 3)
        self.memory().write_text(good)
        self.assertEqual(self.one(now=T0)["state"], "working")   # the memory above is a good one
        for text in ("", "garbage", f"{T0 - 100}", f"{T0 - 100} soon", f"{T0 + 50} {T0}", f"{T0 - 100} {T0 + 3}", "\x00\x01 \xff",
                     good.replace(f" {T0 - 3} {T0 - 3} ", f" {T0 - 3} {T0 + 1} "),    # seen in the future
                     good.replace(f" {T0 - 3} {T0 - 3} ", f" {T0 - 2} {T0 - 3} "),    # first after seen
                     good.replace(f" {T0 - 3} {T0 - 3} ", " 1e30 99999999999999999999 "),
                     good.replace("git push", "git pull"),                                # another command
                     good.rstrip("\n"), good.replace(f"{T0 - 100} ", "", 1)):
            with self.subTest(text=text):
                self.memory().write_bytes(text.encode("latin-1"))
                self.assertUnchanged(self.one(now=T0), "waiting")
        self.memory().unlink()
        self.memory().mkdir()   # a folder where the file should be
        self.assertUnchanged(self.one(now=T0), "waiting")

    def test_nothing_is_written_without_evidence(self):
        self.ask()
        self.put(sid(2), state="working", activity="think", detail="Thinking", since=T0 - 5)
        self.status()
        self.assertFalse((self.state / "approved").exists())

    def test_the_memory_goes_with_the_session(self):
        self.ask()
        self.run_bash("git push origin main", tick(T0 - 50))
        self.assertEqual(self.one()["state"], "working")
        self.assertTrue(self.memory().exists())
        self.write_session(state="waiting", pid=SPID, pid_start=str(self.claude_start + 1), since=T0 - 100)
        self.assertEqual(self.status(), EMPTY)
        self.assertFalse(self.memory().exists())

    def test_the_memory_of_a_session_that_ended_is_cleared_away(self):
        # the hook deletes the session's file when the session ends, and knows nothing of the memory
        self.ask()
        self.run_bash("git push origin main", tick(T0 - 50))
        self.assertEqual(self.one()["state"], "working")
        folder = self.state / "approved"
        (folder / "notes.txt").write_text("x")       # not a session id's shape: not ours
        (folder / "a b").write_text("x")
        (folder / sid(7)).write_text("1 1 1 x\n")    # a session with no file
        self.assertEqual(self.one()["state"], "working")
        self.assertEqual(sorted(p.name for p in folder.iterdir()), sorted(["notes.txt", "a b", SID]))
        (self.sessions / f"{SID}.json").unlink()
        self.assertEqual(self.status(), EMPTY)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), sorted(["notes.txt", "a b"]))

    def test_a_linked_approved_folder_is_not_swept_not_read_and_not_written(self):
        # the folder of the memory is ours or it is nothing: a link to another folder is not followed, so nothing there is
        # deleted (the sweep of the memories of sessions that are gone, nor the memory of a session found dead), read or written
        elsewhere = self.tmp / "elsewhere-approved"
        elsewhere.mkdir()
        (elsewhere / sid(7)).write_text("1 1 1 x\n")                # the name of a session that has no file
        (elsewhere / sid(8)).write_text("1 1 1 x\n")                # the name of a session whose process is gone, below
        (self.state / "approved").symlink_to(elsewhere)
        self.write_session(sid(8), pid=self.exited_pid(), pid_start="1")
        self.assertEqual(self.status(), EMPTY)
        self.assertEqual(sorted(p.name for p in elsewhere.iterdir()), sorted([sid(7), sid(8)]))
        self.assertEqual((elsewhere / sid(7)).read_text(), "1 1 1 x\n")
        # a prompt whose command runs: the approval is seen, and nothing is remembered through the link
        self.ask()
        self.run_bash("git push origin main", tick(T0 - 50))
        self.assertEqual(self.one()["state"], "working")
        self.assertEqual(sorted(p.name for p in elsewhere.iterdir()), sorted([sid(7), sid(8)]))
        # and a memory that is only there through the link holds nothing: with the command gone it is `waiting` again
        (elsewhere / SID).write_text(self.remembered(first=T0 - 3, seen=T0 - 3))
        self.proc.remove(5001)
        self.assertEqual(self.one()["state"], "waiting")

    def test_a_state_folder_that_cannot_be_written_still_shows_the_approval(self):
        self.ask()
        self.run_bash("git push origin main", tick(T0 - 50))
        self.state.chmod(0o500)
        self.addCleanup(self.state.chmod, 0o700)
        self.sessions.chmod(0o700)
        got = self.status()["sessions"][0]
        self.assertEqual(got["state"], "working")
        self.assertFalse((self.state / "approved").exists())

    def test_without_the_command_running_it_stays_waiting(self):
        self.ask()
        self.assertUnchanged(self.one(), "waiting")
        # the MCP server and a hook that is still running are not the command
        self.proc.add(5002, tick(T0 - 60), parent=SPID, comm="notify-hook", args=["/bin/bash", "/opt/hooks/notify.sh"])
        self.proc.add(5003, tick(T0 - 60), parent=SPID, comm="sh", args=["/bin/sh", "-c", "git push origin main"])
        self.assertUnchanged(self.one(), "waiting")

    def test_the_command_must_have_started_after_the_prompt(self):
        self.ask(since=T0 - 100)
        # one second of margin on top of the second `since` fell in: tick(since + 2) is the earliest start that counts
        for start, state in ((tick(T0 - 200), "waiting"), (tick(T0 - 100), "waiting"), (tick(T0 - 98) - 1, "waiting"),
                             (tick(T0 - 98), "working"), (tick(T0 - 5), "working")):
            with self.subTest(start=start - tick(T0 - 100)):
                self.proc.add(5001, start, parent=SPID, args=wrapper("git push origin main"))
                self.assertEqual(self.one()["state"], state)

    def test_a_command_started_before_the_prompt_is_not_the_one_asked_for(self):
        # an earlier `git` still running in the background must not hide the prompt for the next one
        self.ask()
        self.run_bash("git log", tick(T0 - 300))
        self.assertUnchanged(self.one(), "waiting")

    def test_a_sibling_that_shares_a_first_word_is_not_the_command(self):
        # a parallel subagent's read-only command, or an earlier one, must not stand for the command that is asked about
        for asked, other in (("cd /repo && rm -rf build", "cd /repo && pytest -q"),
                             ("git push --force origin main", "git log --oneline"),
                             ("rm -rf build", "rm -rf build-cache"),         # the asked command is the beginning of it
                             ("make test", "make"),                          # the other is the beginning of the asked one
                             ("npm test -- --watch", "npm run build"),
                             ("cargo test", "cargo")):
            with self.subTest(asked=asked, other=other):
                self.forget()
                self.ask(asked)
                self.run_bash(other, tick(T0 - 50))
                self.assertUnchanged(self.one(), "waiting")
                self.assertFalse((self.state / "approved").exists())

    def test_the_command_is_found_among_others(self):
        self.ask("cd /repo && rm -rf build")
        self.run_bash("cd /repo && pytest -q", tick(T0 - 50), pid=5001)
        self.run_bash("git log --oneline", tick(T0 - 40), pid=5002)
        self.assertUnchanged(self.one(), "waiting")
        self.run_bash("cd /repo && rm -rf build", tick(T0 - 30), pid=5003)
        self.assertEqual(self.one()["state"], "working")

    def test_a_sibling_does_not_renew_the_hold(self):
        self.ask("git push origin main")
        self.run_bash("git push origin main", tick(T0 - 50))
        self.assertEqual(self.one()["state"], "working")
        self.proc.remove(5001)
        self.run_bash("git log --oneline", tick(T0 - 1), pid=5002)     # a subagent's command, same first word
        for later, state in ((1, "working"), (4, "working"), (6, "waiting"), (9, "waiting")):
            with self.subTest(later=later):
                self.assertEqual(self.one(now=T0 + later)["state"], state)
        self.assertEqual(self.memory().read_text(), self.remembered())

    def test_the_whole_command_is_compared_up_to_the_cut(self):
        long = "cd /home/user/projects/demo && python3 -m pytest tests/unit -q -x --maxfail=3 -k sampler && echo done"
        self.assertTrue(shown(long).endswith("…"))
        self.ask(long)
        cut = shown(long)[len("Wants to run Bash: "):-1]
        self.assertEqual(len(cut), 60)
        for other, state in ((long, "working"),
                             (cut + " and a tail the prompt does not show", "working"),   # what the prompt cannot tell apart
                             (cut[:-1] + "!", "waiting"),                                  # differs inside the shown part
                             (cut[:40], "waiting"),                                        # shorter than what is shown
                             ("cd /home/user/projects/demo && git status", "waiting")):
            with self.subTest(other=other):
                self.forget()
                self.proc.add(5001, tick(T0 - 50), parent=SPID, args=wrapper(other))
                self.assertEqual(self.one()["state"], state)

    def test_only_a_detail_of_the_length_the_hook_cuts_to_is_a_cut_one(self):
        # the hook cuts a longer detail to 79 characters and an ellipsis: 80 in all, and no other length is a cut
        for length, other, state in ((79, "a" * 59 + "\u2026", "working"), (79, "a" * 59 + "bc", "waiting"),
                                     (81, "a" * 61 + "\u2026", "working"), (81, "a" * 61 + "bc", "waiting"),
                                     (80, "a" * 60 + "bc", "working"), (80, "a" * 59, "waiting"), (80, "a" * 60, "working")):
            with self.subTest(length=length, other=other[-3:]):
                self.forget()
                detail = "Wants to run Bash: " + "a" * (length - len("Wants to run Bash: ") - 1) + "\u2026"
                self.assertEqual(len(detail), length)
                self.put(state="waiting", activity="none", detail=detail, since=T0 - 100, waiting_agent="")
                self.proc.add(5001, tick(T0 - 50), parent=SPID, args=wrapper(other))
                self.assertEqual(self.one()["state"], state)

    def test_blanks_and_line_breaks_are_folded_as_the_hook_folds_them(self):
        for command in ("python3 - <<EOF\nprint(1)\nEOF", "make   -j8\t all", "  ls  -la \n", "echo a\r\nb", "a\n\n\nb"):
            with self.subTest(command=command):
                self.forget()
                self.ask(command)
                self.run_bash(command, tick(T0 - 50))
                self.assertEqual(self.one()["state"], "working")

    def test_quotes_in_the_command_are_taken_out_of_the_wrapper(self):
        for command in ("echo 'hello world' && sleep 30", "'git' push", "grep -e '' file", "echo \"it's\" 'a'\"'\"'b'",
                        "printf '%s' ''''", "''"):
            with self.subTest(command=command):
                self.forget()
                self.ask(command)
                self.run_bash(command, tick(T0 - 50))
                self.assertEqual(self.one()["state"], "working")
        # the same text with the quotes left out is another command
        self.forget()
        self.ask("echo 'hi'")
        self.run_bash("echo hi", tick(T0 - 50))
        self.assertUnchanged(self.one(), "waiting")

    def test_both_shells_the_bash_tool_uses_are_understood(self):
        self.ask("echo 'it is' && sleep 5")
        self.proc.add(5001, tick(T0 - 50), parent=SPID, comm="bash", args=wrapper("echo 'it is' && sleep 5", "/bin/bash"))
        self.assertEqual(self.one()["state"], "working")

    def test_a_command_line_of_another_shape_is_no_evidence(self):
        good = wrapper("git push origin main")
        script = good[2]
        shapes = {
            "no eval": [good[0], "-c", script.replace("&& eval '", "&& exec '")],
            "no anchor before eval": [good[0], "-c", script.replace("&& eval '", "; eval '")],
            "no end of the command": [good[0], "-c", script.replace("' < /dev/null && pwd -P >| /tmp/claude-1a2b-cwd", "")],
            "not a script argument": [good[0], "-lc", "git push origin main"],
            "only a name": [good[0]],
            "an earlier eval that is not it": [good[0], "-c", script.replace("&& eval '", "&& eval 'true' && eval '")],
            "an unterminated quote": [good[0], "-c", script.replace("main' < /dev/null", "main < /dev/null")],
        }
        self.ask()
        for label, args in shapes.items():
            with self.subTest(label):
                self.forget()
                self.proc.add(5001, tick(T0 - 50), parent=SPID, args=args)
                self.assertUnchanged(self.one(), "waiting")
        # not a shell, whatever it carries
        self.forget()
        self.proc.add(5001, tick(T0 - 50), parent=SPID, comm="python3", args=good)
        self.assertUnchanged(self.one(), "waiting")
        # not text: a stray byte inside the shown part makes it another command
        self.forget()
        raw = b"\0".join(a.encode() for a in good).replace(b"git push", b"git pu\xffsh") + b"\0"
        self.proc.add(5001, tick(T0 - 50), parent=SPID, args=good)
        (self.proc.root / "5001" / "cmdline").write_bytes(raw)
        self.assertUnchanged(self.one(), "waiting")

    def test_the_end_of_the_command_is_the_wrappers_own_and_the_last_one(self):
        # a command that holds ` < /dev/null` after a quote is written '"'"' < /dev/null...: the first end is inside it
        prompt = "echo a'\"'\""
        sibling = "echo a' < /dev/null; rm -rf build"
        self.assertIn("' < /dev/null", wrapper(sibling)[2].split("&& eval ")[1].rsplit("' < /dev/null", 1)[0])
        self.ask(prompt)
        self.run_bash(sibling, tick(T0 - 50))
        self.assertUnchanged(self.one(), "waiting")                    # (a) a sibling stopping early must not match
        self.forget()
        # the last of the case: a command that holds the wrapper's own tail, `' < /dev/null && pwd -P >| x`, and so has an end that
        # looks like the real one in front of the real one (the first end would leave `x' < /dev/null && ...` for a file name)
        for command in ("echo 'x' < /dev/null", "grep -c 'a' < /dev/null; echo done", "cat < /dev/null' < /dev/null", prompt,
                        "echo a' < /dev/null && pwd -P >| x"):
            with self.subTest(command=command):                         # (b) the real command is still recognised
                self.forget()
                self.ask(command)
                self.run_bash(command, tick(T0 - 50))
                self.assertEqual(self.one()["state"], "working")

    def test_the_tail_after_the_command_has_to_be_the_wrappers_own(self):
        good = wrapper("git push origin main")
        script = good[2]
        tail = "' < /dev/null && pwd -P >| /tmp/claude-1a2b-cwd"
        assert script.endswith(tail)
        shapes = {
            "another redirection": script[:-len(tail)] + "' < /dev/null && echo done",
            "no pwd": script[:-len(tail)] + "' < /dev/null",
            "another file argument": script[:-len(tail)] + "' < /dev/null && pwd -P >| /tmp/a b",
            "a quote in the file": script[:-len(tail)] + "' < /dev/null && pwd -P >| /tmp/a'b",
            "no file": script[:-len(tail)] + "' < /dev/null && pwd -P >| ",
            "more after the file": script + " && rm -rf /tmp/x",
        }
        self.ask()
        for label, text in shapes.items():
            with self.subTest(label):
                self.forget()
                self.proc.add(5001, tick(T0 - 50), parent=SPID, args=[good[0], "-c", text])
                self.assertUnchanged(self.one(), "waiting")
        self.forget()
        self.proc.add(5001, tick(T0 - 50), parent=SPID, args=good)       # and the real one
        self.assertEqual(self.one()["state"], "working")

    def test_only_the_third_argument_is_the_script(self):
        good = wrapper("git push origin main")
        script = good[2]
        cut = script.index("&& eval '")
        shapes = {
            "the script as a fourth argument": [good[0], "-c", "true", script],
            "the script in two arguments": [good[0], "-c", script[:cut], script[cut:]],
            "another option": [good[0], "-lc", script],
            "no option": [good[0], script],
            "the option last": [good[0], script, "-c"],
            "an argument after the script": [good[0], "-c", script, "extra"],     # exactly three arguments, as captured
            "options before the script": [good[0], "-l", "-c", script],
        }
        self.ask()
        for label, args in shapes.items():
            with self.subTest(label):
                self.forget()
                self.proc.add(5001, tick(T0 - 50), parent=SPID, args=args)
                self.assertUnchanged(self.one(), "waiting")

    def test_a_literal_ellipsis_ends_a_prompt_that_was_not_cut(self):
        # the hook cuts a detail to 80 characters with an ellipsis; a short command that ends in one is just that command
        asked = "echo hello there fri…"
        self.assertLess(len(shown(asked)), 80)
        for other, state in (("echo hello there fri; rm -rf build", "waiting"), ("echo hello there fri", "waiting"),
                             ("echo hello there fri…", "working"), ("echo hello there fri… and more", "waiting")):
            with self.subTest(other=other):
                self.forget()
                self.ask(asked)
                self.proc.add(5001, tick(T0 - 50), parent=SPID, args=wrapper(other))
                self.assertEqual(self.one()["state"], state)
        # a detail of any other length that ends in one is no different: only 80 characters is a cut
        long = "echo " + "a" * 100
        self.assertEqual(len(shown(long)), 80)
        for other, state in ((long, "working"), (long + "b", "working"), ("echo " + "a" * 40, "waiting")):
            with self.subTest(cut=other[:12], length=len(other)):
                self.forget()
                self.ask(long)
                self.proc.add(5001, tick(T0 - 50), parent=SPID, args=wrapper(other))
                self.assertEqual(self.one()["state"], state)

    def test_a_hold_file_that_is_not_a_plain_file_is_never_opened(self):
        self.ask()
        self.run_bash("git push origin main", tick(T0 - 50))
        folder = self.state / "approved"
        folder.mkdir()
        elsewhere = self.tmp / "elsewhere"
        for kind in ("fifo", "symlink", "dangling symlink", "directory"):
            with self.subTest(kind):
                shutil.rmtree(folder / SID, ignore_errors=True)
                (folder / SID).unlink(missing_ok=True)
                elsewhere.unlink(missing_ok=True)
                if kind == "fifo":
                    os.mkfifo(folder / SID)
                elif kind == "symlink":
                    elsewhere.write_text(self.remembered(first=T0 - 3, seen=T0 - 3))
                    (folder / SID).symlink_to(elsewhere)
                elif kind == "dangling symlink":
                    (folder / SID).symlink_to(elsewhere)
                else:
                    (folder / SID).mkdir()
                # with the shell there it is told so, and nothing is written through the link or into the pipe
                done = self.run_status("sessions", now=T0, CLAWD_PROC_DIR=str(self.proc.root))
                self.assertEqual((done.returncode, done.stderr), (0, b""))
                self.assertEqual(json.loads(done.stdout)["sessions"][0]["state"], "working")
                self.assertEqual(elsewhere.read_text() if kind == "symlink" else None,
                                 self.remembered(first=T0 - 3, seen=T0 - 3) if kind == "symlink" else None)
                self.assertFalse(elsewhere.exists() and kind == "dangling symlink")
                # and with no shell, a hold that is not a plain file holds nothing (and does not hang the poll)
                self.proc.remove(5001)
                done = self.run_status("sessions", now=T0 + 1, CLAWD_PROC_DIR=str(self.proc.root))
                self.assertEqual((done.returncode, done.stderr), (0, b""))
                self.assertEqual(json.loads(done.stdout)["sessions"][0]["state"], "waiting")
                self.run_bash("git push origin main", tick(T0 - 50))

    def test_a_list_of_children_is_not_read_to_the_end(self):
        listing = self.proc.root / str(SPID) / "task" / str(SPID) / "children"
        for label, text in (("fifty thousand", " ".join(str(10_000 + n) for n in range(50_000)) + " "),
                            ("a single huge word", "1" * 400_000), ("sixty-five", " ".join(str(6000 + n) for n in range(65)) + " ")):
            with self.subTest(label):
                self.reset()
                self.forget()
                self.ask("make")
                self.run_bash("make", tick(T0 - 40))
                listing = self.proc.root / str(SPID) / "task" / str(SPID) / "children"
                listing.write_text(text + "5001 ")
                started = time.monotonic()
                self.assertUnchanged(self.one(), "waiting")
                self.assertLess(time.monotonic() - started, 1.5, label)

    def test_a_working_session_is_not_judged_on_a_list_that_is_too_long(self):
        self.busy()
        (self.proc.root / str(SPID) / "task" / str(SPID) / "children").write_text(" ".join(str(10_000 + n) for n in range(50_000)))
        started = time.monotonic()
        self.assertUnchanged(self.one(), "working")
        self.assertLess(time.monotonic() - started, 1.5)

    def test_the_second_check_of_the_process_on_the_interrupted_and_stale_paths(self):
        # the pid changes hands between the look at the process and the verdict (the list of children is a pipe, written
        # after the stat line is rewritten): nothing may be reported, though no child of this turn is there
        for label, fields, state in (("a Bash tool", dict(), "idle"),
                                     ("thinking", dict(detail="Thinking", activity="think", mtime=T0 - 900), "working")):
            for swap in (True, False):
                with self.subTest(label, pid_changes_hands=swap):
                    self.reset()
                    self.busy(**fields)
                    listing = self.proc.root / str(SPID) / "task" / str(SPID) / "children"
                    stat_file = self.proc.root / str(SPID) / "stat"
                    listing.unlink()
                    os.mkfifo(listing)

                    def feed():
                        with open(listing, "w") as pipe:
                            if swap:
                                stat_file.write_text(stat_line(SPID, "claude", "S", 1, self.claude_start + 1))
                            pipe.write(f"{MCP_PID} ")

                    worker = threading.Thread(target=feed)
                    worker.start()
                    try:
                        got = self.one()
                    finally:
                        worker.join(10)
                    if swap:
                        self.assertUnchanged(got, "working")
                    elif state == "idle":
                        self.assertEqual((got["state"], got["inferred"]), ("idle", "interrupted"))
                    else:
                        self.assertIs(got.get("stale"), True)

    def test_a_command_line_of_120_kilobytes_is_read_in_a_blink(self):
        command = "echo " + "x" * 120_000
        self.ask(command)
        self.run_bash(command, tick(T0 - 50))
        started = time.monotonic()
        self.assertEqual(self.one()["state"], "working")
        self.assertLess(time.monotonic() - started, 1.5)
        # the same with an end that is not the wrapper's: nothing to find, and no time lost looking
        self.forget()
        script = wrapper(command)[2]
        self.proc.add(5001, tick(T0 - 50), parent=SPID, args=["/usr/bin/zsh", "-c", script.rsplit("' < /dev/null", 1)[0]])
        started = time.monotonic()
        self.assertUnchanged(self.one(), "waiting")
        self.assertLess(time.monotonic() - started, 1.5)

    def test_a_blank_or_control_character_the_hook_would_have_folded_is_no_evidence(self):
        # a hand-made or damaged file: a tab or a line break in the detail must neither match nor break the fields
        self.put(sid(2), state="working", activity="read", detail="Read · a.py", since=T0 - 5, mtime=T0 - 2)
        for detail in ("Wants to run Bash: git\tpush origin main", "Wants to run Bash: git push\norigin main",
                       "Wants to run Bash: git push\x00 origin main", "Wants to run Bash: git push\x1b[0m origin"):
            with self.subTest(detail=detail):
                self.put(state="waiting", activity="none", detail=detail, since=T0 - 100, waiting_agent="")
                self.run_bash("git push origin main", tick(T0 - 50))
                doc = self.status()
                self.assertEqual(self.listed(doc), [SID, sid(2)])
                self.assertEqual([s["state"] for s in doc["sessions"]], ["waiting", "working"])
                self.assertEqual(doc["sessions"][0]["detail"], detail)

    def test_an_identical_command_in_a_sibling_cannot_be_told_from_the_one_asked_about(self):
        # the accepted limit: the prompt shows only text, and the same text running beside the open prompt looks the same
        self.ask("git status")
        self.run_bash("git status", tick(T0 - 50))
        self.assertEqual(self.one()["state"], "working")

    def test_a_second_prompt_in_the_same_waiting_episode_is_not_the_one_that_was_approved(self):
        # the lead's command runs; a subagent asks for another while the state is still `waiting` with the same `since`
        self.ask("git push origin main")
        self.run_bash("git push origin main", tick(T0 - 50))
        self.assertEqual(self.one()["state"], "working")
        self.ask("rm -rf /important", since=T0 - 100)                 # the shell of the first command still runs
        self.assertUnchanged(self.one(now=T0 + 1), "waiting")
        self.proc.remove(5001)                                         # and when it is gone, the hold is of the first prompt
        for later in (1, 2, 5):
            with self.subTest(later=later):
                self.assertUnchanged(self.one(now=T0 + later), "waiting")
        self.assertEqual(self.memory().read_text(), self.remembered())

    def test_children_listed_by_another_thread_are_seen(self):
        self.ask()
        self.proc.add(5001, tick(T0 - 50), parent=SPID, args=wrapper("git push origin main"), thread=SPID + 1)
        self.assertEqual(self.one()["state"], "working")
        self.forget()
        self.proc.remove(5001)
        self.assertUnchanged(self.one(), "waiting")
        # and for the interrupted rule: a command listed by a worker thread is a sign of life
        self.busy()
        self.assertEqual(self.one()["state"], "idle")
        self.proc.add(5002, tick(T0 - 100), parent=SPID, comm="sleep", thread=SPID + 2)
        self.assertEqual(self.one()["state"], "working")

    def test_the_second_check_of_the_process_is_a_real_one(self):
        # between the look at the process (it is the one the file names) and the verdict, the pid changes hands: the
        # list of children is a pipe, and the process's stat line is rewritten before anything is written to it
        self.ask()
        self.run_bash("git push origin main", tick(T0 - 50))
        listing = self.proc.root / str(SPID) / "task" / str(SPID) / "children"
        listing.unlink()
        os.mkfifo(listing)
        stat_file = self.proc.root / str(SPID) / "stat"

        def feed(swap):
            with open(listing, "w") as pipe:          # blocks until the script opens the list to read it
                if swap:
                    stat_file.write_text(stat_line(SPID, "claude", "S", 1, self.claude_start + 1))
                pipe.write("5001 ")

        for swap, state in ((True, "waiting"), (False, "working")):
            with self.subTest(pid_changes_hands=swap):
                self.forget()
                stat_file.write_text(stat_line(SPID, "claude", "S", 1, self.claude_start))
                worker = threading.Thread(target=feed, args=(swap,))
                worker.start()
                try:
                    got = self.one()
                finally:
                    worker.join(10)
                self.assertEqual(got["state"], state)

    def test_more_than_64_children_are_no_telling(self):
        for count, state in ((64, "working"), (65, "waiting")):
            with self.subTest(children=count):
                self.reset()
                self.forget()
                self.ask("make")
                for n in range(count - 2):            # and the MCP server, and the command's shell: `count` children
                    self.proc.add(6000 + n, tick(T0 - 200), parent=SPID, comm="sleep", args=["sleep", str(n)])
                self.proc.add(7000, tick(T0 - 40), parent=SPID, args=wrapper("make"))
                self.assertEqual(self.one()["state"], state)
        # and the interrupted rule does not take "no child that counts" out of a list it did not read
        self.reset()
        self.busy()
        for n in range(65):
            self.proc.add(6000 + n, tick(T0 - 99_000), parent=SPID, comm="sleep", args=["sleep", str(n)])
        self.assertUnchanged(self.one(), "working")

    def test_sixty_children_with_long_command_lines_are_not_slow(self):
        self.ask("make")
        for n in range(60):
            self.proc.add(6000 + n, tick(T0 - 50), parent=SPID, args=wrapper("echo " + "x" * 5000 + str(n)))
        self.proc.add(7000, tick(T0 - 40), parent=SPID, args=wrapper("make"))
        started = time.monotonic()
        self.assertEqual(self.one()["state"], "working")
        self.assertLess(time.monotonic() - started, 5)

    def test_only_a_bash_prompt_with_its_command_is_matched(self):
        self.run_bash("git push origin main", tick(T0 - 50))
        for detail in ("Wants to use Edit: sampler.py", "Wants to run Bash", "Wants to run Bash: ", "Needs your permission",
                       "Claude needs your permission to use Bash", "Has a question for you", "Wants to use mcp__x__y: git push"):
            with self.subTest(detail=detail):
                self.put(state="waiting", activity="none", detail=detail, since=T0 - 100, waiting_agent="")
                self.assertUnchanged(self.one(), "waiting")

    def test_a_child_that_is_not_a_direct_child_does_not_count(self):
        self.ask()
        self.proc.add(5001, tick(T0 - 50), parent=MCP_PID, args=wrapper("git push origin main"))
        self.assertUnchanged(self.one(), "waiting")

    def test_a_zombie_is_not_running(self):
        self.ask()
        self.run_bash("git push origin main", tick(T0 - 50), state="Z")
        self.assertUnchanged(self.one(), "waiting")

    def test_a_prompt_of_a_subagent_is_matched_the_same_way(self):
        self.put(state="waiting", activity="none", detail="Wants to run Bash: make -j8", since=T0 - 100, waiting_agent="agent-7",
                 subagents=1, subagent_ids=["agent-7"],
                 agents=[{"id": "agent-7", "type": "", "activity": "bash", "detail": "Wants to run Bash: make -j8", "since": T0 - 100,
                          "started": T0 - 100}])
        self.run_bash("make -j8", tick(T0 - 50))
        got = self.one()
        # the station follows the usual rule for a working session: the subagent is no longer being briefed
        self.assertEqual((got["state"], got["station"], got["inferred"]), ("working", "bash", "approved"))

    def test_races_with_the_process_tree_leave_the_hook_state(self):
        self.ask()
        self.run_bash("git push origin main", tick(T0 - 50))
        root = self.proc.root
        # the child exited between the two reads: listed, but its folder is gone
        shutil.rmtree(root / "5001")
        self.assertUnchanged(self.one(), "waiting")
        # its stat is garbage, or its command line is not there
        self.run_bash("git push origin main", tick(T0 - 50))
        (root / "5001" / "stat").write_text("garbage\n")
        self.assertUnchanged(self.one(), "waiting")
        (root / "5001" / "stat").write_text(stat_line(5001, "zsh", "S", SPID, tick(T0 - 50)))
        (root / "5001" / "cmdline").unlink()
        self.assertUnchanged(self.one(), "waiting")
        # the list of children cannot be read, or there is no uptime to turn a start time into a moment
        (root / "5001" / "cmdline").write_bytes(b"\0".join(a.encode() for a in wrapper("git push origin main")) + b"\0")
        self.assertEqual(self.one()["state"], "working")
        self.forget()
        (root / str(SPID) / "task" / str(SPID) / "children").unlink()
        self.assertUnchanged(self.one(), "waiting")
        (root / str(SPID) / "task" / str(SPID) / "children").write_text("5001 ")
        self.assertEqual(self.one()["state"], "working")
        self.forget()
        (root / "uptime").write_text("soon\n")
        self.assertUnchanged(self.one(), "waiting")
        (root / "uptime").unlink()
        self.assertUnchanged(self.one(), "waiting")

    def test_each_session_is_judged_by_its_own_process(self):
        other = 4243
        self.proc.add(other, tick(T0 - 100_000), parent=None, comm="claude")
        self.ask("make", sid_=sid(1))
        self.write_session(sid(2), pid=other, pid_start=str(tick(T0 - 100_000)), state="waiting", activity="none",
                           detail="Wants to run Bash: make", since=T0 - 100)
        self.run_bash("make", tick(T0 - 50))   # a child of the first process only
        got = {s["session_id"]: s for s in self.status()["sessions"]}
        self.assertEqual(got[sid(1)]["state"], "working")
        self.assertUnchanged(got[sid(2)], "waiting")
        self.proc.add(5002, tick(T0 - 50), parent=other, args=wrapper("make"))
        self.assertEqual([s["state"] for s in self.status()["sessions"]], ["working", "working"])

    def test_a_file_without_a_start_time_is_judged_too(self):
        # the hook writes "" when it could not read /proc/<pid>/stat
        self.write_session(pid=SPID, pid_start="", state="waiting", activity="none", detail="Wants to run Bash: make",
                           since=T0 - 100)
        self.run_bash("make", tick(T0 - 50))
        self.assertEqual(self.one()["state"], "working")

    def test_a_second_jq_that_fails_leaves_the_first_answer(self):
        self.ask()
        self.run_bash("git push origin main", tick(T0 - 50))
        folder = self.tmp / "failing-jq"
        folder.mkdir()
        counter = self.tmp / "jq-runs"
        shim = folder / "jq"
        shim.write_text(f'#!/bin/bash\necho x >> "{counter}"\n[[ $(wc -l < "{counter}") -ge 2 ]] && exit 5\nexec {shutil.which("jq")} "$@"\n')
        shim.chmod(0o755)
        for name in ("wc",):
            (folder / name).symlink_to(shutil.which(name))
        done = self.run_status("sessions", path=str(folder), CLAWD_PROC_DIR=str(self.proc.root))
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        got = json.loads(done.stdout)
        self.assertEqual(len(got["sessions"]), 1)
        self.assertUnchanged(got["sessions"][0], "waiting")
        self.assertEqual((got["most_urgent"], got["waiting"]), ("waiting", 1))

    def test_a_recycled_pid_is_pruned_before_its_children_are_looked_at(self):
        self.ask()
        self.run_bash("git push origin main", tick(T0 - 50))
        self.write_session(state="waiting", pid=SPID, pid_start=str(self.claude_start + 1),
                           detail="Wants to run Bash: git push origin main", since=T0 - 100)
        self.assertEqual(self.status(), EMPTY)
        self.assertFalse((self.sessions / f"{SID}.json").exists())

    def test_many_children_with_a_huge_command_line(self):
        command = "make && " + "x" * 200_000
        self.ask(command)    # the prompt shows the beginning; the command runs on
        for n in range(60):
            self.proc.add(6000 + n, tick(T0 - 50), parent=SPID, comm="sleep", args=["/usr/bin/sleep", str(n)])
        self.proc.add(7000, tick(T0 - 40), parent=SPID, args=wrapper(command))
        self.assertEqual(self.one()["state"], "working")

    def test_the_totals_and_the_order_follow_the_overlay(self):
        # three prompts: the middle one (waiting longest) has its command running, so it drops to working
        self.ask("make", since=T0 - 300, sid_=sid(1))
        self.ask("git push", since=T0 - 200, sid_=sid(2))
        self.ask("ls", since=T0 - 100, sid_=sid(3))
        self.put(sid(4), state="done", activity="none", detail="Finished", since=T0 - 50)
        self.put(sid(5), state="working", activity="read", detail="Read · a.py", since=T0 - 20, mtime=T0 - 2)
        self.run_bash("git push", tick(T0 - 60))
        doc = self.status()
        self.assertEqual(self.listed(doc), [sid(1), sid(3), sid(5), sid(2), sid(4)])   # by the corrected `since`: sid(2) began at T0
        self.assertEqual([s["state"] for s in doc["sessions"]], ["waiting", "waiting", "working", "working", "done"])
        self.assertEqual([s["rank"] for s in doc["sessions"]], [5, 5, 3, 3, 2])
        self.assertEqual((doc["most_urgent"], doc["waiting"]), ("waiting", 2))
        self.assertEqual([s.get("state_source") for s in doc["sessions"]], [None, None, None, "inferred", None])

    def test_when_every_prompt_is_approved_nothing_is_waiting(self):
        self.ask("make", since=T0 - 300, sid_=sid(1))
        self.proc.add(5001, tick(T0 - 60), parent=SPID, args=wrapper("make"))
        self.put(sid(2), state="done", activity="none", detail="Finished", since=T0 - 50)
        doc = self.status()
        self.assertEqual((doc["most_urgent"], doc["waiting"]), ("working", 0))
        self.assertEqual(self.listed(doc), [sid(1), sid(2)])

    def test_sessions_with_nothing_to_infer_have_exactly_the_old_keys(self):
        written = self.put(state="working", activity="read", detail="Read · a.py", since=T0 - 20, mtime=T0 - 2)
        got = self.one()
        self.assertEqual(set(got), set(written) | {"station", "rank", "age_s", "agents"})

    # --- a tool that was interrupted ---

    def test_a_bash_tool_whose_command_is_gone_shows_as_idle(self):
        written = self.busy()
        got = self.one()
        self.assertEqual((got["state"], got["activity"], got["station"], got["rank"]), ("idle", "none", "idle", 0))
        self.assertEqual((got["state_source"], got["hook_state"], got["inferred"]), ("inferred", "working", "interrupted"))
        self.assertEqual(got["detail"], "Bash · sleep 40")
        # idle since the hook's last word: the silence began there (the hook's `since` is when it began to work)
        self.assertEqual((got["since"], got["age_s"], got["hook_since"]), (T0 - 120, 120, T0 - 220))
        self.assertEqual(json.loads((self.sessions / f"{SID}.json").read_text()), written)
        doc = self.status()
        self.assertEqual((doc["most_urgent"], doc["waiting"]), ("idle", 0))

    def test_the_command_has_a_minute_to_show_up(self):
        for mtime, state in ((T0 - 59, "working"), (T0 - 60, "idle"), (T0 - 3000, "idle")):
            with self.subTest(silent_for=T0 - mtime):
                self.busy(mtime=mtime)
                got = self.one()
                self.assertEqual(got["state"], state)
                if state == "working":
                    self.assertUnchanged(got, "working")

    def test_a_running_command_means_the_tool_is_not_interrupted(self):
        self.busy(mtime=T0 - 5000)
        self.run_bash("sleep 40", tick(T0 - 800))
        self.assertUnchanged(self.one(), "working")
        # whatever the command is: any child of this turn is a sign of life (Claude Code may word its wrapper differently)
        self.proc.remove(5001)
        self.proc.add(5002, tick(T0 - 800), parent=SPID, comm="python3", args=["python3", "slow.py"])
        self.assertUnchanged(self.one(), "working")

    def test_children_from_before_the_turn_are_not_signs_of_life(self):
        self.busy(turn_started=T0 - 900)
        self.proc.add(5001, tick(T0 - 3000), parent=SPID, comm="node", args=["node", "dev-server.js"])
        self.assertEqual(self.one()["state"], "idle")
        # two seconds of room around the second the turn started in
        for start, state in ((tick(T0 - 902) - 1, "idle"), (tick(T0 - 902), "working"), (tick(T0 - 900), "working")):
            with self.subTest(start=start - tick(T0 - 900)):
                self.proc.add(5001, start, parent=SPID, comm="sleep", args=["sleep", "9"])
                self.assertEqual(self.one()["state"], state)

    def test_a_shell_from_before_the_turn_leaves_the_session_as_it_is(self):
        # it may be a background command, or a shell Claude Code keeps for its commands (a version that runs them there
        # would never start one per command): there is no telling that the tool is not running in it
        self.busy(turn_started=T0 - 900)
        for comm in ("zsh", "bash", "sh", "fish", "dash"):
            with self.subTest(comm=comm):
                self.proc.add(5001, tick(T0 - 3000), parent=SPID, comm=comm, args=[f"/usr/bin/{comm}", "-l"])
                self.assertUnchanged(self.one(), "working")
        # a program that is not a shell is not that
        self.proc.add(5001, tick(T0 - 3000), parent=SPID, comm="python3", args=["python3", "server.py"])
        self.assertEqual(self.one()["state"], "idle")

    def test_a_dead_shell_from_before_the_turn_does_not_count(self):
        self.busy()
        self.proc.add(5001, tick(T0 - 3000), parent=SPID, comm="zsh", state="Z")
        self.assertEqual(self.one()["state"], "idle")

    def test_a_dead_child_is_not_a_sign_of_life(self):
        self.busy()
        self.proc.add(5001, tick(T0 - 100), parent=SPID, state="Z")
        self.assertEqual(self.one()["state"], "idle")
        self.proc.add(5002, tick(T0 - 100), parent=SPID, state="X")
        self.assertEqual(self.one()["state"], "idle")
        self.proc.add(5003, tick(T0 - 100), parent=SPID, state="T")   # stopped is still alive
        self.assertEqual(self.one()["state"], "working")

    def test_a_grandchild_is_not_a_sign_of_life(self):
        self.busy()
        self.proc.add(5001, tick(T0 - 100), parent=MCP_PID, comm="sleep")
        self.assertEqual(self.one()["state"], "idle")

    def test_no_flip_when_the_picture_is_incomplete(self):
        root = self.proc.root
        for label, change in (
            ("no turn_started", lambda: self.busy(turn_started=None)),
            ("a turn from the future", lambda: self.busy(turn_started=T0 + 500)),
            ("no list of children", lambda: (self.busy(), (root / str(SPID) / "task" / str(SPID) / "children").unlink())),
            ("no uptime", lambda: (self.busy(), (root / "uptime").unlink())),
            ("a file written in the future", lambda: self.busy(mtime=T0 + 30)),
            ("subagents running", lambda: self.busy(subagents=1, subagent_ids=["a1"], subagent_started=[T0 - 120])),
            ("a Stop waiting for subagents", lambda: self.busy(stop_pending=True)),
        ):
            with self.subTest(label):
                self.reset()
                change()
                got = self.one()
                self.assertEqual(got["state"], "working")
                self.assertNotIn("state_source", got)
                self.assertNotIn("inferred", got)

    def test_only_a_bash_tool_in_flight_is_judged_by_its_command(self):
        # a tool that starts no process of its own may take as long as it likes
        for detail, activity in (("Read · a.py", "read"), ("Edit · a.py", "write"), ("WebFetch · https://example.org/", "web"),
                                 ("mcp__render__generate · portrait", "bash"), ("Agent · survey the tests", "bash"),
                                 ("Thinking", "think"), ("Bashful · x", "bash"), ("BashOutput · 3", "bash")):
            with self.subTest(detail=detail):
                self.busy(detail=detail, activity=activity, mtime=T0 - 300)
                self.assertEqual(self.one()["state"], "working")

    def test_only_a_working_session_is_ever_inferred_idle(self):
        for state in ("waiting", "done", "error", "ready"):
            with self.subTest(state=state):
                self.put(state=state, activity="bash", detail="Bash · sleep 40", since=T0 - 300, turn_started=T0 - 300,
                         mtime=T0 - 300)
                self.assertUnchanged(self.one(), state)

    # --- a session that has gone quiet ---

    def test_a_quiet_working_session_is_marked_but_not_changed(self):
        for detail, activity in (("Thinking", "think"), ("Read · a.py", "read"), ("Edit · a.py", "write"),
                                 ("WebFetch · https://example.org/", "web"), ("waiting on 2 subagents", "think")):
            for mtime, stale in ((T0 - 599, False), (T0 - 600, True), (T0 - 7000, True)):
                with self.subTest(detail=detail, silent_for=T0 - mtime):
                    self.busy(detail=detail, activity=activity, mtime=mtime)
                    got = self.one()
                    self.assertEqual(got["state"], "working")
                    self.assertNotIn("state_source", got)
                    self.assertNotIn("inferred", got)
                    if stale:
                        self.assertEqual((got["stale"], got["stale_s"]), (True, T0 - mtime))
                    else:
                        self.assertNotIn("stale", got)
                        self.assertNotIn("stale_s", got)

    def test_a_marked_session_keeps_its_rank_and_place(self):
        self.busy(detail="Thinking", activity="think", mtime=T0 - 900)
        self.put(sid(2), state="working", activity="read", detail="Read · a.py", since=T0 - 5, mtime=T0 - 1)
        doc = self.status()
        self.assertEqual(self.listed(doc), [SID, sid(2)])
        self.assertEqual([s["rank"] for s in doc["sessions"]], [3, 3])
        self.assertEqual([s.get("stale") for s in doc["sessions"]], [True, None])

    def test_a_session_waiting_on_subagents_that_never_stop_is_marked(self):
        # the lead's Stop came while a subagent ran, then Esc: the hook keeps `working` until the subagent's two hours are up
        self.busy(detail="waiting on 1 subagent", activity="think", mtime=T0 - 1500, subagents=1, subagent_ids=["a1"],
                  subagent_started=[T0 - 1600], stop_pending=True)
        got = self.one()
        self.assertEqual((got["state"], got["station"], got["stale"], got["stale_s"]), ("working", "think", True, 1500))

    def test_a_tool_that_may_run_a_long_time_is_marked_only_after_an_hour(self):
        for mtime, stale in ((T0 - 3599, False), (T0 - 3600, True)):
            with self.subTest(silent_for=T0 - mtime):
                self.busy(detail="mcp__render__generate · portrait", activity="bash", mtime=mtime)
                got = self.one()
                self.assertEqual(got["state"], "working")
                self.assertEqual(got.get("stale", False), stale)

    def test_a_child_of_this_turn_keeps_a_session_from_being_marked(self):
        self.busy(detail="Thinking", activity="think", mtime=T0 - 900)
        self.run_bash("npm run dev", tick(T0 - 800))
        self.assertUnchanged(self.one(), "working")

    def test_a_long_running_command_is_never_marked(self):
        self.busy(mtime=T0 - 20_000, since=T0 - 20_000, turn_started=T0 - 20_000)
        self.run_bash("sleep 40", tick(T0 - 19_990))
        self.assertUnchanged(self.one(), "working")

    def test_the_marker_needs_the_whole_picture(self):
        root = self.proc.root
        for label, change in (
            ("no turn_started", lambda: self.busy(detail="Thinking", activity="think", mtime=T0 - 900, turn_started=None)),
            ("a file written in the future", lambda: self.busy(detail="Thinking", activity="think", mtime=T0 + 30)),
            ("no list of children", lambda: (self.busy(detail="Thinking", activity="think", mtime=T0 - 900),
                                             (root / str(SPID) / "task" / str(SPID) / "children").unlink())),
            ("no uptime", lambda: (self.busy(detail="Thinking", activity="think", mtime=T0 - 900), (root / "uptime").unlink())),
        ):
            with self.subTest(label):
                self.reset()
                change()
                self.assertUnchanged(self.one(), "working")

    def test_the_status_script_itself_is_not_a_child_of_the_session(self):
        # the real /proc, the real clock: this very process is the session's, and clawd-status runs as its only child
        now = int(time.time())
        self.write_session(state="working", activity="think", detail="Thinking", since=now - 5000, turn_started=now - 5000)
        os.utime(self.sessions / f"{SID}.json", (now - 5000, now - 5000))
        got = self.doc("sessions", now=None)["sessions"][0]
        self.assertIs(got.get("stale"), True)

    def test_without_a_proc_override_the_real_proc_is_used(self):
        # a session of this process with a prompt whose command is not running: nothing changes
        self.write_session(state="waiting", activity="none", detail="Wants to run Bash: git push origin main", since=T0 - 100)
        self.assertUnchanged(self.doc("sessions")["sessions"][0], "waiting")

    # --- numbers and types nobody should write, in every field the overlay turns into arithmetic ---

    RAW_NUMBERS = ["1e30", "4e18", "1e17", "1e12", "1000000000001", "1e400", "-1e400", "1E+5", "0.0", "-0", "1e-5",
                   "100000000000000000000", "1.7976931348623157e308", "9223372036854775808", "-9223372036854775809",
                   "12.5", "0", "-1", "1"]
    ODD_VALUES = ["12", "", None, True, [], {}, "9" * 40, [1], "0x10", "$((1))", "$(id)"]

    def put_raw(self, sid_, fields, mtime=None):
        """A session file of the fake process with these fields written as given (a RawNumber is put in as its own text)."""
        doc = session(sid_, **{"pid": SPID, "pid_start": str(self.claude_start), **fields})
        text = ", ".join(json.dumps(key) + ": " + (value.text if isinstance(value, RawNumber) else json.dumps(value))
                         for key, value in doc.items())
        self.sessions.mkdir(parents=True, exist_ok=True)
        (self.sessions / f"{sid_}.json").write_text("{" + text + "}\n")
        (self.sessions / f".{sid_}.lock").write_text("")
        if mtime is not None:
            os.utime(self.sessions / f"{sid_}.json", (mtime, mtime))

    def neighbour(self):
        """A healthy session of another process, whose prompt was approved: it must be reported as such whatever its
        neighbours hold."""
        other = 4243
        self.proc.add(other, tick(T0 - 100_000), parent=None, comm="claude")
        self.proc.add(5900, tick(T0 - 50), parent=other, args=wrapper("make"))
        self.write_session(sid(9), pid=other, pid_start=str(tick(T0 - 100_000)), state="waiting", activity="none",
                           detail=shown("make"), since=T0 - 100, waiting_agent="")

    def assertNeighbourIntact(self, doc):
        got = {s["session_id"]: s for s in doc["sessions"]}
        self.assertEqual((got[sid(9)]["state"], got[sid(9)].get("inferred")), ("working", "approved"))

    def test_a_hand_damaged_since_does_not_stop_the_script(self):
        # jq writes 1e+30 for a number this large, which is not a number to the shell's arithmetic
        for raw in self.RAW_NUMBERS:
            for kind in ("prompt", "tool"):
                with self.subTest(since=raw, kind=kind):
                    self.reset()
                    self.neighbour()
                    self.run_bash("git push origin main", tick(T0 - 50))
                    if kind == "prompt":
                        self.put_raw(SID, dict(state="waiting", activity="none", detail=shown("git push origin main"),
                                               since=RawNumber(raw), waiting_agent=""))
                    else:
                        self.put_raw(SID, dict(state="working", activity="bash", detail="Bash · sleep 40",
                                               since=RawNumber(raw), turn_started=T0 - 900), mtime=T0 - 700)
                    doc = self.status()
                    self.assertNeighbourIntact(doc)

    def test_a_hand_damaged_turn_start_does_not_stop_the_script(self):
        for raw in self.RAW_NUMBERS:
            with self.subTest(turn_started=raw):
                self.reset()
                self.neighbour()
                self.put_raw(SID, dict(state="working", activity="bash", detail="Bash · sleep 40", since=T0 - 900,
                                       turn_started=RawNumber(raw)), mtime=T0 - 700)
                doc = self.status()
                self.assertNeighbourIntact(doc)

    def test_every_numeric_field_with_every_kind_of_value(self):
        fields = ("since", "turn_started", "pid", "pid_start", "subagents", "stop_pending", "waiting_agent", "activity", "detail")
        for field in fields:
            for value in [RawNumber(r) for r in self.RAW_NUMBERS[:6]] + self.ODD_VALUES:
                for state in ("waiting", "working"):
                    label = value.text if isinstance(value, RawNumber) else repr(value)
                    with self.subTest(field=field, value=label, state=state):
                        self.reset()
                        self.neighbour()
                        base = dict(state="waiting", activity="none", detail=shown("git push origin main"), since=T0 - 100,
                                    waiting_agent="") if state == "waiting" else dict(
                            state="working", activity="bash", detail="Bash · sleep 40", since=T0 - 900, turn_started=T0 - 900)
                        base[field] = value
                        self.put_raw(SID, base, mtime=T0 - 700)
                        self.run_bash("git push origin main", tick(T0 - 50))
                        doc = self.status()
                        self.assertNeighbourIntact(doc)

    def only_hostile(self):
        return {x["session_id"]: x for x in self.status()["sessions"]}[SID]

    def test_hostile_values_outside_the_session_file(self):
        self.neighbour()
        self.ask("git push origin main")
        self.run_bash("git push origin main", tick(T0 - 50))
        root = self.proc.root
        self.assertEqual(self.only_hostile()["state"], "working")        # the set-up works
        for text in ("99999999999999999999.99 1\n", "1e5.00 1\n", "-5.00 1\n", "5.0 1\n", "\n", "1" * 40 + ".00 1\n", "x"):
            with self.subTest(uptime=text):
                self.forget()
                (root / "uptime").write_text(text)
                self.assertUnchanged(self.only_hostile(), "waiting")
        (root / "uptime").write_text(f"{UP:.2f} 1\n")
        for start in ("9" * 30, "-5", "1e5", "0x10", ""):
            with self.subTest(child_start=start):
                self.forget()
                (root / "5001" / "stat").write_text(stat_line(5001, "zsh", "S", SPID, start))
                self.assertUnchanged(self.only_hostile(), "waiting")
        # the hold file: numbers that are not numbers, and numbers that do not fit
        (root / "5001" / "stat").write_text(stat_line(5001, "zsh", "S", SPID, tick(T0 - 50)))
        self.proc.remove(5001)
        self.forget()
        folder = self.state / "approved"
        folder.mkdir()
        for line in (f"{T0 - 100} 99999999999999999999 99999999999999999999 git push origin main\n",
                     f"{T0 - 100} 1e30 1e30 git push origin main\n", f"{T0 - 100} -1 -1 git push origin main\n",
                     f"{T0 - 100} 0x10 0x10 git push origin main\n", f"99999999999999999999 {T0} {T0} git push origin main\n"):
            with self.subTest(hold=line):
                (folder / SID).write_text(line)
                self.assertUnchanged(self.only_hostile(), "waiting")

    def test_a_file_time_that_does_not_fit_changes_nothing(self):
        self.neighbour()
        for stamp in (2 ** 36, 2 ** 40, 2 ** 45):
            with self.subTest(mtime=stamp):
                self.busy(mtime=T0 - 120)
                os.utime(self.sessions / f"{SID}.json", (stamp, stamp))
                got = {s["session_id"]: s for s in self.status()["sessions"]}
                self.assertUnchanged(got[SID], "working")
                self.assertNeighbourIntact(self.status())

    def test_a_clock_that_is_not_a_number_is_the_real_clock(self):
        self.write_session(state="done", since=int(time.time()) - 30)
        for clock in ("99999999999999999999", "1e5", "-1", "abc", "", "1" * 400):
            with self.subTest(now=clock):
                done = self.run_status("sessions", now=None, CLAWD_NOW=clock)
                self.assertEqual((done.returncode, done.stderr), (0, b""))
                self.assertEqual(json.loads(done.stdout)["sessions"][0]["state"], "done")

    # --- with the history of the session (a dead session's end marker, the `history` key) ---

    def exited_pid(self):
        child = subprocess.Popen(["true"])
        child.wait()
        return child.pid

    def history_file(self, sid_=SID):
        return self.state / "history" / f"{sid_}.jsonl"

    def write_hold(self, sid_=SID):
        (self.state / "approved").mkdir(exist_ok=True)
        (self.state / "approved" / sid_).write_text(self.remembered(first=T0 - 3, seen=T0 - 3))

    def test_a_corrected_answer_has_the_same_keys_as_an_uncorrected_one(self):
        self.put(sid(2), state="working", activity="read", detail="Read · a.py", since=T0 - 5, mtime=T0 - 2)
        plain = self.status()
        self.ask()
        self.run_bash("git push origin main", tick(T0 - 50))
        corrected = self.status()
        self.assertEqual(corrected["sessions"][1]["inferred"], "approved")
        self.assertEqual(list(corrected), list(plain))
        self.assertEqual(list(corrected), ["sessions", "quiet", "history", "usage", "most_urgent", "waiting"])
        self.assertIs(corrected["history"], True)
        (self.state / "no-history").write_text("")
        self.forget()
        (self.state / "quiet").write_text("")
        again = self.status()
        self.assertEqual(again["sessions"][1]["inferred"], "approved")
        self.assertEqual((again["history"], again["quiet"]), (False, True))

    def test_the_hold_goes_with_a_session_that_died_and_the_history_gets_its_end(self):
        self.write_session(state="waiting", pid=self.exited_pid(), pid_start="1", detail=shown("make"), since=T0 - 100)
        self.write_hold()
        self.history_file().parent.mkdir()
        self.history_file().write_text(json.dumps({"t": T0 - 100, "state": "waiting", "activity": "none", "detail": "Wants to run Bash: make",
                                                   "project": "work", "account": {"label": "Other", "color": "#c8ced4"}}) + "\n")
        self.assertEqual(self.doc("sessions"), EMPTY)
        self.assertFalse((self.state / "approved" / SID).exists())
        self.assertFalse((self.sessions / f"{SID}.json").exists())
        self.assertEqual([json.loads(l)["state"] for l in self.history_file().read_text().splitlines()], ["waiting", "ended"])

    def test_the_hold_of_a_session_that_was_resumed_meanwhile_is_kept(self):
        # `sessions` finds the process dead and waits for the session's lock; before it gets it the session id starts again in a live
        # process (a resume): its files are not deleted, and neither is what the overlay remembers of it
        self.write_session(state="waiting", pid=self.exited_pid(), pid_start="1", detail=shown("make"), since=T0 - 100)
        self.write_hold()
        self.history_file().parent.mkdir()
        self.history_file().write_text(json.dumps({"t": T0 - 100, "state": "waiting", "activity": "none", "detail": "Wants to run Bash: make",
                                                   "project": "work", "account": {"label": "Other", "color": "#c8ced4"}}) + "\n")
        lock = self.sessions / f".{SID}.lock"
        with open(lock, "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            proc = subprocess.Popen([str(STATUS), "sessions"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env(T0))
            time.sleep(0.6)       # it has found the process dead and waits for the lock
            self.write_session(SID, state="ready", detail="New session", since=T0)     # this process: alive
        out, err = proc.communicate(timeout=30)
        self.assertEqual((proc.returncode, err), (0, b""))
        self.assertTrue((self.state / "approved" / SID).exists())
        self.assertTrue((self.sessions / f"{SID}.json").exists())
        self.assertEqual([json.loads(l)["state"] for l in self.history_file().read_text().splitlines()], ["waiting"])   # no end

    # --- what it costs ---

    def spy_path(self, names):
        """A PATH folder holding only these tools, each a shim that logs its name and runs the real one."""
        folder = self.tmp / "spy"
        folder.mkdir(exist_ok=True)
        self.spy_log = self.tmp / "spy.log"
        self.spy_log.unlink(missing_ok=True)
        for name in names:
            shim = folder / name
            shim.write_text(f'#!/bin/bash\necho {name} >> "{self.spy_log}"\nexec {shutil.which(name)} "$@"\n')
            shim.chmod(0o755)
        return str(folder)

    def started(self):
        return self.spy_log.read_text().split() if self.spy_log.exists() else []

    def test_nothing_to_infer_starts_one_jq(self):
        self.put(sid(1), state="working", activity="bash", detail="Bash · ls", since=T0 - 30, turn_started=T0 - 30)
        self.put(sid(2), state="waiting", activity="none", detail="Wants to use Edit: a.py", since=T0 - 300)
        self.put(sid(3), state="done", activity="none", since=T0 - 300)
        doc = self.doc("sessions", path=self.spy_path(["jq", "stat"]), CLAWD_PROC_DIR=str(self.proc.root))
        self.assertEqual(self.listed(doc), [sid(2), sid(1), sid(3)])
        self.assertEqual(self.started(), ["jq"])

    def test_an_approval_needs_jq_twice_and_the_first_time_mkdir(self):
        self.ask()
        self.run_bash("git push origin main", tick(T0 - 50))
        got = self.doc("sessions", path=self.spy_path(["jq", "stat", "mkdir"]), CLAWD_PROC_DIR=str(self.proc.root))["sessions"][0]
        self.assertEqual(got["state"], "working")
        self.assertEqual(self.started(), ["jq", "mkdir", "jq"])   # mkdir: the folder of the memory, the first time only
        got = self.doc("sessions", path=self.spy_path(["jq", "stat", "mkdir"]), CLAWD_PROC_DIR=str(self.proc.root))["sessions"][0]
        self.assertEqual(got["state"], "working")
        self.assertEqual(self.started(), ["jq", "jq"])
        # the same with nothing but jq on the PATH (and no memory: the verdict holds without it)
        self.forget()
        got = self.doc("sessions", path=self.bare_path(["jq"]), CLAWD_PROC_DIR=str(self.proc.root))["sessions"][0]
        self.assertEqual(got["state"], "working")

    def test_a_prompt_that_is_still_open_starts_one_jq(self):
        self.ask()
        self.doc("sessions", path=self.spy_path(["jq", "stat"]), CLAWD_PROC_DIR=str(self.proc.root))
        self.assertEqual(self.started(), ["jq"])

    def test_a_command_that_has_run_a_while_costs_one_stat(self):
        # more than a minute in the state: the file's time is read, once for all the sessions
        self.busy(mtime=T0 - 5)
        self.run_bash("sleep 40", tick(T0 - 800))
        self.put(sid(2), state="working", activity="bash", detail="Bash · ls", since=T0 - 200, turn_started=T0 - 200, mtime=T0 - 3)
        doc = self.doc("sessions", path=self.spy_path(["jq", "stat"]), CLAWD_PROC_DIR=str(self.proc.root))
        self.assertEqual([s["state"] for s in doc["sessions"]], ["working", "working"])
        self.assertEqual(self.started(), ["jq", "stat"])

    def test_a_correction_to_a_quiet_session_costs_a_stat_and_a_second_jq(self):
        self.busy()
        doc = self.doc("sessions", path=self.spy_path(["jq", "stat"]), CLAWD_PROC_DIR=str(self.proc.root))
        self.assertEqual(doc["sessions"][0]["state"], "idle")
        self.assertEqual(self.started(), ["jq", "stat", "jq"])

    def test_a_quiet_session_needs_only_jq_and_stat(self):
        self.busy()
        doc = self.doc("sessions", path=self.bare_path(["jq", "stat"]), CLAWD_PROC_DIR=str(self.proc.root))
        self.assertEqual(doc["sessions"][0]["state"], "idle")

    def test_without_stat_a_quiet_session_is_left_as_it_is(self):
        self.busy()
        doc = self.doc("sessions", path=self.bare_path(["jq"]), CLAWD_PROC_DIR=str(self.proc.root))
        self.assertUnchanged(doc["sessions"][0], "working")

    def test_a_session_still_young_in_its_state_is_not_stat_ed(self):
        self.put(state="working", activity="bash", detail="Bash · ls", since=T0 - 59, turn_started=T0 - 59)
        self.put(sid(2), state="working", activity="think", detail="Thinking", since=T0 - 599, turn_started=T0 - 599)
        self.put(sid(3), state="working", activity="bash", detail="mcp__render__generate · x", since=T0 - 3599, turn_started=T0 - 3599)
        self.doc("sessions", path=self.spy_path(["jq", "stat"]), CLAWD_PROC_DIR=str(self.proc.root))
        self.assertEqual(self.started(), ["jq"])


class Services(StatusCase):
    """`clawd-status services`: the entries of services.json, in order, with what the probes say about each."""

    def setUp(self):
        super().setUp()
        self.cmds = self.tmp / "cmds"
        self.cmds.mkdir()
        self.log = self.tmp / "commands.log"
        self.write_services({"services": []})

    def write_services(self, doc):
        """The services.json of this test: a document (written as JSON) or the raw text or bytes to put there."""
        path = self.config / "services.json"
        if isinstance(doc, bytes):
            path.write_bytes(doc)
        else:
            path.write_text(doc if isinstance(doc, str) else json.dumps(doc))

    def entries(self, *entries):
        self.write_services({"services": list(entries)})

    def command(self, name, out="", rc=0, hang=False):
        """A script the service entries can name as busy_command or status_command. It logs its arguments, then hangs, or
        prints what is in <name>.out (bytes) and exits with <name>.rc; the test can change both files between runs."""
        script = self.cmds / name
        script.write_text(
            "#!/bin/bash\n"
            f'printf "%s\\n" "$0" "$@" >> "{self.log}"\n'
            f'[[ -f "$0.hang" ]] && exec sleep 30\n'
            'out=$(< "$0.out"); printf "%s\\n" "$out"\n'
            'exit "$(< "$0.rc")"\n')
        script.chmod(0o755)
        self.set_command(name, out, rc, hang)
        return str(script)

    def set_command(self, name, out="", rc=0, hang=False):
        script = self.cmds / name
        (self.cmds / (name + ".out")).write_bytes(out if isinstance(out, bytes) else out.encode())
        (self.cmds / (name + ".rc")).write_text(str(rc))
        hang_file = self.cmds / (name + ".hang")
        if hang:
            hang_file.write_text("")
        else:
            hang_file.unlink(missing_ok=True)
        return str(script)

    def logged(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def fakes(self, **extra):
        env = {"FAKE_SYSTEMCTL_UNITS": f"{RENDER_LINE}\n{MODEL_LINE}", "FAKE_SMI_OUT": "412.34, 18637, 64"}
        env.update(extra)
        return env

    def calls_of(self, cmd):
        return [c for c in self.calls() if c["cmd"] == cmd]

    def render(self, **over):
        return {"id": "render", "name": "Render server", "unit": "render-server-*.service", **over}

    def only(self, entry, **fakes):
        """The one entry of the document `services` prints for a services.json holding just `entry`."""
        self.entries(entry)
        docu = self.doc("services", **self.fakes(**fakes))
        self.assertEqual(len(docu["services"]), 1)
        return docu["services"][0]

    # --- the document ---

    def test_services_with_fakes(self):
        busy = self.command("queue", "3")
        status = self.command("changes", "2 pages changed")
        self.entries(
            self.render(start=["/opt/r/run.sh"], url="http://127.0.0.1:8000", busy_command=[busy]),
            {"id": "model", "name": "Model server", "unit": "model-server-*", "start": ["/opt/m/run.sh"]},
            {"id": "docs", "name": "Docs preview", "url": "http://127.0.0.1:8001", "status_command": [status]},
        )
        docu = self.doc("services", "--gpu", **self.fakes())
        extra = {"label_running": "", "label_stopped": "", "start_reason": "", "status_replaces_busy": False}
        self.assertEqual(docu, {
            "services": [
                {"id": "render", "name": "Render server", "running": True, "unit": RENDER_UNIT, "busy": 3, "busy_known": True,
                 "has_busy": True, "status": "", "can_start": True, "can_stop": True, "can_open": True,
                 "url": "http://127.0.0.1:8000", **extra},
                {"id": "model", "name": "Model server", "running": True, "unit": MODEL_UNIT, "busy": None, "busy_known": False,
                 "has_busy": False, "status": "", "can_start": True, "can_stop": True, "can_open": False, "url": None, **extra},
                {"id": "docs", "name": "Docs preview", "running": True, "unit": None, "busy": None, "busy_known": False,
                 "has_busy": False, "status": "2 pages changed", "can_start": False, "can_stop": False, "can_open": True,
                 "url": "http://127.0.0.1:8001", **extra},
            ],
            "gpu": {"power_w": 412, "mem_gb": 18.2, "temp_c": 64},
        })
        self.assertEqual(list(docu), ["services", "gpu"])
        # exactly these probes: one systemctl call for both globs, the commands, nvidia-smi
        calls = [(c["cmd"], c["args"]) for c in self.calls()]
        self.assertEqual(sorted(c[0] for c in calls), ["nvidia-smi", "systemctl"])
        self.assertIn(("systemctl", ["--user", "list-units", "--state=active", "--plain", "--no-legend",
                                     "render-server-*.service", "model-server-*"]), calls)
        self.assertIn(("nvidia-smi", ["--query-gpu=power.draw,memory.used,temperature.gpu", "--format=csv,noheader,nounits"]), calls)
        self.assertEqual(sorted(x for x in self.logged() if x.startswith(str(self.cmds))), sorted([busy, status]))

    def test_the_order_of_the_file_is_the_order_of_the_list(self):
        self.entries({"id": "zeta", "name": "Z"}, {"id": "alpha", "name": "A"}, {"id": "mid-1", "name": "M"})
        docu = self.doc("services")
        self.assertEqual([s["id"] for s in docu["services"]], ["zeta", "alpha", "mid-1"])

    def test_no_file_and_broken_files_give_an_empty_list(self):
        (self.config / "services.json").unlink()
        for args in (("services",), ("services", "--gpu")):
            with self.subTest(args=args):
                done = self.run_status(*args, **self.fakes(FAKE_SMI_OUT=""))
                self.assertEqual((done.returncode, done.stderr), (0, b""))
                self.assertEqual(json.loads(done.stdout), NONE)
        for text in (b"", b"{", b"}", b"[]", b"null", b'"x"', b"3", b'{"services": ', b"\xff\xfe\x00{}", b"{} {}",
                     b'{"services": []} trailing', b"# a comment", b'{"services": 3}', b'{"services": {"id": "a"}}',
                     b'{"services": "render"}', b'{"services": [3, "a", null, [1]]}'):
            with self.subTest(text=text):
                self.calls_log.unlink(missing_ok=True)
                self.write_services(text)
                done = self.run_status("services", **self.fakes())
                self.assertEqual((done.returncode, done.stderr), (0, b""))
                self.assertEqual(json.loads(done.stdout), NONE)
        self.assertEqual(self.calls_of("systemctl"), [])

    def test_invalid_and_repeated_ids_are_ignored_and_the_rest_works(self):
        self.entries(
            {"id": "render", "name": "Render"}, {"id": "Upper", "name": "x"}, {"id": "has space", "name": "x"},
            {"id": "a/b", "name": "x"}, {"id": "a.b", "name": "x"}, {"id": "", "name": "x"}, {"id": 7, "name": "x"},
            {"id": "a" * 33, "name": "x"}, {"id": "render", "name": "the second one"}, {"name": "no id"}, "nope",
            {"id": "last-one", "name": "Last"}, {"id": "ok-" + "a" * 28, "name": "longest"})
        docu = self.doc("services")
        self.assertEqual([(s["id"], s["name"]) for s in docu["services"]],
                         [("render", "Render"), ("last-one", "Last"), ("ok-" + "a" * 28, "longest")])

    def test_at_most_eight_services(self):
        self.entries(*[{"id": f"svc-{n}", "name": f"Service {n}"} for n in range(9)])
        docu = self.doc("services")
        self.assertEqual([s["id"] for s in docu["services"]], [f"svc-{n}" for n in range(8)])

    def test_invalid_ids_do_not_count_towards_the_cap(self):
        self.entries(*[{"id": f"BAD{n}"} for n in range(5)], *[{"id": f"svc-{n}"} for n in range(9)])
        self.assertEqual(len(self.doc("services")["services"]), 8)

    def test_a_name_that_is_missing_or_unusable_is_the_id(self):
        self.entries({"id": "a"}, {"id": "b", "name": 3}, {"id": "c", "name": ""}, {"id": "d", "name": "x\ny"},
                     {"id": "e", "name": "n" * 61}, {"id": "f", "name": "<b>Bold</b> & 'quotes'"})
        names = [s["name"] for s in self.doc("services")["services"]]
        self.assertEqual(names, ["a", "b", "c", "d", "e", "<b>Bold</b> & 'quotes'"])

    def test_an_entry_of_the_wrong_shape_has_nothing_to_look_for(self):
        for entry in ({"id": "a", "unit": 3, "url": [1], "start": "run.sh", "busy_command": "x", "status_command": {}},
                      {"id": "a", "unit": "a b*", "url": "file:///etc/passwd"}, {"id": "a", "unit": "-x*", "url": "-x"},
                      {"id": "a", "unit": "a\nb*", "url": "ftp://x/"}, {"id": "a", "start": [], "busy_command": [""]},
                      {"id": "a", "start": ["-e"], "busy_command": ["-x"], "status_command": ["a\nb"]}):
            with self.subTest(entry=entry):
                got = self.only(entry)
                self.assertEqual((got["running"], got["unit"], got["url"], got["can_start"], got["can_stop"], got["has_busy"]),
                                 (False, None, None, False, False, False))
        self.assertEqual(self.calls_of("systemctl"), [])

    # --- which units run ---

    def test_the_unit_patterns_come_from_the_file(self):
        self.entries(self.render(unit="render-*.service"), {"id": "model", "name": "M", "unit": "my-model@*.service"})
        units = (f"render-1.service loaded active running x\nmy-model@a.service loaded active running y\n"
                 f"{RENDER_LINE}\n{MODEL_LINE}")
        docu = self.doc("services", **self.fakes(FAKE_SYSTEMCTL_UNITS=units))
        self.assertEqual([s["unit"] for s in docu["services"]], ["render-1.service", "my-model@a.service"])
        self.assertEqual([c["args"] for c in self.calls_of("systemctl")], [
            ["--user", "list-units", "--state=active", "--plain", "--no-legend", "render-*.service", "my-model@*.service"]])

    def test_only_the_configured_patterns_are_asked_for(self):
        self.entries({"id": "model", "name": "M", "unit": "model-server-*"}, {"id": "docs", "name": "D"})
        docu = self.doc("services", **self.fakes())
        self.assertEqual([(s["id"], s["unit"]) for s in docu["services"]], [("model", MODEL_UNIT), ("docs", None)])
        self.assertEqual([c["args"] for c in self.calls_of("systemctl")],
                         [["--user", "list-units", "--state=active", "--plain", "--no-legend", "model-server-*"]])

    def test_no_pattern_no_systemctl(self):
        self.entries({"id": "a", "name": "A", "url": "http://127.0.0.1:1"})
        self.doc("services")
        self.assertEqual(self.calls_of("systemctl"), [])

    def test_a_unit_that_matches_no_pattern_is_not_reported(self):
        got = self.only(self.render(unit="other-*.service"))   # the fake lists render-server-test.service whatever it is asked
        self.assertEqual((got["running"], got["unit"]), (False, None))

    def test_each_unit_goes_to_the_first_entry_it_fits(self):
        self.entries({"id": "first", "name": "F", "unit": "*-server-*"}, {"id": "second", "name": "S", "unit": "render-server-*"})
        docu = self.doc("services", **self.fakes())
        self.assertEqual([(s["id"], s["unit"]) for s in docu["services"]], [("first", RENDER_UNIT), ("second", None)])

    def test_the_first_unit_of_a_kind_wins(self):
        units = f"render-server-2.service loaded active running a\n{RENDER_LINE}\n{MODEL_LINE}"
        got = self.only(self.render(), FAKE_SYSTEMCTL_UNITS=units)
        self.assertEqual(got["unit"], "render-server-2.service")

    def test_a_unit_name_is_only_passed_on_when_it_looks_like_one(self):
        # the widget hands the name to `systemctl stop`
        for name in ("render-server-$(touch x).service", "render-server-a;b.service", "render-server-a'b.service",
                     "render-server-a/b.service", "render-server-a*.service"):
            with self.subTest(name=name):
                got = self.only(self.render(), FAKE_SYSTEMCTL_UNITS=f"{name} loaded active running x")
                self.assertEqual((got["running"], got["unit"]), (False, None))
        got = self.only(self.render(), FAKE_SYSTEMCTL_UNITS="render-server-a_b@c:d.e\\x2df.service loaded active running x")
        self.assertEqual(got["unit"], "render-server-a_b@c:d.e\\x2df.service")

    def test_other_units_in_the_listing_are_ignored(self):
        got = self.only(self.render(), FAKE_SYSTEMCTL_UNITS="render-server-helper.timer loaded active waiting x\nsomething.service loaded active running y")
        self.assertIs(got["running"], False)

    def test_nothing_listed_means_nothing_running(self):
        got = self.only(self.render(busy_command=[self.command("queue", "3")]), FAKE_SYSTEMCTL_UNITS="")
        self.assertEqual((got["running"], got["busy"], got["busy_known"]), (False, None, False))
        self.assertEqual(self.logged(), [])      # no unit, so no point asking its queue

    # --- busy_command ---

    def test_busy_counts(self):
        for out, want in (("3", 3), ("0", 0), ("12\n", 12), ("  7  ", 7), ("007", 7), ("5\nignored second line", 5),
                          ("999999999", 999999999)):
            with self.subTest(out=out):
                got = self.only(self.render(busy_command=[self.command("queue", out)]))
                self.assertEqual((got["busy"], got["busy_known"], got["has_busy"]), (want, True, True))

    def test_busy_is_unknown_for_anything_but_an_integer(self):
        for out, rc in (("", 0), ("garbage", 0), ("3 jobs", 0), ("-1", 0), ("1.5", 0), ("1e3", 0), ("0x10", 0), ("<b>3</b>", 0),
                        ("1000000000", 0), ("\n3", 0), ("3", 1), ("3", 127), ("", 1)):
            with self.subTest(out=out, rc=rc):
                got = self.only(self.render(busy_command=[self.command("queue", out, rc)]))
                self.assertEqual((got["busy"], got["busy_known"], got["has_busy"], got["running"]), (None, False, True, True))

    def test_a_busy_command_that_hangs_is_cut_off(self):
        busy = self.command("queue", "3", hang=True)
        self.entries(self.render(busy_command=[busy]))
        started = time.monotonic()
        docu = self.doc("services", **self.fakes(CLAWD_COMMAND_TIMEOUT="1"))
        self.assertLess(time.monotonic() - started, 6)
        self.assertEqual((docu["services"][0]["busy"], docu["services"][0]["busy_known"]), (None, False))

    def test_the_commands_of_all_the_services_run_at_the_same_time(self):
        hang = self.command
        self.entries(
            {"id": "a", "name": "A", "unit": "render-server-*", "busy_command": [hang("q-a", "1", hang=True)],
             "status_command": [hang("s-a", "x", hang=True)]},
            {"id": "b", "name": "B", "status_command": [hang("s-b", "x", hang=True)]},
            {"id": "c", "name": "C", "status_command": [hang("s-c", "x", hang=True)]},
            {"id": "d", "name": "D", "status_command": [hang("s-d", "x", hang=True)]})
        started = time.monotonic()
        self.doc("services", **self.fakes(CLAWD_COMMAND_TIMEOUT="2"))
        self.assertEqual(len(self.logged()), 5)
        # one after the other these five would take 5 x 3 s (a timeout of 2 s and the kill 1 s later); side by side, one
        self.assertLess(time.monotonic() - started, 7)

    def test_the_busy_command_is_asked_only_while_the_service_runs(self):
        busy = self.command("queue", "3")
        self.entries(self.render(busy_command=[busy], unit="nothing-*"))
        got = self.doc("services", **self.fakes())["services"][0]
        self.assertEqual((got["running"], got["busy"], got["busy_known"], got["has_busy"]), (False, None, False, True))
        self.assertEqual(self.logged(), [])

    def test_words_of_a_command_with_spaces_quotes_and_dollars_arrive_intact(self):
        odd = ["two words", 'say "hi"', "it's", "$HOME", "$(touch pwned)", "`id`", "a;b|c", "*", "~x", "é"]
        busy = self.command("queue", "4")
        got = self.only(self.render(busy_command=[busy, *odd]))
        self.assertEqual(got["busy"], 4)
        self.assertEqual(self.logged(), [busy, *odd])
        self.assertFalse((self.tmp / "pwned").exists())

    def test_a_leading_tilde_slash_is_the_home_folder(self):
        folder = self.home / "bin"
        folder.mkdir()
        script = folder / "queue"
        script.write_text('#!/bin/bash\necho 9\n')
        script.chmod(0o755)
        got = self.only(self.render(busy_command=["~/bin/queue"]))
        self.assertEqual(got["busy"], 9)

    def test_a_busy_command_that_does_not_exist_is_unknown(self):
        got = self.only(self.render(busy_command=[str(self.tmp / "nowhere" / "queue")]))
        self.assertEqual((got["busy_known"], got["has_busy"]), (False, True))

    # --- status_command ---

    def test_status_text_is_the_first_line_without_control_characters_and_at_most_120_characters(self):
        cases = [
            ("2 pages changed", "2 pages changed"),
            ("first\nsecond\nthird", "first"),
            ("tab\there\x01and\x1b[31mred\x7fend", "tabhereand[31mredend"),
            ("<b>bold</b> &amp; <script>x</script>", "<b>bold</b> &amp; <script>x</script>"),
            ("x" * 500, "x" * 120),
            ("é" * 500, "é" * 120),
            ("  padded  ", "  padded  "),
            ("", ""),
        ]
        for out, want in cases:
            with self.subTest(out=out[:20]):
                got = self.only(self.render(status_command=[self.command("changes", out)]))
                self.assertEqual((got["running"], got["status"]), (True, want))

    def test_a_failing_status_command_leaves_the_status_empty_while_the_unit_runs(self):
        got = self.only(self.render(status_command=[self.command("changes", "text", rc=1)]))
        self.assertEqual((got["running"], got["status"]), (True, ""))

    def test_a_service_with_only_a_status_command_runs_while_the_command_succeeds(self):
        entry = {"id": "docs", "name": "Docs preview", "url": "http://127.0.0.1:8001", "status_command": [self.command("changes", "ok")]}
        got = self.only(entry)
        self.assertEqual((got["running"], got["status"], got["unit"], got["can_start"], got["can_stop"], got["url"]),
                         (True, "ok", None, False, False, "http://127.0.0.1:8001"))
        self.set_command("changes", "ok", rc=7)
        got = self.doc("services", **self.fakes())["services"][0]
        self.assertEqual((got["running"], got["status"]), (False, ""))
        self.set_command("changes", "ok", hang=True)
        got = self.doc("services", **self.fakes(CLAWD_COMMAND_TIMEOUT="1"))["services"][0]
        self.assertEqual((got["running"], got["status"]), (False, ""))

    def test_a_service_with_nothing_to_look_at_is_never_running(self):
        got = self.only({"id": "x", "name": "X", "url": "http://127.0.0.1:1", "start": ["/bin/true"]})
        self.assertEqual((got["running"], got["can_start"], got["can_stop"], got["url"]), (False, True, False, "http://127.0.0.1:1"))

    def test_the_status_command_of_a_stopped_service_is_not_run(self):
        self.only(self.render(unit="nothing-*", status_command=[self.command("changes", "x")]))
        self.assertEqual(self.logged(), [])

    # --- the flags and the address ---

    def test_can_start_and_can_stop(self):
        self.assertEqual([self.only({"id": "a", "name": "A", **extra})[k] for extra, k in (
            ({"start": ["/bin/true"]}, "can_start"), ({"konsole_profile": "P"}, "can_start"), ({}, "can_start"),
            ({"unit": "a-*"}, "can_stop"), ({"start": ["/bin/true"]}, "can_stop"))], [True, True, False, True, False])

    def test_the_address_must_be_a_web_address(self):
        for url, want in (("http://127.0.0.1:8000", "http://127.0.0.1:8000"), ("https://example.org/a/b?c=d", "https://example.org/a/b?c=d"),
                          ("file:///etc/passwd", None), ("javascript:alert(1)", None), ("-x", None), ("ftp://x/", None),
                          ("http://a b/", None), ("http://", None), ("127.0.0.1:8000", None), ("", None), (8000, None)):
            with self.subTest(url=url):
                self.assertEqual(self.only({"id": "a", "name": "A", "url": url})["url"], want)

    # --- url_command: the address is computed when Open is pressed ---

    def test_open_is_offered_for_an_address_or_an_address_command(self):
        cmd = self.command("address", "http://127.0.0.1:9/x")
        cases = [({"url": "http://127.0.0.1:1"}, True, "http://127.0.0.1:1"), ({"url_command": [cmd]}, True, None),
                 ({"url": "http://127.0.0.1:1", "url_command": [cmd]}, True, "http://127.0.0.1:1"),
                 ({"url": "file:///etc/passwd"}, False, None), ({"url_command": []}, False, None), ({"url_command": "x"}, False, None),
                 ({"url_command": ["-x"]}, False, None), ({}, False, None)]
        for extra, can_open, url in cases:
            with self.subTest(extra=extra):
                got = self.only({"id": "a", "name": "A", **extra})
                self.assertEqual((got["can_open"], got["url"]), (can_open, url))
        self.assertEqual(self.logged(), [])      # the address command is run by `clawd-service open`, never while polling

    # --- the words of a row ---

    @staticmethod
    def plain(value, cap):
        """What a label or a reason becomes: its first line, without control characters, cut to `cap`, or "" when that is blank."""
        if not isinstance(value, str):
            return ""
        line = "".join(c for c in value.split("\n")[0] if ord(c) >= 32 and ord(c) != 127)[:cap]
        return "" if line.strip() == "" else line

    def test_labels_and_the_start_reason_are_one_plain_line(self):
        values = ["Dashboard up", "two\nlines", "tab\there\x01and\x1b[31mred\x7fend", "<b>bold</b> & more", "x" * 100, "é" * 100,
                  "", "   ", 7, None, ["Up"], "\nsecond", True, {"a": 1}]
        for value in values:
            with self.subTest(value=value):
                got = self.only({"id": "a", "name": "A", "labels": {"running": value, "stopped": value}, "ask_before_start_reason": value})
                self.assertEqual((got["label_running"], got["label_stopped"]), (self.plain(value, 40), self.plain(value, 40)))
                self.assertEqual(got["start_reason"], self.plain(value, 80))
        self.assertEqual(self.plain("x" * 100, 40), "x" * 40)        # (the helper itself)
        got = self.only({"id": "a", "name": "A", "labels": {"running": "Up"}})
        self.assertEqual((got["label_running"], got["label_stopped"]), ("Up", ""))
        for labels in ("Up", ["Up"], 3, None, True):
            with self.subTest(labels=labels):
                got = self.only({"id": "a", "name": "A", "labels": labels})
                self.assertEqual((got["label_running"], got["label_stopped"]), ("", ""))

    def test_the_status_may_replace_the_busy_text_only_when_told_to(self):
        for value, want in ((True, True), (False, False), ("true", False), (1, False), (None, False)):
            with self.subTest(value=value):
                got = self.only({"id": "a", "name": "A", "status_replaces_busy_text": value})
                self.assertIs(got["status_replaces_busy"], want)

    # --- status_cache_seconds: a slow status command runs now and then ---

    def cached(self, seconds, out="line one", **over):
        self.status_cmd = self.command("slow", out)
        self.entries({"id": "docs", "name": "Docs", "url": "http://127.0.0.1:1", "status_command": [self.status_cmd],
                      "status_cache_seconds": seconds, **over})
        return self

    def poll(self, now, **env):
        return self.doc("services", now=now, **self.fakes(**env))["services"][0]

    def cache_file(self):
        return self.state / "cache" / "docs.status"

    def test_a_cached_status_is_reused_until_it_expires(self):
        self.cached(300)
        got = self.poll(T0)
        self.assertEqual((got["running"], got["status"]), (True, "line one"))
        self.assertEqual(len(self.logged()), 1)
        self.set_command("slow", "line two")                 # the command would say something else now
        for later in (T0 + 1, T0 + 299):
            got = self.poll(later)
            self.assertEqual((got["running"], got["status"]), (True, "line one"), later)
        self.assertEqual(len(self.logged()), 1)              # not run again
        got = self.poll(T0 + 300)                            # expired: run again, and cache the new line
        self.assertEqual(got["status"], "line two")
        self.assertEqual(len(self.logged()), 2)
        self.assertEqual(self.poll(T0 + 301)["status"], "line two")
        self.assertEqual(len(self.logged()), 2)

    def test_the_cache_file_is_private_and_written_whole(self):
        self.cached(60)
        self.poll(T0)
        self.assertEqual(sorted(p.name for p in (self.state / "cache").iterdir()), ["docs.status"])
        self.assertEqual(stat.S_IMODE(self.cache_file().stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((self.state / "cache").stat().st_mode), 0o700)

    def test_without_the_option_nothing_is_cached(self):
        for seconds in (0, -1, 1.5, "300", True, None, [300]):
            with self.subTest(seconds=seconds):
                self.log.unlink(missing_ok=True)
                self.cached(seconds)
                self.poll(T0)
                self.poll(T0 + 1)
                self.assertEqual(len(self.logged()), 2)
                self.assertFalse((self.state / "cache").exists())
        self.entries({"id": "docs", "name": "Docs", "status_command": [self.command("slow", "x")]})
        self.poll(T0)
        self.assertFalse((self.state / "cache").exists())

    def test_the_cache_is_capped_at_an_hour(self):
        self.cached(100000)
        self.poll(T0)
        self.poll(T0 + 3599)
        self.assertEqual(len(self.logged()), 1)
        self.poll(T0 + 3600)
        self.assertEqual(len(self.logged()), 2)

    def test_changing_the_command_throws_the_cache_away(self):
        self.cached(300)
        self.poll(T0)
        self.entries({"id": "docs", "name": "Docs", "url": "http://127.0.0.1:1", "status_cache_seconds": 300,
                      "status_command": [self.status_cmd, "another-argument"]})
        got = self.poll(T0 + 1)
        self.assertEqual(len(self.logged()), 3)              # the first run (2 lines: path only) plus this one (path and the argument)
        self.poll(T0 + 2)
        self.assertEqual(len(self.logged()), 3)              # and the new command is cached in its turn

    def test_a_failed_run_keeps_the_good_line_and_the_line_still_expires(self):
        self.cached(300)
        self.poll(T0)
        good = self.cache_file().read_bytes()
        self.set_command("slow", "boom", rc=1)
        got = self.poll(T0 + 400)                            # expired, the command fails
        self.assertEqual((got["running"], got["status"]), (False, ""))
        self.assertEqual(self.cache_file().read_bytes(), good)     # not overwritten by a failure
        self.set_command("slow", "back again")
        self.assertEqual(self.poll(T0 + 401)["status"], "back again")
        self.assertNotEqual(self.cache_file().read_bytes(), good)

    def test_a_service_without_a_unit_keeps_running_while_its_cached_line_is_fresh(self):
        self.cached(300)
        self.assertTrue(self.poll(T0)["running"])
        self.set_command("slow", "x", rc=1)
        self.assertTrue(self.poll(T0 + 10)["running"])       # the line, and the success behind it, are cached together
        self.assertFalse(self.poll(T0 + 301)["running"])

    def test_a_damaged_cache_file_is_ignored_and_replaced(self):
        self.cached(300)
        for text in (b"", b"x", b"abc\n", b"123\n", b"123\nkey\n", b"\xff\xfe\x00\n\n\n", b"-5\nk\nl\n", b"99999999999999999999\nk\nl\n",
                     f"{T0 + 5000}\nwhatever\nline\n".encode(), b"1e9\nk\nl\n"):
            with self.subTest(text=text):
                self.log.unlink(missing_ok=True)
                (self.state / "cache").mkdir(exist_ok=True)
                self.cache_file().write_bytes(text)
                self.assertEqual(self.poll(T0)["status"], "line one")
                self.assertEqual(len(self.logged()), 1)
                self.assertNotEqual(self.cache_file().read_bytes(), text)

    def test_a_cache_file_from_the_future_is_not_trusted(self):
        self.cached(300)
        self.poll(T0)
        key = self.cache_file().read_text().split("\n")[1]
        self.cache_file().write_bytes(f"{T0 + 5000}\n{key}\nold line\n".encode())
        self.log.unlink()
        self.assertEqual(self.poll(T0)["status"], "line one")
        self.assertEqual(len(self.logged()), 1)

    def test_a_cache_path_that_is_a_directory_does_not_stop_the_poll(self):
        self.cached(300)
        (self.state / "cache").mkdir()
        self.cache_file().mkdir()
        self.assertEqual(self.poll(T0)["status"], "line one")

    def test_the_cached_line_is_cleaned_again_when_it_is_read(self):
        self.cached(300)
        self.poll(T0)
        key = self.cache_file().read_text().split("\n")[1]
        self.cache_file().write_bytes(f"{T0}\n{key}\n<b>x</b>\x1b[31m\x01y\n".encode() + b"z" * 500 + b"\n")
        self.log.unlink()
        self.assertEqual(self.poll(T0 + 1)["status"], "<b>x</b>[31my")
        self.assertFalse(self.log.exists())

    def test_the_busy_count_is_never_cached(self):
        busy = self.command("queue", "4")
        self.entries(self.render(busy_command=[busy], status_command=[self.command("slow", "s")], status_cache_seconds=300))
        for n in range(3):
            self.assertEqual(self.poll(T0 + n)["busy"], 4)
        self.assertEqual(self.logged().count(busy), 3)       # asked every time
        self.assertEqual(self.logged().count(str(self.cmds / "slow")), 1)

    def test_a_stopped_service_is_not_asked_and_its_cache_is_left_alone(self):
        self.entries(self.render(unit="nothing-*", status_command=[self.command("slow", "s")], status_cache_seconds=300))
        self.poll(T0)
        self.assertEqual(self.logged(), [])
        self.assertFalse((self.state / "cache").exists())

    def test_every_service_has_its_own_cache_file(self):
        self.entries(self.render(status_command=[self.command("a", "from a")], status_cache_seconds=300),
                     {"id": "docs", "name": "D", "status_command": [self.command("b", "from b")], "status_cache_seconds": 300})
        docu = self.doc("services", now=T0, **self.fakes())
        self.assertEqual([s["status"] for s in docu["services"]], ["from a", "from b"])
        self.assertEqual(sorted(p.name for p in (self.state / "cache").iterdir()), ["docs.status", "render.status"])

    # --- the probes and the GPU ---

    def test_gpu_only_with_the_flag(self):
        self.assertIsNone(self.doc("services", **self.fakes())["gpu"])
        self.assertEqual(self.calls_of("nvidia-smi"), [])
        self.assertIsNotNone(self.doc("services", "--gpu", **self.fakes())["gpu"])

    def test_gpu_omitted_in_quiet(self):
        self.entries(self.render())
        (self.state / "quiet").write_text("")
        docu = self.doc("services", "--gpu", **self.fakes())
        self.assertIsNone(docu["gpu"])
        self.assertEqual(self.calls_of("nvidia-smi"), [])
        self.assertTrue(docu["services"][0]["running"])  # the other probes still run

    def test_gpu_readings(self):
        cases = [
            ("412.34, 18637, 64", {"power_w": 412, "mem_gb": 18.2, "temp_c": 64}),
            ("99.5, 1536, 40", {"power_w": 100, "mem_gb": 1.5, "temp_c": 40}),
            ("9.4, 1000, 33", {"power_w": 9, "mem_gb": 1.0, "temp_c": 33}),
            ("0.00, 0, 0", {"power_w": 0, "mem_gb": 0, "temp_c": 0}),
            ("598.7, 32607, 79\n10.1, 100, 30", {"power_w": 599, "mem_gb": 31.8, "temp_c": 79}),  # the first GPU
            ("412.34,18637,64", {"power_w": 412, "mem_gb": 18.2, "temp_c": 64}),
            ("518.09, 31758, 67.14", {"power_w": 518, "mem_gb": 31, "temp_c": 67.14}),  # as the 620 driver prints it
        ]
        for out, want in cases:
            with self.subTest(out=out):
                self.assertEqual(self.doc("services", "--gpu", **self.fakes(FAKE_SMI_OUT=out))["gpu"], want)

    def test_gpu_unreadable(self):
        for out in ("[N/A], 1000, 40", "", "garbage", "1, 2", "1, 2, x", "Failed to initialize NVML"):
            with self.subTest(out=out):
                self.assertIsNone(self.doc("services", "--gpu", **self.fakes(FAKE_SMI_OUT=out))["gpu"])

    def test_every_probe_failing_still_exits_0_with_the_entries_down(self):
        self.entries(self.render(busy_command=[self.command("queue", "3")], status_command=[self.command("changes", "x")]))
        for args in (("services",), ("services", "--gpu")):
            with self.subTest(args=args):
                done = self.run_status(*args, FAKE_SYSTEMCTL_FAIL="1", FAKE_SMI_FAIL="1")
                self.assertEqual((done.returncode, done.stderr), (0, b""))
                docu = json.loads(done.stdout)
                self.assertEqual(docu["gpu"], None)
                self.assertEqual([s["running"] for s in docu["services"]], [False])

    def test_services_without_the_tools(self):
        # neither systemctl nor nvidia-smi can be found
        self.entries(self.render(), {"id": "docs", "name": "D"})
        done = self.run_status("services", "--gpu", path=self.bare_path(["jq", "timeout"]))
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        self.assertEqual([s["running"] for s in json.loads(done.stdout)["services"]], [False, False])

    def test_hung_probes_are_cut_off(self):
        self.entries(self.render(busy_command=[self.command("queue", "3", hang=True)],
                                 status_command=[self.command("changes", "x", hang=True)]))
        started = time.monotonic()
        docu = self.doc("services", "--gpu", **self.fakes(FAKE_SMI_HANG="30", CLAWD_COMMAND_TIMEOUT="1"))
        self.assertLess(time.monotonic() - started, 15)
        got = docu["services"][0]
        self.assertEqual((got["running"], got["busy"], got["busy_known"], got["status"]), (True, None, False, ""))
        self.assertIsNone(docu["gpu"])
        started = time.monotonic()
        docu = self.doc("services", "--gpu", **self.fakes(FAKE_SYSTEMCTL_HANG="30"))
        self.assertLess(time.monotonic() - started, 15)
        self.assertIs(docu["services"][0]["running"], False)

    def test_services_never_touch_session_files(self):
        self.entries(self.render())
        self.write_session(sid(1), pid_start="1")  # would be pruned by `sessions`
        self.doc("services", "--gpu", **self.fakes())
        self.assertTrue((self.sessions / f"{sid(1)}.json").exists())

    def test_the_script_makes_no_network_call(self):
        # whatever the entries hold, the only commands it starts are the ones the entries name, systemctl and nvidia-smi
        self.entries(self.render(url="http://127.0.0.1:8000", busy_command=[self.command("queue", "1")]))
        self.doc("services", "--gpu", **self.fakes())
        self.assertEqual(sorted({c["cmd"] for c in self.calls()}), ["nvidia-smi", "systemctl"])


if __name__ == "__main__":
    unittest.main()
