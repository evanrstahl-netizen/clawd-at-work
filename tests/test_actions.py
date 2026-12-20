"""Tests for bin/clawd-go and bin/clawd-service: what the widget runs when a button is clicked.

Every run uses temp state, config and home folders. PATH holds tests/fakebin_actions (qdbus6, systemctl, xdg-open,
konsole, systemd-run) and a folder of symlinks to the few real tools the scripts need, and nothing else, so no real
qdbus6, konsole, systemctl or xdg-open can ever be started. The busy commands of the services are small scripts the tests write. Every fake appends one JSON line to
$FAKE_ACTIONS_LOG; the tests read that log to see exactly which commands ran, in which order.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GO = ROOT / "bin" / "clawd-go"
SERVICE = ROOT / "bin" / "clawd-service"
STATUS = ROOT / "bin" / "clawd-status"
TEMPLATE = ROOT / "kwin" / "raise.js.in"
FAKEBIN = ROOT / "tests" / "fakebin_actions"
# the services.json that ships with the repo: install.sh copies it, and every service test starts from it
EXAMPLE = json.loads((ROOT / "config" / "services.example.json").read_text())

# the exact option list bin/clawd-launch gives systemd-run; what follows `--` is the program and its arguments
SCOPE = ["--user", "--scope", "--collect", "--slice=app.slice", "--quiet", "--"]

# the real tools the scripts (and the fakes) may use
REAL_TOOLS = ["jq", "timeout", "setsid", "mktemp", "rm", "cp", "find", "wc", "stat", "cat", "sleep", "mkdir", "readlink"]

SID = "11111111-2222-4333-8444-555555555555"
KSERVICE = "org.kde.konsole-12345"
KWIN = ["org.kde.KWin", "/Scripting"]
LOAD = "org.kde.kwin.Scripting.loadScript"
START = "org.kde.kwin.Scripting.start"
UNLOAD = "org.kde.kwin.Scripting.unloadScript"
SESSION_LIST = "org.kde.konsole.Window.sessionList"
SET_CURRENT = "org.kde.konsole.Window.setCurrentSession"
PID_OF = ["org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus.GetConnectionUnixProcessID"]

RENDER_UNIT = "render-server-test.service"
RENDER_LINE = f"{RENDER_UNIT} loaded active running [systemd-run] Render server"
MODEL_UNIT = "model-server-test.scope"
MODEL_LINE = f"{MODEL_UNIT} loaded active running [systemd-run] Model server"

def rule(match, out="", rc=0, call=None, exact=False):
    r = {"match": list(match), "out": out, "rc": rc}
    if call is not None:
        r["call"] = call
    if exact:
        r["exact"] = True
    return r


def listing(service, out):
    """What `qdbus6 <service>` (the object list) prints; an exact rule, so it never answers a call on one object."""
    return rule([service], out, exact=True)


class ActionsCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.state = self.tmp / "state"
        self.config = self.tmp / "config"
        self.home = self.tmp / "home"
        self.saved = self.tmp / "saved"
        for d in (self.state, self.config, self.home, self.saved):
            d.mkdir()
        self.sessions = self.state / "sessions"
        self.log = self.tmp / "calls.jsonl"
        bare = self.tmp / "realbin"
        bare.mkdir()
        for name in REAL_TOOLS:
            (bare / name).symlink_to(shutil.which(name))
        self.path = f"{FAKEBIN}:{bare}"

    def env(self, replies=None, **extra):
        env = {
            "PATH": self.path,
            "HOME": str(self.home),
            "CLAWD_STATE_DIR": str(self.state),
            "CLAWD_CONFIG_DIR": str(self.config),
            "CLAWD_RAISE_WAIT": "0",
            "CLAWD_DBUS_TIMEOUT": "5",
            "FAKE_ACTIONS_LOG": str(self.log),
            "FAKE_QDBUS_SAVE_DIR": str(self.saved),
        }
        if replies is not None:
            env["FAKE_QDBUS_REPLIES"] = json.dumps(replies)
        env.update(extra)
        return env

    def run_script(self, script, *args, replies=None, **extra):
        return subprocess.run([str(script), *args], capture_output=True, text=True, env=self.env(replies, **extra), timeout=60)

    def go(self, *args, replies=None, **extra):
        return self.run_script(GO, *args, replies=replies, **extra)

    def service(self, *args, **extra):
        return self.run_script(SERVICE, *args, **extra)

    def calls(self, cmd=None):
        if not self.log.exists():
            return []
        rows = [json.loads(line) for line in self.log.read_text().splitlines()]
        return [r for r in rows if cmd is None or r["cmd"] == cmd]

    def dbus(self):
        """Every qdbus6 call, as its argument list."""
        return [c["args"] for c in self.calls("qdbus6")]

    def wait_for(self, cmd, count=1, seconds=5):
        """The konsole fake is started detached: wait for its log line."""
        end = time.time() + seconds
        while time.time() < end:
            found = self.calls(cmd)
            if len(found) >= count:
                return found
            time.sleep(0.02)
        return self.calls(cmd)

    # --- session files ---

    def write_session(self, sid=SID, **over):
        doc = {
            "session_id": sid, "cwd": "/tmp/work", "project": "work", "state": "waiting", "activity": "none",
            "detail": "Wants to run Bash: ls", "since": 1_000_000, "turn_started": None, "subagents": 0,
            "pid": os.getpid(), "pid_start": "1", "host": "konsole",
            "konsole": {"service": KSERVICE, "window": "/Windows/1", "session": "/Sessions/3"},
            "account": {"label": "Other", "color": "#c8ced4"},
        }
        doc.update(over)
        self.sessions.mkdir(parents=True, exist_ok=True)
        (self.sessions / f"{sid}.json").write_text(json.dumps(doc) + "\n")
        return doc

    def raise_script(self, n=1):
        """The KWin script clawd-go wrote for its n-th raise (the fake qdbus6 keeps a copy)."""
        return (self.saved / f"script-{n}.js").read_text()

    def konsole_replies(self, window="/Windows/1", sessions="3\n1\n", pid=None):
        replies = [
            rule([KSERVICE, window, SESSION_LIST], sessions),
            rule([*KWIN, LOAD], "0\n"),
        ]
        if pid is not None:
            replies.append(rule(PID_OF, f"{pid}\n"))
        return replies

    def only_state_files_left(self):
        """A raise leaves nothing behind in the state folder."""
        return sorted(p.name for p in self.state.iterdir())


class GoKonsole(ActionsCase):
    def test_go_konsole_calls(self):
        self.write_session()
        done = self.go(SID, replies=self.konsole_replies())
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        calls = self.dbus()
        script_file = calls[2][3]
        self.assertEqual(calls, [
            [KSERVICE, "/Windows/1", SESSION_LIST],
            [KSERVICE, "/Windows/1", SET_CURRENT, "3"],
            [*KWIN, LOAD, script_file, "clawdraise"],
            [*KWIN, START],
            [*KWIN, UNLOAD, "clawdraise"],
        ])
        # the script is a temp file in the state folder, and it is gone afterwards
        self.assertEqual(Path(script_file).parent, self.state)
        self.assertFalse(Path(script_file).exists())
        self.assertEqual(self.only_state_files_left(), ["sessions"])
        # the Konsole process (from the service name), nothing left to substitute
        script = self.raise_script()
        self.assertIn("var pid = 12345;", script)
        self.assertIn('var wanted = "";', script)
        self.assertNotIn("@PID@", script)
        self.assertNotIn("@CLASS@", script)

    def test_go_konsole_unique_name_asks_the_bus_for_the_pid(self):
        # Konsole's own KONSOLE_DBUS_SERVICE is its unique bus name (":1.67" here), which holds no pid
        self.write_session(konsole={"service": ":1.67", "window": "/Windows/2", "session": "/Sessions/11"})
        replies = [
            rule([":1.67", "/Windows/2", SESSION_LIST], "11\n4\n"),
            rule(PID_OF, "8476\n"),
            rule([*KWIN, LOAD], "5\n"),
        ]
        done = self.go(SID, replies=replies)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        calls = self.dbus()
        self.assertEqual(calls[:3], [
            [":1.67", "/Windows/2", SESSION_LIST],
            [":1.67", "/Windows/2", SET_CURRENT, "11"],
            [*PID_OF, ":1.67"],
        ])
        self.assertEqual([c[2] for c in calls[3:]], [LOAD, START, UNLOAD])
        self.assertIn("var pid = 8476;", self.raise_script())

    def test_go_tab_gone(self):
        self.write_session()
        replies = [
            rule([KSERVICE, "/Windows/1", SESSION_LIST], "2\n1\n"),  # no 3
            listing(KSERVICE, "/\n/Sessions\n/Sessions/1\n/Sessions/2\n/Windows\n/Windows/1\n"),
        ]
        done = self.go(SID, replies=replies)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (3, "", "tab closed\n"))
        self.assertEqual(self.dbus(), [[KSERVICE, "/Windows/1", SESSION_LIST], [KSERVICE]])
        self.assertEqual(self.only_state_files_left(), ["sessions"])

    def test_go_konsole_gone(self):
        self.write_session()
        done = self.go(SID, replies=[])  # every call fails, as for a service that is not on the bus
        self.assertEqual((done.returncode, done.stdout, done.stderr), (3, "", "Konsole not running\n"))
        for call in self.dbus():
            self.assertNotIn(SET_CURRENT, call)
            self.assertNotIn(LOAD, call)
            self.assertNotIn(START, call)
        self.assertEqual(self.dbus(), [[KSERVICE, "/Windows/1", SESSION_LIST], [KSERVICE]])

    def test_go_konsole_hung_is_cut_off(self):
        self.write_session()
        started = time.monotonic()
        done = self.go(SID, replies=[], FAKE_QDBUS_HANG="30", CLAWD_DBUS_TIMEOUT="1")
        self.assertLess(time.monotonic() - started, 15)
        self.assertEqual((done.returncode, done.stdout), (3, ""))
        self.assertEqual(len(done.stderr.splitlines()), 1)
        for call in self.dbus():
            self.assertNotIn(SET_CURRENT, call)

    def test_go_tab_moved_to_another_window(self):
        # the recorded window has not got the tab any more, but another window of the same Konsole has
        self.write_session()
        replies = [
            rule([KSERVICE, "/Windows/1", SESSION_LIST], "1\n"),
            listing(KSERVICE, "/Sessions/3\n/Windows\n/Windows/1\n/Windows/2\n/Windows/3\n"),
            rule([KSERVICE, "/Windows/2", SESSION_LIST], "9\n8\n"),
            rule([KSERVICE, "/Windows/3", SESSION_LIST], "5\n3\n"),
            rule([*KWIN, LOAD], "0\n"),
        ]
        done = self.go(SID, replies=replies)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        calls = self.dbus()
        self.assertEqual(calls[:5], [
            [KSERVICE, "/Windows/1", SESSION_LIST],
            [KSERVICE],
            [KSERVICE, "/Windows/2", SESSION_LIST],
            [KSERVICE, "/Windows/3", SESSION_LIST],
            [KSERVICE, "/Windows/3", SET_CURRENT, "3"],
        ])
        self.assertEqual([c[2] for c in calls[5:]], [LOAD, START, UNLOAD])

    def test_go_recorded_window_object_is_gone_but_konsole_lives(self):
        self.write_session()
        replies = [
            listing(KSERVICE, "/Windows\n/Windows/4\n"),  # /Windows/1 is not there: its sessionList call fails
            rule([KSERVICE, "/Windows/4", SESSION_LIST], "3\n"),
            rule([*KWIN, LOAD], "0\n"),
        ]
        done = self.go(SID, replies=replies)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertIn([KSERVICE, "/Windows/4", SET_CURRENT, "3"], self.dbus())

    def test_go_only_the_exact_session_number_counts(self):
        # "13", "30" and "3x" are not session 3
        self.write_session()
        replies = [rule([KSERVICE, "/Windows/1", SESSION_LIST], "13\n30\n23\n"), listing(KSERVICE, "/Windows/1\n")]
        done = self.go(SID, replies=replies)
        self.assertEqual((done.returncode, done.stderr), (3, "tab closed\n"))
        self.assertNotIn(SET_CURRENT, [c[2] for c in self.dbus() if len(c) > 2])

    def test_go_switch_fails(self):
        self.write_session()
        replies = [rule([KSERVICE, "/Windows/1", SESSION_LIST], "3\n"), rule([KSERVICE, "/Windows/1", SET_CURRENT], rc=1)]
        done = self.go(SID, replies=replies)
        self.assertEqual((done.returncode, done.stdout), (3, ""))
        self.assertEqual(len(done.stderr.splitlines()), 1)
        self.assertEqual([c[2] for c in self.dbus() if len(c) > 2], [SESSION_LIST, SET_CURRENT])  # no raise

    def test_go_raise_fails_after_the_switch(self):
        self.write_session()
        replies = [rule([KSERVICE, "/Windows/1", SESSION_LIST], "3\n"), rule([*KWIN, LOAD], rc=1)]
        done = self.go(SID, replies=replies)
        self.assertEqual((done.returncode, done.stdout), (3, ""))
        self.assertEqual(len(done.stderr.splitlines()), 1)
        self.assertIn(SET_CURRENT, [c[2] for c in self.dbus() if len(c) > 2])
        self.assertEqual(self.only_state_files_left(), ["sessions"])  # the script file is gone

    def test_go_start_fails_still_unloads_and_cleans_up(self):
        self.write_session()
        replies = self.konsole_replies() + [rule([*KWIN, START], rc=1)]
        done = self.go(SID, replies=replies)
        self.assertEqual((done.returncode, done.stdout), (3, ""))
        self.assertEqual(len(done.stderr.splitlines()), 1)
        self.assertEqual([c[2] for c in self.dbus()][-2:], [START, UNLOAD])
        self.assertEqual(self.only_state_files_left(), ["sessions"])

    def test_go_replaces_a_script_left_loaded_by_an_earlier_run(self):
        # KWin answers -1 when "clawdraise" is still loaded (a run killed between load and unload)
        self.write_session()
        replies = [
            rule([KSERVICE, "/Windows/1", SESSION_LIST], "3\n"),
            rule([*KWIN, LOAD], "-1\n", call=1),
            rule([*KWIN, LOAD], "2\n", call=2),
        ]
        done = self.go(SID, replies=replies)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual([c[2] for c in self.dbus()][2:], [LOAD, UNLOAD, LOAD, START, UNLOAD])

    def test_go_gives_up_when_kwin_keeps_refusing(self):
        self.write_session()
        replies = [rule([KSERVICE, "/Windows/1", SESSION_LIST], "3\n"), rule([*KWIN, LOAD], "-1\n")]
        done = self.go(SID, replies=replies)
        self.assertEqual((done.returncode, done.stdout), (3, ""))
        self.assertEqual(len(done.stderr.splitlines()), 1)
        self.assertNotIn(START, [c[2] for c in self.dbus() if len(c) > 2])
        self.assertEqual(self.only_state_files_left(), ["sessions"])

    def test_go_can_wait_before_unloading(self):
        # off by default (KWin 6.8.4 runs the script inside `start`); CLAWD_RAISE_WAIT is for a KWin that reads it late
        self.write_session()
        started = time.monotonic()
        done = self.go(SID, replies=self.konsole_replies(), CLAWD_RAISE_WAIT="0.4")
        self.assertEqual(done.returncode, 0)
        self.assertGreaterEqual(time.monotonic() - started, 0.4)


class GoOtherHosts(ActionsCase):
    def test_go_code_host(self):
        self.write_session(host="code", konsole=None)
        done = self.go(SID, replies=[rule([*KWIN, LOAD], "0\n")])
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        calls = self.dbus()
        script_file = calls[0][3]
        self.assertEqual(calls, [
            [*KWIN, LOAD, script_file, "clawdraise"],
            [*KWIN, START],
            [*KWIN, UNLOAD, "clawdraise"],
        ])
        script = self.raise_script()
        self.assertIn("var pid = 0;", script)
        self.assertIn('var wanted = "code-oss";', script)
        self.assertFalse(Path(script_file).exists())

    def test_go_desktop_host(self):
        self.write_session(host="desktop", konsole=None)
        done = self.go(SID, replies=[rule([*KWIN, LOAD], "0\n")])
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual([c[2] for c in self.dbus()], [LOAD, START, UNLOAD])
        script = self.raise_script()
        self.assertIn("var pid = 0;", script)
        self.assertIn('var wanted = "claude-desktop";', script)

    def test_go_other_host_has_nowhere_to_go(self):
        self.write_session(host="other", konsole=None)
        done = self.go(SID, replies=[])
        self.assertEqual((done.returncode, done.stdout), (3, ""))
        self.assertEqual(len(done.stderr.splitlines()), 1)
        self.assertEqual(self.dbus(), [])

    def test_go_konsole_host_without_an_address(self):
        for konsole in (None, {}, {"service": KSERVICE}, "x"):
            with self.subTest(konsole=konsole):
                self.write_session(konsole=konsole)
                done = self.go(SID, replies=[])
                self.assertEqual((done.returncode, done.stdout), (3, ""))
                self.assertEqual(len(done.stderr.splitlines()), 1)
                self.assertEqual(self.dbus(), [])

    def test_go_konsole_addresses_are_checked_before_use(self):
        bad = [
            {"service": "-x", "window": "/Windows/1", "session": "/Sessions/3"},
            {"service": "org.kde.konsole-1; rm -rf ~", "window": "/Windows/1", "session": "/Sessions/3"},
            {"service": KSERVICE, "window": "/Windows/1/../../x", "session": "/Sessions/3"},
            {"service": KSERVICE, "window": "/Windows/1", "session": "/Sessions/x"},
            {"service": KSERVICE, "window": "/Windows/1", "session": "/Sessions/3\n/Sessions/4"},
            {"service": KSERVICE, "window": "/Windows/", "session": "/Sessions/3"},
            {"service": KSERVICE, "window": "/Windows/1", "session": "3"},
            {"service": 12345, "window": "/Windows/1", "session": "/Sessions/3"},
        ]
        for konsole in bad:
            with self.subTest(konsole=konsole):
                self.write_session(konsole=konsole)
                done = self.go(SID, replies=[])
                self.assertEqual((done.returncode, done.stdout), (3, ""))
                self.assertEqual(len(done.stderr.splitlines()), 1)
                self.assertEqual(self.dbus(), [])


class GoSessionIds(ActionsCase):
    def test_go_unknown_session(self):
        done = self.go(SID, replies=[])
        self.assertEqual((done.returncode, done.stdout, done.stderr), (3, "", "unknown session\n"))
        self.write_session("other-id")
        done = self.go(SID, replies=[])
        self.assertEqual((done.returncode, done.stderr), (3, "unknown session\n"))
        self.assertEqual(self.dbus(), [])

    def test_go_unreadable_session_files(self):
        self.sessions.mkdir()
        for text in ("", "{", "[]", '"x"', "null"):
            with self.subTest(text=text):
                (self.sessions / f"{SID}.json").write_text(text)
                done = self.go(SID, replies=[])
                self.assertEqual((done.returncode, done.stdout), (3, ""))
                self.assertEqual(len(done.stderr.splitlines()), 1)
        (self.sessions / f"{SID}.json").unlink()
        (self.sessions / f"{SID}.json").mkdir()  # named like a session but not a file
        done = self.go(SID, replies=[])
        self.assertEqual((done.returncode, done.stderr), (3, "unknown session\n"))
        self.assertEqual(self.dbus(), [])

    def test_go_session_ids_are_checked_before_they_reach_a_path(self):
        (self.state / "outside.json").write_text(json.dumps({"host": "other"}))
        self.write_session()
        for bad in ("", "../outside", "a/b", "..", ".", "a b", "a\nb", "é", "a" * 129, "a;b", "$(x)"):
            with self.subTest(sid=bad):
                done = self.go(bad, replies=[])
                self.assertEqual(done.returncode, 2)
                self.assertEqual(done.stdout, "")
                self.assertEqual(len(done.stderr.splitlines()), 1)
        self.assertEqual(self.dbus(), [])
        done = self.go("a" * 128, replies=[])
        self.assertEqual((done.returncode, done.stderr), (3, "unknown session\n"))  # the longest allowed id

    def test_go_ids_starting_with_a_dash(self):
        # the hook calls `clawd-go "$sid"`: an id that looks like an option is still an id
        self.write_session("-abc-def")
        for args in (("-abc-def",), ("--", "-abc-def")):
            with self.subTest(args=args):
                self.log.unlink(missing_ok=True)
                done = self.go(*args, replies=self.konsole_replies())
                self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
                self.assertIn(SET_CURRENT, [c[2] for c in self.dbus() if len(c) > 2])
        for odd in ("-h", "--help", "-", "--x"):
            with self.subTest(odd=odd):
                done = self.go(odd, replies=[])
                self.assertEqual((done.returncode, done.stderr), (3, "unknown session\n"))

    def test_go_usage(self):
        for args in ((), (SID, SID), ("--",), ("--", SID, SID)):
            with self.subTest(args=args):
                done = self.go(*args, replies=[])
                self.assertEqual(done.returncode, 2)
                self.assertEqual(done.stdout, "")
                self.assertIn("usage", done.stderr.lower())
        self.assertEqual(self.dbus(), [])

    def test_go_ignores_the_stdin_it_is_given(self):
        self.write_session()
        done = subprocess.run([str(GO), SID], input="3\n", capture_output=True, text=True, timeout=60,
                              env=self.env(self.konsole_replies()))
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_go_awkward_strings_in_the_session_file(self):
        # the project name and detail are never looked at, whatever they hold
        self.write_session(cwd='/tmp/a "b"\n c/é', project="x\ty", detail="$(touch pwned)\n`id`")
        done = self.go(SID, replies=self.konsole_replies())
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertFalse((Path.cwd() / "pwned").exists())
        self.assertFalse((self.tmp / "pwned").exists())


class RaiseScript(ActionsCase):
    """kwin/raise.js.in is the one piece of KWin script; its placeholders are the whole interface."""

    def test_the_template_has_exactly_the_two_placeholders(self):
        text = TEMPLATE.read_text()
        self.assertEqual(text.count("@PID@"), 1)
        self.assertEqual(text.count("@CLASS@"), 1)
        self.assertIn("var pid = @PID@;", text)
        self.assertIn('var wanted = "@CLASS@";', text)
        for needle in ("workspace.activeWindow", "minimized", "resourceClass", ".pid"):
            self.assertIn(needle, text)

    def test_the_filled_in_script_has_no_placeholder_left(self):
        self.write_session()
        self.go(SID, replies=self.konsole_replies())
        self.assertIsNone(re.search(r"@[A-Z]+@", self.raise_script()))


class ServiceCase(ActionsCase):
    """clawd-service reads its services from $CLAWD_CONFIG_DIR/services.json: each test starts from the file the repo ships
    (config/services.example.json: render, model, docs) and changes what it is about. The busy command of `render` is a small
    script in the temp home that prints what the test has put beside it (see busy())."""

    def setUp(self):
        super().setUp()
        self.write_services(EXAMPLE)
        self.queue = self.home / "apps" / "render-server" / "queue-length.sh"

    def write_services(self, doc):
        """The services.json of this test: a document (written as JSON) or the raw text or bytes to put there."""
        path = self.config / "services.json"
        if isinstance(doc, bytes):
            path.write_bytes(doc)
        else:
            path.write_text(doc if isinstance(doc, str) else json.dumps(doc))

    def entries(self, *entries):
        self.write_services({"services": list(entries)})

    def entry(self, id, **over):
        """The shipped entry with this id, with some keys replaced (a key set to None is dropped)."""
        found = next(e for e in EXAMPLE["services"] if e["id"] == id)
        doc = {**found, **over}
        return {k: v for k, v in doc.items() if v is not None}

    def services_with(self, id, **over):
        """The shipped list with one entry changed."""
        return {"services": [self.entry(e["id"], **(over if e["id"] == id else {})) for e in EXAMPLE["services"]]}

    def script(self, path, out="", rc=0, hang=False):
        """An executable at `path` that prints what is in <path>.out and exits with <path>.rc (or hangs): a busy command."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('#!/bin/bash\n[[ -f "$0.hang" ]] && exec sleep 30\nout=$(< "$0.out"); printf "%s\\n" "$out"\nexit "$(< "$0.rc")"\n')
        path.chmod(0o755)
        Path(str(path) + ".out").write_bytes(out if isinstance(out, bytes) else str(out).encode())
        Path(str(path) + ".rc").write_text(str(rc))
        hang_file = Path(str(path) + ".hang")
        hang_file.write_text("") if hang else hang_file.unlink(missing_ok=True)
        return str(path)

    def busy(self, out="0", rc=0, hang=False):
        return self.script(self.queue, out, rc, hang)

    def fakes(self, units=(RENDER_LINE, MODEL_LINE), queue="0", **extra):
        """The environment of a run: the units the fake systemctl lists, and what the render service's busy command prints."""
        env = {"FAKE_SYSTEMCTL_UNITS": "\n".join(units), "CLAWD_COMMAND_TIMEOUT": "1"}
        if queue is not None:
            self.busy(queue)
        env.update(extra)
        return env

    def stops(self):
        return [c["args"] for c in self.calls("systemctl") if "stop" in c["args"]]

    def make_launchers(self):
        """The programs the shipped services.json starts, as executable files in the temp home."""
        for rel in ("apps/render-server/run.sh", "apps/model-server/run-server.sh"):
            f = self.home / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("#!/bin/sh\n")
            f.chmod(0o755)

    def stand_in_status(self, doc):
        """A copy of clawd-service whose clawd-status (found beside it) says whatever `doc` is."""
        folder = self.tmp / "copy"
        folder.mkdir(exist_ok=True)
        shutil.copy(SERVICE, folder / "clawd-service")
        status = folder / "clawd-status"
        status.write_text("#!/bin/bash\ncat <<'EOF'\n" + (doc if isinstance(doc, str) else json.dumps(doc)) + "\nEOF\n")
        status.chmod(0o755)
        return folder / "clawd-service"

    def run_copy(self, script, *args):
        return subprocess.run([str(script), *args], capture_output=True, text=True, env=self.env(), timeout=60)


