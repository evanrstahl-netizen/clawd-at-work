"""Tests for bin/clawd-launch: the one place that starts a program for the widget (Konsole, Code, Dolphin) detached and in
a transient systemd scope of its own, outside plasmashell's cgroup.

Every run uses a temp home. PATH holds tests/fakebin_actions (a systemd-run that only logs its arguments and then runs the
command after `--`, and a konsole that opens nothing) and a folder of symlinks to the few real tools the script needs, so
no real systemd-run, Konsole, Code or Dolphin can ever be started.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAUNCH = ROOT / "bin" / "clawd-launch"
FAKEBIN = ROOT / "tests" / "fakebin_actions"

REAL_TOOLS = ["jq", "setsid", "sleep", "cat", "touch"]

# the exact option list bin/clawd-launch gives systemd-run; everything after `--` is the program and its arguments
SCOPE = ["--user", "--scope", "--collect", "--slice=app.slice", "--quiet", "--"]


class LaunchCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.log = self.tmp / "calls.jsonl"
        bare = self.tmp / "realbin"
        bare.mkdir()
        for name in REAL_TOOLS:
            (bare / name).symlink_to(shutil.which(name))
        self.bare = bare
        self.path = f"{FAKEBIN}:{bare}"
        # a program of our own, for what the fake konsole does not do: it takes a moment, prints, and leaves a marker
        self.marker = self.tmp / "marker"
        slow = bare / "slowprog"
        slow.write_text(f'#!/bin/bash\necho "to stdout"; echo "to stderr" >&2\nsleep 1\necho "$@" > {self.marker}\n')
        slow.chmod(0o755)

    def run_launch(self, *args, path=None, cwd=None, env_extra=None, umask=None):
        env = {"HOME": str(self.home), "PATH": path or self.path, "FAKE_ACTIONS_LOG": str(self.log), "LC_ALL": "C.UTF-8"}
        env.update(env_extra or {})
        cmd = [str(LAUNCH), *args]
        if umask is not None:
            cmd = ["/bin/bash", "-c", f'umask {umask}; exec "$@"', "_", *cmd]
        return subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=30, cwd=cwd)

    def calls(self, cmd=None, wait=0.0):
        deadline = time.time() + wait
        while True:
            rows = [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []
            rows = [r for r in rows if cmd is None or r["cmd"] == cmd]
            if rows or time.time() >= deadline:
                return rows
            time.sleep(0.02)


class Scope(LaunchCase):
    def test_runs_the_program_through_systemd_run_in_its_own_scope(self):
        r = self.run_launch("konsole", "--new-tab", "--profile", "Claude · Home")
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        run = self.calls("systemd-run", wait=5)
        self.assertEqual([c["args"] for c in run], [SCOPE + ["konsole", "--new-tab", "--profile", "Claude · Home"]])
        # and systemd-run ran the program
        self.assertEqual([c["args"] for c in self.calls("konsole", wait=5)], [["--new-tab", "--profile", "Claude · Home"]])

    def test_arguments_arrive_as_they_are(self):
        args = ["/tmp/a b", "it's", '"q"', "$(touch x)", "`x`", "--help", "-e", "", "ü · ö", "a;b"]
        r = self.run_launch("konsole", *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.calls("systemd-run", wait=5)[0]["args"], SCOPE + ["konsole", *args])
        self.assertEqual(self.calls("konsole", wait=5)[0]["args"], args)

    def test_the_program_keeps_the_callers_folder_and_umask(self):
        # systemd-run --scope runs the program as itself: nothing about the caller changes
        work = self.tmp / "work dir"
        work.mkdir()
        for mask in ("022", "002"):
            with self.subTest(umask=mask):
                self.log.unlink(missing_ok=True)
                r = self.run_launch("konsole", cwd=work, umask=mask)
                self.assertEqual((r.returncode, r.stderr), (0, ""))
                k = self.calls("konsole", wait=5)[0]
                self.assertEqual((k["cwd"], k["umask"]), (str(work), "0" + mask))

    def test_launching_uses_the_first_systemd_run_on_the_path_and_nothing_else(self):
        r = self.run_launch("konsole")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(self.calls("systemd-run", wait=5)), 1)
        self.assertEqual(len(self.calls("konsole", wait=5)), 1)
        time.sleep(0.2)
        self.assertEqual(len(self.calls()), 2)

    def test_a_failing_systemd_run_starts_nothing_and_the_helper_cannot_tell(self):
        # the program is detached, so whether systemd-run worked is not known here; the program just does not start
        r = self.run_launch("konsole", env_extra={"FAKE_SYSTEMD_RUN_FAIL": "1"})
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        self.assertEqual(len(self.calls("systemd-run", wait=5)), 1)
        time.sleep(0.3)
        self.assertEqual(self.calls("konsole"), [])


class Detached(LaunchCase):
    def test_returns_at_once_and_the_program_runs_on(self):
        started = time.monotonic()
        r = self.run_launch("slowprog", "x y")
        took = time.monotonic() - started
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        self.assertLess(took, 0.9)    # the program sleeps 1 s: the helper did not wait for it
        self.assertFalse(self.marker.exists())
        deadline = time.time() + 6
        while not self.marker.exists() and time.time() < deadline:
            time.sleep(0.05)
        self.assertTrue(self.marker.exists(), "the program did not run on after the helper exited")
        deadline = time.time() + 2
        while not self.marker.read_text() and time.time() < deadline:
            time.sleep(0.05)
        self.assertEqual(self.marker.read_text(), "x y\n")

    def test_the_program_has_no_output_of_its_own_to_the_caller(self):
        # a program that prints must not hold the caller's pipes open (the widget waits for them to close)
        r = self.run_launch("slowprog")
        self.assertEqual((r.stdout, r.stderr), ("", ""))

    def test_the_program_gets_its_own_session(self):
        marker = self.tmp / "sid"
        prog = self.bare / "sessprog"
        prog.write_text(f'#!/bin/bash\nps -o sid= -p $$ > {marker}\n')
        prog.chmod(0o755)
        (self.bare / "ps").symlink_to(shutil.which("ps"))
        r = self.run_launch("sessprog")
        self.assertEqual(r.returncode, 0)
        deadline = time.time() + 5
        while not (marker.exists() and marker.read_text().strip()) and time.time() < deadline:
            time.sleep(0.05)
        sid = marker.read_text().strip()
        self.assertTrue(sid.isdigit())
        self.assertNotEqual(int(sid), os.getsid(0))       # not this test's session, so not the caller's


class WithoutSystemdRun(LaunchCase):
    def bare_path(self):
        """No systemd-run: the real tools, the fake konsole and the program of our own."""
        path = self.tmp / "nosystemd"
        path.mkdir()
        for entry in self.bare.iterdir():
            (path / entry.name).symlink_to(entry.resolve() if entry.is_symlink() else entry)
        (path / "konsole").symlink_to(FAKEBIN / "konsole")
        return str(path)

    def test_falls_back_to_the_program_alone(self):
        r = self.run_launch("konsole", "--new-tab", "-e", "/x y", path=self.bare_path())
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        self.assertEqual([c["args"] for c in self.calls("konsole", wait=5)], [["--new-tab", "-e", "/x y"]])
        self.assertEqual(self.calls("systemd-run"), [])

    def test_the_fallback_is_detached_too(self):
        started = time.monotonic()
        r = self.run_launch("slowprog", path=self.bare_path())
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        self.assertLess(time.monotonic() - started, 0.9)
        deadline = time.time() + 6
        while not self.marker.exists() and time.time() < deadline:
            time.sleep(0.05)
        self.assertTrue(self.marker.exists())


class Refusals(LaunchCase):
    def test_a_program_that_is_not_there_is_a_cannot_and_nothing_starts(self):
        r = self.run_launch("code", "/tmp/x")
        self.assertEqual((r.returncode, r.stdout), (3, ""))
        self.assertEqual(r.stderr, "code not found\n")
        time.sleep(0.2)
        self.assertEqual(self.calls(), [])

    def test_usage_errors_exit_2_with_one_usage_line(self):
        for args in [(), ("",), ("--help",), ("-e", "konsole"), ("--", "konsole")]:
            with self.subTest(args=args):
                r = self.run_launch(*args)
                self.assertEqual(r.returncode, 2)
                self.assertEqual(r.stdout, "")
                self.assertEqual(len(r.stderr.strip().splitlines()), 1)
                self.assertTrue(r.stderr.startswith("usage:"))
        time.sleep(0.2)
        self.assertEqual(self.calls(), [])

    def test_nothing_runs_outside_the_fakes(self):
        for name in ("systemd-run", "konsole"):
            self.assertEqual(shutil.which(name, path=self.path), str(FAKEBIN / name))
        for name in ("code", "dolphin"):
            self.assertIsNone(shutil.which(name, path=self.path))


if __name__ == "__main__":
    unittest.main()
