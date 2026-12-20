"""Tests for bin/clawd-status: session files and service probes -> one JSON document for the widget.

Every run uses temp state, config and home folders and a clean environment, so the real folders are never
touched. The service probes (systemctl, nvidia-smi) are the stand-ins in tests/fakebin_status, and the busy and status
commands of the services are small scripts the tests write,
found first on PATH; the real ones are never run.
"""
import json
import os
import shutil
import stat
import subprocess
import tempfile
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

EMPTY = {"sessions": [], "quiet": False, "history": True, "most_urgent": None, "waiting": 0}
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
        self.assertEqual(list(self.doc("sessions")), ["sessions", "quiet", "history", "most_urgent", "waiting"])

    def test_a_session_keeps_the_file_and_gains_the_derived_keys(self):
        written = self.write_session(
            state="working", activity="bash", since=T0 - 42, detail="Bash · ls",
            host="konsole", konsole={"service": ":1.9", "window": "/Windows/2", "session": "/Sessions/5"},
            account={"label": "Work", "color": "#5aa9e6"},
        )
        doc = self.doc("sessions")
        self.assertEqual(len(doc["sessions"]), 1)
        got = doc["sessions"][0]
        self.assertEqual(set(got), SESSION_KEYS | {"station", "rank", "age_s"})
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
            ("working", "bash", 1, 5, "meeting"),
            ("working", "write", 3, 5, "meeting"),
            ("working", "none", 2, 5, "meeting"),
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