class ServiceStop(ServiceCase):
    def test_stop_with_jobs_asks_first(self):
        done = self.service("stop", "render", **self.fakes(queue="3"))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (4, "busy 3\n", ""))
        self.assertEqual(self.stops(), [])

    def test_stop_force(self):
        done = self.service("stop", "render", "--force", **self.fakes(queue="3"))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual(self.stops(), [["--user", "stop", RENDER_UNIT]])

    def test_stop_with_the_flag_in_front(self):
        done = self.service("stop", "--force", "render", **self.fakes(queue="3"))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(self.stops(), [["--user", "stop", RENDER_UNIT]])

    def test_stop_with_no_jobs_needs_no_force(self):
        done = self.service("stop", "render", **self.fakes(queue="0"))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual(self.stops(), [["--user", "stop", RENDER_UNIT]])

    def test_stop_counts_whatever_the_command_prints_as_one_integer(self):
        for out, want in (("3", "busy 3\n"), ("1\nsecond line", "busy 1\n"), (" 12 ", "busy 12\n")):
            with self.subTest(out=out):
                done = self.service("stop", "render", **self.fakes(queue=out))
                self.assertEqual((done.returncode, done.stdout), (4, want))
        self.assertEqual(self.stops(), [])

    def test_stop_with_an_unreadable_count_asks_first(self):
        # the unit runs but the busy command gives no integer: zero would be no reading
        cases = [("garbage", 0, {}), ("3 jobs", 0, {}), ("-1", 0, {}), ("", 0, {}), ("3", 1, {}), ("3", 127, {}),
                 ("3", 0, {"hang": True})]
        for out, rc, extra in cases:
            with self.subTest(out=out, rc=rc, extra=extra):
                self.log.unlink(missing_ok=True)
                self.busy(out, rc, **extra)
                started = time.monotonic()
                done = self.service("stop", "render", **self.fakes(queue=None))
                self.assertEqual((done.returncode, done.stdout, done.stderr), (4, "busy unknown\n", ""))
                self.assertLess(time.monotonic() - started, 15)
                self.assertEqual(self.stops(), [])

    def test_stop_with_an_unreadable_count_and_force(self):
        self.busy("garbage")
        done = self.service("stop", "render", "--force", **self.fakes(queue=None))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual(self.stops(), [["--user", "stop", RENDER_UNIT]])

    def test_a_missing_busy_command_is_unreadable_too(self):
        self.entries(self.entry("render", busy_command=[str(self.tmp / "nowhere" / "queue")]))
        done = self.service("stop", "render", **self.fakes(queue=None))
        self.assertEqual((done.returncode, done.stdout), (4, "busy unknown\n"))

    def test_a_service_with_no_busy_command_stops_without_asking(self):
        done = self.service("stop", "model", **self.fakes(queue="9"))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual(self.stops(), [["--user", "stop", MODEL_UNIT]])

    def test_the_busy_command_of_another_service_does_not_matter(self):
        self.entries(self.entry("render", busy_command=None), self.entry("model", busy_command=[self.busy("5")]))
        self.assertEqual(self.service("stop", "render", **self.fakes(queue=None)).returncode, 0)
        self.assertEqual(self.service("stop", "model", **self.fakes(queue=None)).stdout, "busy 5\n")

    def test_stop_uses_the_unit_clawd_status_reports(self):
        # it asks clawd-status (which asks systemctl for the active units), it does not guess a name
        self.service("stop", "render", "--force", **self.fakes(units=["render-server-other.service loaded active running x"]))
        self.assertEqual(self.stops(), [["--user", "stop", "render-server-other.service"]])
        list_calls = [c["args"] for c in self.calls("systemctl") if "list-units" in c["args"]]
        self.assertEqual(len(list_calls), 1)

    def test_stop_not_running(self):
        for target, units in (("render", [MODEL_LINE]), ("model", [RENDER_LINE]), ("render", []), ("model", [])):
            with self.subTest(target=target, units=units):
                done = self.service("stop", target, "--force", **self.fakes(units=units))
                self.assertEqual((done.returncode, done.stdout, done.stderr), (3, "", "not running\n"))
        self.assertEqual(self.stops(), [])

    def test_stop_systemctl_failing(self):
        done = self.service("stop", "model", **self.fakes(FAKE_STOP_FAIL="1"))
        self.assertEqual((done.returncode, done.stdout), (3, ""))
        self.assertEqual(len(done.stderr.splitlines()), 1)

    def test_stop_of_a_service_without_a_unit_pattern_has_nothing_to_stop(self):
        done = self.service("stop", "docs", **self.fakes())
        self.assertEqual((done.returncode, done.stdout, done.stderr), (3, "", "not running\n"))
        self.assertEqual(self.stops(), [])

    def test_stop_never_touches_other_units(self):
        # clawd-service finds clawd-status beside itself: a copy with a stand-in status can name any unit
        for unit in ("sshd.service", "render-server.service", "model-server.scope", "-render-server-x", "render-server-a b.service",
                     "model-server-$(x).scope", "render-server-x.timer"):
            for target in ("render", "model"):
                with self.subTest(unit=unit, target=target):
                    doc = {"services": [{"id": "render", "running": False, "unit": None, "busy": 0, "busy_known": True},
                                        {"id": "model", "running": False, "unit": None}]}
                    for row in doc["services"]:
                        if row["id"] == target:
                            row.update(running=True, unit=unit)
                    done = self.run_copy(self.stand_in_status(doc), "stop", target, "--force")
                    self.assertEqual(done.returncode, 3)
                    self.assertEqual(len(done.stderr.splitlines()), 1)
        self.assertEqual(self.stops(), [])

    def test_stop_status_unreadable(self):
        for body in ("", "not json", "[]", '{"services": 3}', '{"services": null}', '{"gpu": null}'):
            with self.subTest(body=body):
                done = self.run_copy(self.stand_in_status(body), "stop", "render", "--force")
                self.assertEqual(done.returncode, 3)
                self.assertEqual(len(done.stderr.splitlines()), 1)
        self.assertEqual(self.stops(), [])

    def test_stop_through_a_symlink(self):
        # the widget may be given a symlink to the repo's script: clawd-status is found beside the real file
        link = self.tmp / "linked-clawd-service"
        link.symlink_to(SERVICE)
        done = subprocess.run([str(link), "stop", "model"], capture_output=True, text=True, env=self.env(**self.fakes()), timeout=60)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(self.stops(), [["--user", "stop", MODEL_UNIT]])


