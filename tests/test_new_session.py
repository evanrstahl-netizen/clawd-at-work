"""Tests for bin/clawd-new-session: the widget's "New session" menu (list the Claude profiles, open one in a Konsole tab).

Every run uses a temp home and a temp Konsole profile folder (CLAWD_KONSOLE_DIR). PATH holds tests/fakebin_actions
(whose konsole opens nothing and logs its arguments to $FAKE_ACTIONS_LOG) and a folder of symlinks to the few real tools
the script needs, so no real Konsole can ever be started.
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
HELPER = ROOT / "bin" / "clawd-new-session"
FAKEBIN = ROOT / "tests" / "fakebin_actions"

# the exact option list the launcher gives systemd-run; what follows `--` is the program and its arguments
SCOPE = ["--user", "--scope", "--collect", "--slice=app.slice", "--quiet", "--"]

REAL_TOOLS = ["jq", "timeout", "setsid", "mktemp", "rm", "cat", "sleep", "mkdir", "sort", "tr", "readlink"]

PROFILE = "[General]\nCommand=fish -C claude\nDirectory=/home/user\nName={name}\nParent=FALLBACK/\n"


class NewSessionCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.home = self.tmp / "home"
        self.konsole_dir = self.tmp / "konsole"
        self.home.mkdir()
        self.konsole_dir.mkdir()
        self.log = self.tmp / "calls.jsonl"
        bare = self.tmp / "realbin"
        bare.mkdir()
        for name in REAL_TOOLS:
            found = shutil.which(name)
            if found:
                (bare / name).symlink_to(found)
        self.bare = bare
        self.path = f"{FAKEBIN}:{bare}"

    def profile(self, stem, name=None, text=None):
        body = text if text is not None else PROFILE.format(name=stem if name is None else name)
        (self.konsole_dir / f"{stem}.profile").write_text(body, encoding="utf-8")

    def run_helper(self, *args, path=None, env_extra=None):
        env = {
            "HOME": str(self.home),
            "PATH": path or self.path,
            "CLAWD_KONSOLE_DIR": str(self.konsole_dir),
            "FAKE_ACTIONS_LOG": str(self.log),
            "LC_ALL": "C.UTF-8",
        }
        env.update(env_extra or {})
        return subprocess.run(["/bin/bash", str(HELPER), *args], env=env, capture_output=True, text=True, timeout=30)

    def calls(self, wait=0.0, cmd=None):
        """The fakes' log lines (konsole is started detached, so a test may have to wait for the line). With `cmd`, only
        that fake's lines (and the wait is for one of them)."""
        deadline = time.time() + wait
        while True:
            rows = [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []
            rows = [r for r in rows if cmd is None or r["cmd"] == cmd]
            if rows or time.time() >= deadline:
                return rows
            time.sleep(0.05)


class ListTests(NewSessionCase):
    def test_lists_the_claude_profiles_by_their_name(self):
        self.profile("Claude · my-project")
        self.profile("Claude · Home")
        r = self.run_helper("list")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(r.stdout.splitlines()), ["Claude · Home", "Claude · my-project"])
        self.assertTrue(r.stdout.endswith("\n"))

    def test_leaves_out_profiles_that_are_not_claude_ones(self):
        self.profile("Render")
        self.profile("Claude · Home")
        self.profile("Shell")
        r = self.run_helper("list")
        self.assertEqual(r.stdout.splitlines(), ["Claude · Home"])

    def test_includes_the_work_profiles_when_installed(self):
        self.profile("Claude · Home")
        self.profile("Claude · Home · Work")
        r = self.run_helper("list")
        self.assertEqual(sorted(r.stdout.splitlines()), ["Claude · Home", "Claude · Home · Work"])

    def test_reads_the_name_key_not_the_file_name(self):
        self.profile("Claude · old-file-name", name="Claude · Fresh name")
        r = self.run_helper("list")
        self.assertEqual(r.stdout.splitlines(), ["Claude · Fresh name"])

    def test_the_name_key_must_sit_in_the_general_section_and_a_file_without_one_is_skipped(self):
        self.profile("Claude · NoName", text="[General]\nCommand=fish\n")
        self.profile("Claude · Other", text="[Other]\nName=Claude · Wrong\n[General]\nName=Claude · Right\n")
        self.profile("Claude · Crlf", text="[General]\r\nName=Claude · Crlf\r\n")
        r = self.run_helper("list")
        self.assertEqual(sorted(r.stdout.splitlines()), ["Claude · Crlf", "Claude · Right"])

    def test_a_name_that_does_not_start_with_the_prefix_is_not_listed(self):
        self.profile("Claude · Sneaky", name="Something else")
        r = self.run_helper("list")
        self.assertEqual(r.stdout, "")

    def test_no_folder_or_no_profiles_is_an_empty_list_not_an_error(self):
        r = self.run_helper("list")
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        shutil.rmtree(self.konsole_dir)
        r = self.run_helper("list")
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_defaults_to_the_konsole_folder_in_the_home(self):
        d = self.home / ".local" / "share" / "konsole"
        d.mkdir(parents=True)
        (d / "Claude · Home.profile").write_text(PROFILE.format(name="Claude · Home"), encoding="utf-8")
        r = self.run_helper("list", env_extra={"CLAWD_KONSOLE_DIR": ""})
        self.assertEqual(r.stdout.splitlines(), ["Claude · Home"])

    def test_never_starts_konsole(self):
        self.profile("Claude · Home")
        self.run_helper("list")
        self.assertEqual(self.calls(wait=0.3), [])