class ServiceStart(ServiceCase):
    MODEL_ARGV = ["--new-tab", "-e", "{home}/apps/model-server/run-server.sh", "--model", "{home}/models/your-model.bin"]

    def model_argv(self):
        return [a.format(home=self.home) for a in self.MODEL_ARGV]

    def test_start_asks_when_a_service_it_must_not_run_beside_is_running(self):
        self.make_launchers()
        done = self.service("start", "model", **self.fakes(units=[RENDER_LINE]))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (4, "running render\n", ""))
        time.sleep(0.2)
        self.assertEqual(self.calls("konsole"), [])

    def test_start_force(self):
        self.make_launchers()
        done = self.service("start", "model", "--force", **self.fakes(units=[RENDER_LINE]))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual([c["args"] for c in self.wait_for("konsole")], [self.model_argv()])

    def test_start_when_the_other_is_down(self):
        self.make_launchers()
        done = self.service("start", "model", **self.fakes(units=[]))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual([c["args"] for c in self.wait_for("konsole")], [self.model_argv()])

    def test_only_the_listed_services_make_start_ask(self):
        self.make_launchers()
        done = self.service("start", "render", **self.fakes(units=[MODEL_LINE]))      # render lists nobody
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual(len(self.wait_for("konsole")), 1)

    def test_the_first_running_one_of_the_list_is_named(self):
        self.make_launchers()
        self.entries(self.entry("render"), self.entry("docs", status_command=[self.script(self.tmp / "ok")]),
                     self.entry("model", ask_before_start_if_running=["nothing-here", "docs", "render", "model"]))
        done = self.service("start", "model", **self.fakes(units=[RENDER_LINE]))
        self.assertEqual((done.returncode, done.stdout), (4, "running docs\n"))
        done = self.service("start", "model", **self.fakes(units=[RENDER_LINE], CLAWD_COMMAND_TIMEOUT="1"))
        self.assertEqual(done.stdout, "running docs\n")

    def test_a_service_does_not_ask_about_itself_or_an_unknown_id(self):
        self.make_launchers()
        self.entries(self.entry("model", ask_before_start_if_running=["model", "no-such-service"]))
        done = self.service("start", "model", **self.fakes(units=[]))
        self.assertEqual((done.returncode, done.stdout), (0, ""))

    def test_a_malformed_ask_list_asks_about_nobody(self):
        self.make_launchers()
        for value in ("render", 3, [3, None, ["render"]], ["Render", "has space", ""]):
            with self.subTest(value=value):
                self.entries(self.entry("model", ask_before_start_if_running=value))
                done = self.service("start", "model", **self.fakes(units=[RENDER_LINE]))
                self.assertEqual((done.returncode, done.stdout), (0, ""))
        self.assertEqual(len(self.wait_for("konsole", count=4)), 4)

    def test_start_already_running_even_with_force(self):
        self.make_launchers()
        for args in (("start", "model"), ("start", "model", "--force")):
            with self.subTest(args=args):
                done = self.service(*args, **self.fakes(units=[MODEL_LINE]))
                self.assertEqual((done.returncode, done.stdout, done.stderr), (3, "", "already running\n"))
        time.sleep(0.2)
        self.assertEqual(self.calls("konsole"), [])

    def test_start_needs_its_program(self):
        # the configured program is not there (or not executable): one line, and no Konsole
        done = self.service("start", "model", **self.fakes(units=[]))
        self.assertEqual((done.returncode, done.stdout), (3, ""))
        self.assertEqual(len(done.stderr.splitlines()), 1)
        self.assertIn("run-server.sh", done.stderr)
        self.make_launchers()
        (self.home / "apps" / "model-server" / "run-server.sh").chmod(0o644)
        done = self.service("start", "model", **self.fakes(units=[]))
        self.assertEqual((done.returncode, done.stdout), (3, ""))
        self.assertEqual(len(done.stderr.splitlines()), 1)
        time.sleep(0.2)
        self.assertEqual(self.calls("konsole"), [])

    def test_start_without_the_profile(self):
        self.make_launchers()
        done = self.service("start", "render", **self.fakes(units=[]))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual([c["args"] for c in self.wait_for("konsole")],
                         [["--new-tab", "-e", f"{self.home}/apps/render-server/run.sh"]])

    def test_start_runs_konsole_in_its_own_systemd_scope(self):
        # outside plasmashell's cgroup (bin/clawd-launch): a plasmashell restart must not close the service's terminal
        self.make_launchers()
        done = self.service("start", "render", **self.fakes(units=[]))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.wait_for("konsole")
        self.assertEqual([c["args"] for c in self.calls("systemd-run")],
                         [SCOPE + ["konsole", "--new-tab", "-e", f"{self.home}/apps/render-server/run.sh"]])
        self.log.unlink()
        done = self.service("start", "model", **self.fakes(units=[]))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.wait_for("konsole")
        self.assertEqual([c["args"] for c in self.calls("systemd-run")], [SCOPE + ["konsole", *self.model_argv()]])

    def bare_path(self, name, fakes):
        bare = self.tmp / name
        bare.mkdir()
        for tool in REAL_TOOLS:
            (bare / tool).symlink_to(shutil.which(tool))
        for fake in fakes:
            (bare / fake).symlink_to(FAKEBIN / fake)
        return bare

    def test_start_without_systemd_run_starts_konsole_directly(self):
        self.make_launchers()
        bare = self.bare_path("nosystemd", ("systemctl", "konsole"))
        done = self.service("start", "render", **self.fakes(units=[], PATH=str(bare)))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual([c["args"] for c in self.wait_for("konsole")],
                         [["--new-tab", "-e", f"{self.home}/apps/render-server/run.sh"]])
        self.assertEqual(self.calls("systemd-run"), [])

    def test_start_needs_clawd_launch_beside_the_script(self):
        self.make_launchers()
        lone = self.tmp / "lone"
        lone.mkdir()
        shutil.copy(SERVICE, lone / "clawd-service")
        shutil.copy(SERVICE.parent / "clawd-status", lone / "clawd-status")
        done = subprocess.run([str(lone / "clawd-service"), "start", "render"], capture_output=True, text=True,
                              env=self.env(**self.fakes(units=[])), timeout=60)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (3, "", "clawd-launch not found\n"))
        time.sleep(0.2)
        self.assertEqual(self.calls("konsole"), [])

    def test_start_with_the_profile(self):
        # services.json names a Konsole profile and its file exists: the tab uses it instead of the start command
        self.make_launchers()
        self.write_services(self.services_with("render", konsole_profile="Render"))
        profiles = self.home / ".local" / "share" / "konsole"
        profiles.mkdir(parents=True)
        (profiles / "Render.profile").write_text("[General]\nName=Render\n")
        done = self.service("start", "render", **self.fakes(units=[]))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual([c["args"] for c in self.wait_for("konsole")], [["--new-tab", "--profile", "Render"]])

    def test_a_profile_that_is_not_installed_falls_back_to_the_start_command(self):
        self.make_launchers()
        self.write_services(self.services_with("render", konsole_profile="Render"))
        done = self.service("start", "render", **self.fakes(units=[]))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual([c["args"] for c in self.wait_for("konsole")],
                         [["--new-tab", "-e", f"{self.home}/apps/render-server/run.sh"]])

    def test_a_profile_without_a_start_command_is_enough(self):
        profiles = self.tmp / "profiles"
        profiles.mkdir()
        (profiles / "Render.profile").write_text("[General]\nName=Render\n")
        self.entries(self.entry("render", start=None, konsole_profile="Render"))
        done = self.service("start", "render", **self.fakes(units=[], CLAWD_KONSOLE_DIR=str(profiles)))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual([c["args"] for c in self.wait_for("konsole")], [["--new-tab", "--profile", "Render"]])

    def test_a_profile_name_is_never_a_path(self):
        # the name is looked up as <profile folder>/<name>.profile: a name that climbs out of it is ignored
        (self.tmp / "outside.profile").write_text("[General]\nName=x\n")
        profiles = self.tmp / "profiles"
        profiles.mkdir()
        for name in ("../outside", "/etc/passwd", "-x", "a/../../outside"):
            with self.subTest(name=name):
                self.entries(self.entry("render", start=None, konsole_profile=name))
                done = self.service("start", "render", **self.fakes(units=[], CLAWD_KONSOLE_DIR=str(profiles)))
                self.assertEqual(done.returncode, 3)
                self.assertEqual(len(done.stderr.splitlines()), 1)
        time.sleep(0.2)
        self.assertEqual(self.calls("konsole"), [])

    def test_start_without_konsole(self):
        self.make_launchers()
        bare = self.bare_path("nokonsole", ("systemctl",))
        done = self.service("start", "render", **self.fakes(units=[], PATH=str(bare)))
        self.assertEqual((done.returncode, done.stdout), (3, ""))
        self.assertEqual(len(done.stderr.splitlines()), 1)

    def test_the_tab_starts_with_the_callers_umask(self):
        # clawd-service creates no files, so it keeps the user's umask: the Konsole and its shells inherit it
        self.make_launchers()
        for mask in ("022", "002"):
            with self.subTest(umask=mask):
                self.log.unlink(missing_ok=True)
                done = subprocess.run(["/bin/bash", "-c", f'umask {mask}; exec "$@"', "_", str(SERVICE), "start", "render"],
                                      capture_output=True, text=True, env=self.env(**self.fakes(units=[])), timeout=60)
                self.assertEqual((done.returncode, done.stderr), (0, ""))
                self.assertEqual([c["umask"] for c in self.wait_for("konsole")], ["0" + mask])

    def test_start_returns_without_waiting_for_the_tab(self):
        # the Konsole tab lives on after clawd-service exits; it must not be a child the widget waits for
        self.make_launchers()
        started = time.monotonic()
        done = self.service("start", "render", **self.fakes(units=[]))
        self.assertEqual(done.returncode, 0)
        self.assertLess(time.monotonic() - started, 10)


class ServiceConfig(ServiceCase):
    """What services.json decides, and what happens when it says nothing (or cannot be read)."""

    # words a command line may hold: spaces, quotes, `$`, backticks, globs, options, a lone `--`, non-ASCII
    AWKWARD = ["--name", "two words", 'say "hi"', "it's", "$HOME", "$(touch pwned)", "`touch pwned`", "a;b|c&d", "*",
               "~root", "x=~/y", "  lead and trail  ", "-e", "--", "é"]

    def launcher(self, name="go.sh"):
        f = self.tmp / "tools" / name
        f.parent.mkdir(exist_ok=True)
        f.write_text("#!/bin/sh\n")
        f.chmod(0o755)
        return f

    def test_start_runs_exactly_the_configured_command_line(self):
        launcher = self.launcher()
        for id in ("render", "model"):
            with self.subTest(id=id):
                self.log.unlink(missing_ok=True)
                self.write_services(self.services_with(id, start=[str(launcher), *self.AWKWARD]))
                done = self.service("start", id, **self.fakes(units=[]))
                self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
                want = ["--new-tab", "-e", str(launcher), *self.AWKWARD]
                self.assertEqual([c["args"] for c in self.wait_for("konsole")], [want])
                # through clawd-launch, so in its own systemd scope
                self.assertEqual([c["args"] for c in self.calls("systemd-run")], [SCOPE + ["konsole", *want]])
        self.assertFalse((Path.cwd() / "pwned").exists())
        self.assertFalse((self.tmp / "pwned").exists())

    def test_only_a_leading_tilde_slash_is_expanded(self):
        self.make_launchers()
        self.write_services(self.services_with("model", start=["~/apps/model-server/run-server.sh", "~", "~/m.bin", "~x", "a~/b", "~/"]))
        done = self.service("start", "model", **self.fakes(units=[]))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        home = str(self.home)
        self.assertEqual([c["args"] for c in self.wait_for("konsole")],
                         [["--new-tab", "-e", f"{home}/apps/model-server/run-server.sh", home, f"{home}/m.bin", "~x", "a~/b", f"{home}/"]])

    def test_the_program_may_be_found_on_path(self):
        # a bare name is looked up on PATH like a shell does; the arguments after it are passed on untouched
        self.entries(self.entry("render", start=["konsole", "--not-a-file"]))
        done = self.service("start", "render", **self.fakes(units=[]))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual([c["args"] for c in self.wait_for("konsole")], [["--new-tab", "-e", "konsole", "--not-a-file"]])
        self.entries(self.entry("render", start=["no-such-program-anywhere", "x"]))
        done = self.service("start", "render", **self.fakes(units=[]))
        self.assertEqual((done.returncode, done.stdout), (3, ""))
        self.assertEqual(len(done.stderr.splitlines()), 1)
        self.assertIn("no-such-program-anywhere", done.stderr)

    def assert_one_line_naming_the_file(self, done):
        self.assertEqual((done.returncode, done.stdout), (3, ""))
        self.assertEqual(len(done.stderr.splitlines()), 1, done.stderr)
        self.assertIn(str(self.config / "services.json"), done.stderr)
        for word in ("Traceback", "parse error", "jq:", "line "):
            self.assertNotIn(word, done.stderr)

    def test_start_without_a_start_command_says_which_file_to_edit(self):
        base = {"id": "render", "name": "Render"}
        cases = {
            "no start": {**base},
            "empty start": {**base, "start": []},
            "start is a string": {**base, "start": "run.sh"},
            "start holds a number": {**base, "start": [1]},
            "start holds a list": {**base, "start": [["run.sh"]]},
            "the program is empty": {**base, "start": [""]},
            "the program looks like an option": {**base, "start": ["-e", "x"]},
            "a word holds a line break": {**base, "start": ["a\nb"]},
        }
        for label, entry in cases.items():
            with self.subTest(label=label):
                self.entries(entry)
                self.assert_one_line_naming_the_file(self.service("start", "render", **self.fakes(units=[])))
        time.sleep(0.2)
        self.assertEqual(self.calls("konsole"), [])

    def test_the_message_shows_the_default_place_with_a_tilde(self):
        (self.config / "services.json").unlink()
        done = subprocess.run([str(SERVICE), "start", "render"], capture_output=True, text=True, timeout=60,
                              env={k: v for k, v in self.env(**self.fakes(units=[])).items() if k != "CLAWD_CONFIG_DIR"})
        self.assertEqual((done.returncode, done.stdout), (3, ""))
        self.assertEqual(done.stderr, "unknown service\n")      # no file: no services at all, so none of them is known

    def test_the_message_of_a_service_without_a_command_shows_the_default_place_with_a_tilde(self):
        folder = self.home / ".config" / "clawd-panel"
        folder.mkdir(parents=True)
        (folder / "services.json").write_text(json.dumps({"services": [{"id": "render"}]}))
        done = subprocess.run([str(SERVICE), "start", "render"], capture_output=True, text=True, timeout=60,
                              env={k: v for k, v in self.env(**self.fakes(units=[])).items() if k != "CLAWD_CONFIG_DIR"})
        self.assertEqual((done.returncode, done.stdout), (3, ""))
        self.assertEqual(done.stderr.count("\n"), 1)
        self.assertIn("~/.config/clawd-panel/services.json", done.stderr)

    def test_an_id_that_is_not_configured_is_an_unknown_service(self):
        for action in ("open", "start", "stop"):
            for id in ("nothing-here", "model2", "a", "x" * 32):
                with self.subTest(action=action, id=id):
                    done = self.service(action, id, "--force", **self.fakes())
                    self.assertEqual((done.returncode, done.stdout, done.stderr), (3, "", "unknown service\n"))
        self.assertEqual(self.calls("xdg-open"), [])
        self.assertEqual(self.stops(), [])

    def test_a_file_that_is_not_json_means_no_services(self):
        broken = [b"", b"{", b"}", b"[]", b"null", b'"x"', b"3", b"true", b'{"services": ', b"\xff\xfe\x00{}", b"{} {}",
                  b'{"services": [{"id": "render", "start": ["/bin/true"]}]} trailing', b"# a comment", b'{"services": "render"}',
                  b'{"services": {"id": "render"}}']
        for text in broken:
            for args in (("start", "render"), ("open", "render"), ("stop", "render", "--force"), ("stop", "model")):
                with self.subTest(text=text, args=args):
                    self.write_services(text)
                    done = self.service(*args, **self.fakes())
                    self.assertEqual((done.returncode, done.stdout, done.stderr), (3, "", "unknown service\n"))
        self.assertEqual(self.stops(), [])
        self.assertEqual(self.calls("xdg-open"), [])
        time.sleep(0.2)
        self.assertEqual(self.calls("konsole"), [])

    def test_a_service_with_an_invalid_or_repeated_id_is_ignored_and_the_others_work(self):
        self.make_launchers()
        self.entries({"id": "Bad Id", "name": "x", "unit": "render-server-*", "start": ["/bin/true"]},
                     {"id": "model", "name": "M", "unit": "model-server-*"},
                     {"id": "model", "name": "again", "unit": "render-server-*"},
                     self.entry("render"))
        for id in ("Bad Id", "Bad-Id"):
            self.assertIn(self.service("stop", id, "--force", **self.fakes()).returncode, (2, 3))
        done = self.service("stop", "model", **self.fakes())
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(self.stops(), [["--user", "stop", MODEL_UNIT]])    # the first `model` holds, the repeat is ignored
        done = self.service("start", "render", **self.fakes(units=[]))
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_a_ninth_service_is_not_there(self):
        self.entries(*[{"id": f"svc-{n}", "name": f"S{n}", "start": ["/bin/true"]} for n in range(9)])
        done = self.service("start", "svc-7", **self.fakes(units=[]))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        done = self.service("start", "svc-8", **self.fakes(units=[]))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (3, "", "unknown service\n"))

    def test_stop_follows_the_configured_unit_pattern(self):
        self.entries(self.entry("render", unit="my-render-*.service"), self.entry("model", unit="my-model@*.service"))
        units = ["my-render-7.service loaded active running x", "my-model@a.service loaded active running y", RENDER_LINE, MODEL_LINE]
        done = self.service("stop", "render", "--force", **self.fakes(units=units))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        done = self.service("stop", "model", **self.fakes(units=units))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual(self.stops(), [["--user", "stop", "my-render-7.service"], ["--user", "stop", "my-model@a.service"]])
        # the units the old patterns would have matched are not these services any more
        self.log.unlink()
        done = self.service("stop", "render", "--force", **self.fakes(units=[RENDER_LINE]))
        self.assertEqual((done.returncode, done.stderr), (3, "not running\n"))
        self.assertEqual(self.stops(), [])

    def test_a_pattern_that_matches_unrelated_units_is_the_users_to_answer_for(self):
        # `*` matches everything the status lists; the script still only stops what that pattern matches, and a unit it
        # does not match (below) is never stopped
        self.entries(self.entry("render", unit="*"))
        done = self.service("stop", "render", "--force", **self.fakes(units=["sshd.service loaded active running x"]))
        self.assertEqual(done.returncode, 0)
        self.assertEqual(self.stops(), [["--user", "stop", "sshd.service"]])

    def test_stop_checks_the_unit_against_its_own_copy_of_the_pattern(self):
        # whatever clawd-status says, a unit that does not match the pattern in services.json is not stopped
        self.entries(self.entry("render", unit="my-render-*.service"))
        for unit in ("render-server-test.service", "sshd.service", "my-render.service", "xmy-render-1.service", "my-render-a b.service",
                     "my-render-$(x).service", "-my-render-1.service"):
            with self.subTest(unit=unit):
                doc = {"services": [{"id": "render", "running": True, "unit": unit, "busy": 0, "busy_known": True}]}
                done = self.run_copy(self.stand_in_status(doc), "stop", "render", "--force")
                self.assertEqual(done.returncode, 3)
                self.assertEqual(len(done.stderr.splitlines()), 1)
        self.assertEqual(self.stops(), [])

    def test_stop_without_a_unit_pattern_stops_nothing(self):
        self.entries(self.entry("render", unit=None))
        doc = {"services": [{"id": "render", "running": True, "unit": "render-server-1.service", "busy": 0, "busy_known": True}]}
        self.assert_one_line_naming_the_file(self.run_copy(self.stand_in_status(doc), "stop", "render", "--force"))
        self.assertEqual(self.stops(), [])

    def test_unit_patterns_are_checked_before_they_are_used(self):
        # a pattern is a unit name with `*`, `?` and `[...]`; anything else in it makes it not set
        for pattern in ("", "-x*", "a b*", "a;b*", "a$(x)*", "a/b*", "a\nb*", 3, ["a*"], None):
            with self.subTest(pattern=pattern):
                self.entries(self.entry("render", unit=pattern))
                doc = {"services": [{"id": "render", "running": True, "unit": "render-server-test.service", "busy": 0, "busy_known": True}]}
                done = self.run_copy(self.stand_in_status(doc), "stop", "render", "--force")
                self.assertEqual(done.returncode, 3)
                self.assertEqual(len(done.stderr.splitlines()), 1)
        self.assertEqual(self.stops(), [])

    def test_the_safety_rules_hold_with_any_configuration(self):
        # busy and the ask-before-start do not depend on what else services.json holds
        self.make_launchers()
        self.entries(self.entry("render", name="Anything", konsole_profile="X", url=None), self.entry("model"))
        done = self.service("stop", "render", **self.fakes(queue="3"))
        self.assertEqual((done.returncode, done.stdout), (4, "busy 3\n"))
        done = self.service("stop", "render", **self.fakes(queue="nonsense"))
        self.assertEqual((done.returncode, done.stdout), (4, "busy unknown\n"))
        done = self.service("start", "model", **self.fakes(units=[RENDER_LINE]))
        self.assertEqual((done.returncode, done.stdout), (4, "running render\n"))
        self.assertEqual(self.stops(), [])
        time.sleep(0.2)
        self.assertEqual(self.calls("konsole"), [])