class OpenTests(NewSessionCase):
    def test_opens_a_new_tab_with_the_profile(self):
        self.profile("Claude · Home")
        r = self.run_helper("open", "Claude · Home")
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        calls = self.calls(wait=5, cmd="konsole")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["cmd"], "konsole")
        self.assertEqual(calls[0]["args"], ["--new-tab", "--profile", "Claude · Home"])

    def test_gives_konsole_the_profile_file_name_when_it_differs_from_the_name(self):
        # `konsole --profile` looks a profile up by its file name (without .profile)
        self.profile("Claude · old-file-name", name="Claude · Fresh name")
        r = self.run_helper("open", "Claude · Fresh name")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.calls(wait=5, cmd="konsole")[0]["args"], ["--new-tab", "--profile", "Claude · old-file-name"])

    def test_the_konsole_tab_is_detached_from_the_helper(self):
        self.profile("Claude · Home")
        r = self.run_helper("open", "Claude · Home")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(self.calls(wait=5, cmd="konsole")), 1)

    def test_an_unknown_name_is_refused_and_nothing_starts(self):
        self.profile("Claude · Home")
        r = self.run_helper("open", "Claude · Nope")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(r.stdout, "")
        self.assertIn("no such profile", r.stderr)
        self.assertEqual(self.calls(wait=0.3), [])

    def test_a_name_with_shell_or_option_syntax_is_just_text_and_is_refused(self):
        self.profile("Claude · Home")
        marker = self.tmp / "pwned"
        for bad in [f"Claude · $(touch {marker})", f"`touch {marker}`", "--help", "Claude · Home; touch x", "Render", "", "../konsole/x"]:
            r = self.run_helper("open", bad)
            self.assertIn(r.returncode, (2, 3), bad)
        self.assertFalse(marker.exists())
        self.assertEqual(self.calls(wait=0.3), [])

    def test_a_profile_name_with_quotes_and_spaces_reaches_konsole_as_one_argument(self):
        self.profile("Claude · it's a \"test\"", name="Claude · it's a \"test\"")
        r = self.run_helper("open", "Claude · it's a \"test\"")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.calls(wait=5, cmd="konsole")[0]["args"], ["--new-tab", "--profile", "Claude · it's a \"test\""])

    def test_konsole_is_started_in_its_own_systemd_scope(self):
        # outside plasmashell's cgroup: a plasmashell restart must not close the new session (see bin/clawd-launch)
        self.profile("Claude · Home")
        r = self.run_helper("open", "Claude · Home")
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        self.assertEqual(len(self.calls(wait=5, cmd="konsole")), 1)
        self.assertEqual([c["args"] for c in self.calls(cmd="systemd-run")],
                         [SCOPE + ["konsole", "--new-tab", "--profile", "Claude · Home"]])

    def test_without_systemd_run_konsole_is_started_directly(self):
        self.profile("Claude · Home")
        nosd = self.tmp / "nosystemd"
        nosd.mkdir()
        for entry in self.bare.iterdir():
            (nosd / entry.name).symlink_to(entry.resolve())
        (nosd / "konsole").symlink_to(FAKEBIN / "konsole")
        r = self.run_helper("open", "Claude · Home", path=str(nosd))
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        self.assertEqual([c["args"] for c in self.calls(wait=5, cmd="konsole")], [["--new-tab", "--profile", "Claude · Home"]])
        self.assertEqual(self.calls(cmd="systemd-run"), [])

    def test_clawd_launch_is_found_beside_the_script_even_through_a_link(self):
        self.profile("Claude · Home")
        link = self.tmp / "elsewhere" / "clawd-new-session"
        link.parent.mkdir()
        link.symlink_to(HELPER)
        env = {"HOME": str(self.home), "PATH": self.path, "CLAWD_KONSOLE_DIR": str(self.konsole_dir),
               "FAKE_ACTIONS_LOG": str(self.log), "LC_ALL": "C.UTF-8"}
        r = subprocess.run([str(link), "open", "Claude · Home"], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertEqual(len(self.calls(wait=5, cmd="konsole")), 1)

    def test_a_missing_clawd_launch_is_a_cannot_and_nothing_starts(self):
        self.profile("Claude · Home")
        lone = self.tmp / "lone"
        lone.mkdir()
        shutil.copy(HELPER, lone / "clawd-new-session")
        env = {"HOME": str(self.home), "PATH": self.path, "CLAWD_KONSOLE_DIR": str(self.konsole_dir),
               "FAKE_ACTIONS_LOG": str(self.log), "LC_ALL": "C.UTF-8"}
        r = subprocess.run([str(lone / "clawd-new-session"), "open", "Claude · Home"], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (3, "", "clawd-launch not found\n"))
        self.assertEqual(self.calls(wait=0.3), [])

    def test_no_konsole_on_the_path_is_a_cannot(self):
        self.profile("Claude · Home")
        r = self.run_helper("open", "Claude · Home", path=str(self.bare))
        self.assertEqual(r.returncode, 3)
        self.assertIn("konsole not found", r.stderr)


class UsageTests(NewSessionCase):
    def test_usage_errors_exit_2_with_one_usage_line(self):
        for args in [(), ("list", "extra"), ("open",), ("open", "a", "b"), ("frobnicate",), ("--list",), ("open", "--force", "x")]:
            r = self.run_helper(*args)
            self.assertEqual(r.returncode, 2, args)
            self.assertEqual(r.stdout, "")
            self.assertEqual(len(r.stderr.strip().splitlines()), 1, args)
            self.assertTrue(r.stderr.startswith("usage:"), args)
        self.assertEqual(self.calls(wait=0.2), [])


if __name__ == "__main__":
    unittest.main()