class ServiceOpen(ServiceCase):
    def test_open_goes_to_the_configured_address(self):
        done = self.service("open", "render", **self.fakes())
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual([c["args"] for c in self.calls("xdg-open")], [["http://127.0.0.1:8000"]])
        done = self.service("open", "docs", **self.fakes())
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual(self.calls("xdg-open")[-1]["args"], ["http://127.0.0.1:8001"])

    def test_open_with_another_address(self):
        self.write_services(self.services_with("render", url="https://render.example:9443/ui/?a=b&c=d"))
        done = self.service("open", "render", **self.fakes())
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual([c["args"] for c in self.calls("xdg-open")], [["https://render.example:9443/ui/?a=b&c=d"]])

    def test_open_without_an_address_says_which_file_to_edit(self):
        for entry in ({"id": "render"}, {"id": "render", "url": ""}, {"id": "render", "url": 8000}):
            with self.subTest(entry=entry):
                self.entries(entry)
                done = self.service("open", "render", **self.fakes())
                self.assertEqual((done.returncode, done.stdout), (3, ""))
                self.assertEqual(len(done.stderr.splitlines()), 1)
                self.assertIn(str(self.config / "services.json"), done.stderr)
        self.assertEqual(self.calls("xdg-open"), [])

    def test_open_only_opens_a_web_address(self):
        # the string goes to xdg-open, which opens whatever it is given
        for url in ("file:///etc/passwd", "javascript:alert(1)", "-x", "ftp://x/", "http://a b/", "http://", "127.0.0.1:8000",
                    "http://x/\nhttp://y/"):
            with self.subTest(url=url):
                self.write_services(self.services_with("render", url=url))
                done = self.service("open", "render", **self.fakes())
                self.assertEqual((done.returncode, done.stdout), (3, ""))
                self.assertEqual(len(done.stderr.splitlines()), 1)
        self.assertEqual(self.calls("xdg-open"), [])

    def test_open_with_no_handler(self):
        done = self.service("open", "render", FAKE_XDG_FAIL="1")
        self.assertEqual((done.returncode, done.stdout), (3, ""))
        self.assertEqual(len(done.stderr.splitlines()), 1)


class ServiceOpenCommand(ServiceCase):
    """`open` with a url_command: the address is computed when Open is pressed, and what it prints is untrusted."""

    def address(self, out, rc=0, hang=False, **over):
        """services.json whose render entry has a url_command printing `out`; returns the script's path."""
        path = self.script(self.tmp / "address", out, rc, hang)
        self.entries(self.entry("render", url_command=[path], **over))
        return path

    def opened(self):
        return [c["args"] for c in self.calls("xdg-open")]

    def test_the_command_decides_the_address_and_wins_over_the_url(self):
        self.address("http://127.0.0.1:9000/dashboard?key=abc123&x=1")
        done = self.service("open", "render", **self.fakes())
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual(self.opened(), [["http://127.0.0.1:9000/dashboard?key=abc123&x=1"]])      # not the entry's own url

    def test_an_entry_with_only_a_command_can_be_opened(self):
        path = self.script(self.tmp / "address", "https://render.example/ui")
        self.entries({"id": "render", "name": "R", "url_command": [path]})
        done = self.service("open", "render", **self.fakes())
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(self.opened(), [["https://render.example/ui"]])

    def test_only_the_first_line_counts_and_blanks_around_it_do_not(self):
        for out, want in (("http://127.0.0.1:9/a\nfile:///etc/passwd", "http://127.0.0.1:9/a"), ("  http://127.0.0.1:9/b \t", "http://127.0.0.1:9/b"),
                          ("http://127.0.0.1:9/c\r", "http://127.0.0.1:9/c"), ("http://127.0.0.1:9/d\n\n\n", "http://127.0.0.1:9/d")):
            with self.subTest(out=out):
                self.log.unlink(missing_ok=True)
                self.address(out)
                done = self.service("open", "render", **self.fakes())
                self.assertEqual((done.returncode, done.stderr), (0, ""))
                self.assertEqual(self.opened(), [[want]])

    def test_the_words_of_the_command_arrive_intact(self):
        script = self.tmp / "logging-address"
        script.write_text(f'#!/bin/bash\nprintf "%s\\n" "$@" > "{self.tmp / "args.log"}"\necho http://127.0.0.1:9/ok\n')
        script.chmod(0o755)
        odd = ["two words", 'say "hi"', "it's", "$HOME", "$(touch pwned)", "`id`", "a;b|c", "*", "~x", "é"]
        self.entries(self.entry("render", url_command=[str(script), *odd]))
        done = self.service("open", "render", **self.fakes())
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual((self.tmp / "args.log").read_text().splitlines(), odd)
        self.assertFalse((self.tmp / "pwned").exists())

    def test_a_command_that_fails_prints_nothing_or_hangs_falls_back_to_the_url(self):
        for out, rc, hang in (("http://127.0.0.1:9/never", 1, False), ("http://127.0.0.1:9/never", 127, False), ("", 0, False),
                              ("\n\n", 0, False), ("   ", 0, False), ("http://127.0.0.1:9/never", 0, True)):
            with self.subTest(out=out, rc=rc, hang=hang):
                self.log.unlink(missing_ok=True)
                self.address(out, rc, hang)
                started = time.monotonic()
                done = self.service("open", "render", **self.fakes())
                self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
                self.assertEqual(self.opened(), [["http://127.0.0.1:8000"]])
                self.assertLess(time.monotonic() - started, 10)

    def test_a_command_that_gives_nothing_and_no_url_to_fall_back_to_is_an_error(self):
        for out, rc, hang in (("http://127.0.0.1:9/never", 1, False), ("", 0, False), ("http://127.0.0.1:9/never", 0, True)):
            with self.subTest(out=out, rc=rc, hang=hang):
                self.address(out, rc, hang, url=None)
                done = self.service("open", "render", **self.fakes())
                self.assertEqual((done.returncode, done.stdout), (3, ""))
                self.assertEqual(len(done.stderr.splitlines()), 1)
                self.assertNotIn("Traceback", done.stderr)
        self.assertEqual(self.opened(), [])

    def test_a_missing_command_is_a_failure_too(self):
        self.entries(self.entry("render", url_command=[str(self.tmp / "nowhere" / "address")]))
        done = self.service("open", "render", **self.fakes())
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(self.opened(), [["http://127.0.0.1:8000"]])

    def test_only_a_web_address_without_blanks_or_control_characters_is_opened(self):
        bad = ["file:///etc/passwd", "javascript:alert(1)", "-x", "--help", "ftp://x/", "http://a b/", "http://", "127.0.0.1:8000",
               "Error: the server is not running", "http://x/\x01y", "http://x/\x1b[31m", "http://x/\ty", "http://x/ y", "HTTP://x/",
               "http://x/" + "a" * 3000, "http:/x", "<b>http://x/</b>", "'http://x/'", "http://x/\x7f"]
        for out in bad:
            with self.subTest(out=out[:40]):
                self.address(out)                       # the entry has a url as well: a bad answer is an error, not a fallback
                done = self.service("open", "render", **self.fakes())
                self.assertEqual((done.returncode, done.stdout), (3, ""))
                self.assertEqual(len(done.stderr.splitlines()), 1, done.stderr)
        self.assertEqual(self.opened(), [])

    def test_a_good_address_with_odd_but_legal_characters_is_opened(self):
        for url in ("http://localhost:8080/a%20b?c=d&e=f#g", "https://[::1]:8443/", "http://127.0.0.1:9/$HOME/`x`/;a|b", "http://x-y.example/é"):
            with self.subTest(url=url):
                self.log.unlink(missing_ok=True)
                self.address(url)
                done = self.service("open", "render", **self.fakes())
                self.assertEqual((done.returncode, done.stderr), (0, ""))
                self.assertEqual(self.opened(), [[url]])

    def test_without_a_command_nothing_changes(self):
        done = self.service("open", "render", **self.fakes())
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(self.opened(), [["http://127.0.0.1:8000"]])


class ServiceStartReason(ServiceCase):
    def test_the_reason_is_for_the_widget_the_script_still_prints_only_the_id(self):
        self.make_launchers()
        self.write_services(self.services_with("model", ask_before_start_reason="both want the same GPU"))
        done = self.service("start", "model", **self.fakes(units=[RENDER_LINE]))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (4, "running render\n", ""))


class ServiceUsage(ServiceCase):
    def test_bad_invocations_exit_2_and_run_nothing(self):
        cases = [
            (), ("open",), ("stop",), ("start",), ("fly", "render"), ("stop", "render", "--bogus"), ("stop", "render", "extra"),
            ("stop", "render", "model"), ("stop", "--force"), ("--force",), ("stop", "render", "--force", "--force"),
            ("stop", "render", "-f"), ("", "render"), ("stop", ""), ("open", "render", "--"),
            # an id is [a-z0-9-]+, at most 32 characters
            ("stop", "Render"), ("stop", "a/b"), ("stop", "../x"), ("stop", "a b"), ("stop", "-x"), ("stop", "a.b"), ("stop", "a;b"),
            ("stop", "$(x)"), ("stop", "x" * 33), ("stop", "é"), ("stop", "a\nb"),
        ]
        for args in cases:
            with self.subTest(args=args):
                done = self.service(*args, **self.fakes())
                self.assertEqual(done.returncode, 2)
                self.assertEqual(done.stdout, "")
                self.assertIn("usage", done.stderr.lower())
        self.assertEqual(self.calls(), [])

    def test_nothing_runs_outside_the_fakes(self):
        # the PATH of these tests holds the fakes and a few coreutils: nothing else exists to be started
        for name in ("qdbus6", "systemctl", "xdg-open", "konsole", "systemd-run"):
            self.assertEqual(shutil.which(name, path=self.path), str(FAKEBIN / name))
        for name in ("code", "dolphin", "nvidia-smi", "kioclient", "firefox", "claude", "curl"):
            self.assertIsNone(shutil.which(name, path=self.path))


if __name__ == "__main__":
    unittest.main()
