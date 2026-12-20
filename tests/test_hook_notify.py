"""Tests for the desktop notifications bin/clawd-hook sends.

PATH starts with tests/fakebin, so `notify-send` is a stand-in that logs its argv and shows nothing; the real
one is never called. The send is detached, so a test waits for the log instead of the hook.
"""
import json
import os
import shutil
import subprocess
import time
import unittest
import xml.etree.ElementTree as ET

from tests.test_hook import HOOK, KEYS, ROOT, SID, T0, HookCase, fixture

FAKEBIN = ROOT / "tests" / "fakebin"
ICON = ROOT / "package" / "contents" / "images" / "clawd.svg"
KONSOLE = {"KONSOLE_DBUS_SERVICE": ":1.67", "KONSOLE_DBUS_WINDOW": "/Windows/1", "KONSOLE_DBUS_SESSION": "/Sessions/3"}
PERMISSION_BODY = "Wants to run Bash: touch /tmp/claude_denied_probe_file"
GO_ACTION = "go=Go to session"


class NotifyCase(HookCase):
    def setUp(self):
        super().setUp()
        self.notify_log = self.tmp / "notify.log"
        self.go_log = self.tmp / "go.log"
        # a tests/fakebin that lost its execute bit would let the real notify-send through
        self.assertEqual(shutil.which("notify-send", path=self.env()["PATH"]), str(FAKEBIN / "notify-send"))

    def env(self, now=T0, **extra):
        env = {
            "PATH": f"{FAKEBIN}:{os.environ['PATH']}",
            "FAKE_NOTIFY_LOG": str(self.notify_log),
            "FAKE_GO_LOG": str(self.go_log),
            **KONSOLE,
        }
        env.update(extra)
        return super().env(now, **env)

    def run_copy(self, hook, payload, now=T0, **extra):
        done = subprocess.run([str(hook)], input=json.dumps(payload).encode(), capture_output=True, env=self.env(now, **extra))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""))

    @staticmethod
    def logged(log):
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def calls(self, expect, log=None):
        """What the detached children logged: waits for `expect` calls, then a moment longer to catch extra ones."""
        log = log or self.notify_log
        deadline = time.monotonic() + 5
        while len(self.logged(log)) < expect and time.monotonic() < deadline:
            time.sleep(0.01)
        time.sleep(0.3 if expect == 0 else 0.15)
        return self.logged(log)

    def rate_files(self):
        folder = self.state / "notified"
        return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []

    def assertSilent(self):
        self.assertEqual(self.rate_files(), [])  # the hook never decided to send
        self.assertEqual(self.calls(0), [])

    def fresh(self):
        self.notify_log.unlink(missing_ok=True)
        self.go_log.unlink(missing_ok=True)


class Notifications(NotifyCase):
    def test_waiting_notifies(self):
        self.run_hook(fixture("PermissionRequest"), T0)
        self.assertEqual(
            self.calls(1),
            [["--app-name", "Claude Code", "--icon", str(ICON), "--action", GO_ACTION, "--", "work needs you", PERMISSION_BODY]],
        )
        self.assertTrue(ICON.is_file())
        self.assertEqual(self.rate_files(), [SID])
        self.assertEqual((self.state / "notified" / SID).read_text().strip(), str(T0))
        self.assertEqual(set(self.read()), KEYS)  # the notice never leaks into the session file

    def test_every_event_that_makes_a_session_wait_notifies(self):
        rows = [
            ("PermissionRequest", PERMISSION_BODY),
            ("Notification_permission_prompt", "Claude needs your permission to use Bash"),
            ("Notification_elicitation_dialog", "Has a question for you"),
        ]
        for name, body in rows:
            with self.subTest(event=name):
                self.fresh()
                self.run_hook(fixture(name, session_id=f"s-{name}"), T0)
                self.assertEqual([c[-2:] for c in self.calls(1)], [["work needs you", body]])

    def test_error_notifies(self):
        self.run_hook(fixture("StopFailure"), T0)
        title, body = self.calls(1)[0][-2:]
        self.assertEqual(title, "work hit an error")
        self.assertEqual(body, self.read()["detail"])
        self.assertTrue(body.startswith("API Error: Connection refused"))

    def test_long_turn_notifies(self):
        for seconds, text in ((61, "1 m 01 s"), (60, "1 m 00 s"), (252, "4 m 12 s")):
            with self.subTest(seconds=seconds):
                self.fresh()
                sid = f"turn-{seconds}"
                self.run_hook(fixture("UserPromptSubmit", session_id=sid), T0)
                self.run_hook(fixture("Stop", session_id=sid), T0 + seconds)
                self.assertEqual([c[-2:] for c in self.calls(1)], [["work finished", f"The turn took {text}."]])

    def test_short_turn_is_silent(self):
        for seconds in (59, 0):
            self.run_hook(fixture("UserPromptSubmit"), T0)
            self.run_hook(fixture("Stop"), T0 + seconds)
        self.assertSilent()

    def test_stop_without_a_turn_start_is_silent(self):
        self.run_hook(fixture("Stop"), T0 + 500)
        self.assertEqual(self.read()["detail"], "Finished")
        self.assertSilent()

    def test_other_events_are_silent(self):
        names = [
            "SessionStart", "UserPromptSubmit", "PreToolUse_Edit", "PreToolUse_Bash", "PostToolUse", "PostToolUseFailure",
            "PermissionDenied", "Notification_idle_prompt", "SubagentStart", "SubagentStop", "SessionEnd",
        ]
        for i, name in enumerate(names):
            self.run_hook(fixture(name), T0 + 100 * i)
        self.assertSilent()

    def test_other_hosts_silent(self):
        hosts = {
            "code": {"TERM_PROGRAM": "vscode"},
            "desktop": {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"},
            "other": {"KONSOLE_DBUS_SESSION": ""},
        }
        for host, extra in hosts.items():
            with self.subTest(host=host):
                self.run_hook(fixture("UserPromptSubmit"), T0, **extra)
                for name, now in (("PermissionRequest", T0 + 100), ("StopFailure", T0 + 200), ("Stop", T0 + 300)):
                    self.run_hook(fixture(name), now, **extra)
                self.assertEqual(self.read()["host"], host)
        self.assertSilent()

    def test_quiet_mode_still_notifies(self):
        # quiet mode is about animation and polling only
        (self.state / "quiet").touch()
        self.run_hook(fixture("PermissionRequest"), T0)
        self.assertEqual([c[-2:] for c in self.calls(1)], [["work needs you", PERMISSION_BODY]])

    def test_the_title_names_the_project(self):
        self.run_hook(fixture("PermissionRequest", cwd="/tmp/some/deep/my-project/"), T0)
        self.assertEqual(self.calls(1)[0][-2], "my-project needs you")
        self.fresh()
        self.run_hook(fixture("PermissionRequest", cwd=str(self.home), session_id="home"), T0)
        self.assertEqual(self.calls(1)[0][-2], "Home needs you")

    def test_text_is_one_clean_line_and_not_markup(self):
        # tool commands and folder names are untrusted, and notification servers render a body as markup
        command = 'echo "<b>x</b>" & ls\n-rf'
        self.run_hook({**fixture("PermissionRequest"), "cwd": "/tmp/x/a<i>&\nb", "tool_input": {"command": command}}, T0)
        title, body = self.calls(1)[0][-2:]
        self.assertEqual(title, "a&lt;i&gt;&amp; b needs you")
        self.assertEqual(body, 'Wants to run Bash: echo "&lt;b&gt;x&lt;/b&gt;" &amp; ls -rf')

    def test_a_text_that_looks_like_an_option_stays_text(self):
        # the last_assistant_message of an error is free text; `--` keeps notify-send from reading it as a flag
        self.run_hook({**fixture("StopFailure"), "last_assistant_message": "--help is not allowed"}, T0)
        argv = self.calls(1)[0]
        self.assertEqual(argv[-3:], ["--", "work hit an error", "--help is not allowed"])


class StopWithLiveSubagents(NotifyCase):
    """A Stop that fires while subagents run is not the end of the turn: the notice comes with the last SubagentStop."""

    def test_the_notice_comes_once_at_the_real_end(self):
        self.run_hook(fixture("UserPromptSubmit"), T0)
        self.run_hook(fixture("SubagentStart", agent_id="a"), T0 + 1)
        self.run_hook(fixture("SubagentStart", agent_id="b"), T0 + 2)
        self.run_hook(fixture("Stop"), T0 + 100)  # the lead stops first: a long turn, but not over
        self.assertEqual(self.read()["state"], "working")
        self.assertSilent()
        self.run_hook(fixture("SubagentStop", agent_id="a"), T0 + 110)
        self.assertSilent()
        self.run_hook(fixture("SubagentStop", agent_id="b"), T0 + 120)
        self.assertEqual([c[-2:] for c in self.calls(1)], [["work finished", "The turn took 2 m 00 s."]])
        self.assertEqual(self.read()["state"], "done")
        # the second stop of agent a, much later: nothing changes, nothing is sent
        self.run_hook(fixture("SubagentStop", agent_id="a", stop_hook_active=True), T0 + 400)
        self.assertEqual(len(self.calls(0)), 1)
        self.assertEqual((self.state / "notified" / SID).read_text().strip(), str(T0 + 120))

    def test_the_leads_own_stop_after_the_last_subagent_stop_sends_no_second_notice(self):
        self.run_hook(fixture("UserPromptSubmit"), T0)
        self.run_hook(fixture("SubagentStart", agent_id="a"), T0 + 1)
        self.run_hook(fixture("Stop"), T0 + 100)
        self.run_hook(fixture("SubagentStop", agent_id="a"), T0 + 120)
        self.assertEqual(len(self.calls(1)), 1)
        for now in (T0 + 121, T0 + 150, T0 + 400):  # the first is inside the rate window, the others are not
            self.run_hook(fixture("Stop"), now)
        self.assertEqual(len(self.calls(0)), 1)
        self.assertEqual((self.state / "notified" / SID).read_text().strip(), str(T0 + 120))
        self.assertEqual(self.read()["detail"], "Finished · 2 m 00 s")

    def test_an_idle_prompt_during_the_wait_still_ends_in_one_notice(self):
        # Stop (pending), then Claude Code's idle_prompt 60 s later, then the last subagent ends
        self.run_hook(fixture("UserPromptSubmit"), T0)
        self.run_hook(fixture("SubagentStart", agent_id="a"), T0 + 1)
        self.run_hook(fixture("Stop"), T0 + 100)
        self.run_hook(fixture("Notification_idle_prompt"), T0 + 170)
        self.assertEqual(self.read()["state"], "working")
        self.assertSilent()
        self.run_hook(fixture("SubagentStop", agent_id="a"), T0 + 200)
        self.assertEqual(self.read()["state"], "done")
        self.assertEqual([c[-2:] for c in self.calls(1)], [["work finished", "The turn took 3 m 20 s."]])
        self.run_hook(fixture("Stop"), T0 + 300)
        self.assertEqual(len(self.calls(0)), 1)

    def test_a_leaked_subagent_id_ends_in_one_notice(self):
        self.run_hook(fixture("UserPromptSubmit"), T0)
        self.run_hook(fixture("SubagentStart", agent_id="leaked"), T0 + 1)
        self.run_hook(fixture("Stop"), T0 + 100)
        self.assertSilent()
        self.run_hook(fixture("SubagentStop", agent_id="other"), T0 + 7500)  # two hours on, the leaked id has expired
        self.assertEqual([c[-2:] for c in self.calls(1)], [["work finished", "The turn took 125 m 00 s."]])
        self.run_hook(fixture("Stop"), T0 + 7600)
        self.assertEqual(len(self.calls(0)), 1)

    def test_a_tool_event_after_the_expiry_is_silent_and_the_real_stop_notifies(self):
        self.run_hook(fixture("UserPromptSubmit"), T0)
        self.run_hook(fixture("SubagentStart", agent_id="leaked"), T0 + 1)
        self.run_hook(fixture("Stop"), T0 + 100)
        self.run_hook(fixture("PostToolUse"), T0 + 7500)
        self.assertSilent()
        self.run_hook(fixture("Stop"), T0 + 7530)
        self.assertEqual([c[-2:] for c in self.calls(1)], [["work finished", "The turn took 125 m 30 s."]])

    def test_every_turn_notifies_once(self):
        # the ordinary flow: prompt, work, stop, and again; a repeated Stop inside a turn adds nothing
        for turn in range(3):
            base = T0 + 1000 * turn
            self.run_hook(fixture("UserPromptSubmit"), base)
            self.run_hook(fixture("Stop"), base + 90)
            self.run_hook(fixture("Stop"), base + 95)
        titles = [c[-2:] for c in self.calls(3)]
        self.assertEqual(titles, [["work finished", "The turn took 1 m 30 s."]] * 3)

    def test_a_short_turn_stays_silent_to_the_end(self):
        self.run_hook(fixture("UserPromptSubmit"), T0)
        self.run_hook(fixture("SubagentStart", agent_id="a"), T0 + 1)
        self.run_hook(fixture("Stop"), T0 + 20)
        self.run_hook(fixture("SubagentStop", agent_id="a"), T0 + 30)
        self.assertEqual(self.read()["state"], "done")
        self.assertSilent()

    def test_the_end_notifies_only_for_a_konsole_session(self):
        self.run_hook(fixture("UserPromptSubmit"), T0, TERM_PROGRAM="vscode")
        self.run_hook(fixture("SubagentStart", agent_id="a"), T0 + 1, TERM_PROGRAM="vscode")
        self.run_hook(fixture("Stop"), T0 + 100, TERM_PROGRAM="vscode")
        self.run_hook(fixture("SubagentStop", agent_id="a"), T0 + 200, TERM_PROGRAM="vscode")
        self.assertEqual(self.read()["state"], "done")
        self.assertSilent()

    def test_a_question_while_waiting_for_subagents_still_notifies(self):
        self.run_hook(fixture("UserPromptSubmit"), T0)
        self.run_hook(fixture("SubagentStart", agent_id="a"), T0 + 1)
        self.run_hook(fixture("Stop"), T0 + 100)
        self.run_hook(fixture("PermissionRequest"), T0 + 101)
        self.assertEqual([c[-2:] for c in self.calls(1)], [["work needs you", PERMISSION_BODY]])
        self.run_hook(fixture("SubagentStop", agent_id="a"), T0 + 200)  # the prompt is still open: no "finished" over it
        self.assertEqual(self.read()["state"], "waiting")
        self.assertEqual(len(self.calls(0)), 1)


class RateLimit(NotifyCase):
    def test_rate_limit(self):
        # never more than one per session per 10 s
        for gap, sent in ((3, 1), (9, 1), (10, 2), (11, 2)):
            with self.subTest(gap=gap):
                self.fresh()
                sid = f"gap-{gap}"
                self.run_hook(fixture("PermissionRequest", session_id=sid), T0)
                self.run_hook(fixture("PermissionRequest", session_id=sid), T0 + gap)
                self.assertEqual(len(self.calls(sent)), sent)

    def test_the_window_runs_from_the_last_send(self):
        for gap in (0, 6, 10):
            self.run_hook(fixture("PermissionRequest"), T0 + gap)
        self.assertEqual(len(self.calls(2)), 2)  # T0 and T0 + 10; the one at T0 + 6 did not move the window
        self.assertEqual((self.state / "notified" / SID).read_text().strip(), str(T0 + 10))

    def test_the_limit_is_per_session_and_covers_every_kind(self):
        self.run_hook(fixture("PermissionRequest", session_id="aaa"), T0)
        self.run_hook(fixture("PermissionRequest", session_id="bbb"), T0 + 1)
        self.run_hook(fixture("StopFailure", session_id="aaa"), T0 + 2)  # same session as the first: held back
        titles = [c[-2] for c in self.calls(2)]
        self.assertEqual(titles, ["work needs you", "work needs you"])

    def test_one_permission_dialog_sends_one_notice(self):
        # Claude Code sends PermissionRequest and Notification for the same dialog, a moment apart
        self.run_hook(fixture("PermissionRequest"), T0)
        self.run_hook(fixture("Notification_permission_prompt"), T0 + 1)
        self.assertEqual([c[-1] for c in self.calls(1)], [PERMISSION_BODY])

    def test_a_damaged_or_future_rate_file_does_not_silence_a_session(self):
        folder = self.state / "notified"
        folder.mkdir()
        for content in ("abc", "", str(T0 + 1000)):
            with self.subTest(content=content):
                self.fresh()
                (folder / SID).write_text(content)
                self.run_hook(fixture("PermissionRequest"), T0)
                self.assertEqual(len(self.calls(1)), 1)

    def test_session_end_removes_the_rate_file(self):
        self.run_hook(fixture("PermissionRequest"), T0)
        self.assertEqual(self.rate_files(), [SID])
        self.run_hook(fixture("SessionEnd"), T0 + 5)
        self.assertEqual(self.rate_files(), [])

    def test_no_place_for_the_rate_file_means_no_notice(self):
        # without a record of the last send the limit could not hold: stay silent, but keep the state file
        (self.state / "notified").write_text("not a folder")
        self.run_hook(fixture("PermissionRequest"), T0)
        self.assertEqual(self.read()["state"], "waiting")
        self.assertEqual(self.calls(0), [])


class Detached(NotifyCase):
    def test_a_slow_notify_send_blocks_neither_the_hook_nor_the_next_one(self):
        # A real notify-send waits for the user's answer, minutes at worst. run() reads the hook's stdout and stderr
        # to the end, so the first timing also proves the child let go of them; the second proves it let go of the
        # session's lock (flock waits 2 s for a holder before carrying on unlocked).
        slow = {"FAKE_NOTIFY_SLEEP": "3"}
        start = time.monotonic()
        self.run_hook(fixture("PermissionRequest"), T0, **slow)
        first = time.monotonic() - start
        self.assertEqual(len(self.calls(1)), 1)  # it is up, and asleep
        start = time.monotonic()
        self.run_hook(fixture("PostToolUse"), T0 + 1, **slow)
        second = time.monotonic() - start
        self.assertLess(first, 1)
        self.assertLess(second, 1)
        self.assertEqual(self.read()["state"], "working")


class WaitingAgentNotices(NotifyCase):
    """A prompt of a subagent: one "needs you", nothing from the siblings' events, and the turn still ends in one notice."""

    def test_a_siblings_events_neither_clear_the_prompt_nor_send_anything(self):
        self.run_hook(fixture("UserPromptSubmit"), T0)
        self.run_hook(fixture("SubagentStart", agent_id="a"), T0 + 1)
        self.run_hook(fixture("SubagentStart", agent_id="b"), T0 + 2)
        self.run_hook(fixture("PermissionRequest_Write_subagent", agent_id="a"), T0 + 10)
        self.assertEqual([c[-2:] for c in self.calls(1)], [["work needs you", "Wants to use Write: out.txt"]])
        for i in range(6):
            self.run_hook(fixture("PreToolUse_Read_subagent", agent_id="b"), T0 + 11 + 3 * i)
            self.run_hook(fixture("PostToolUse_Read_subagent", agent_id="b"), T0 + 12 + 3 * i)
        s = self.read()
        self.assertEqual((s["state"], s["waiting_agent"]), ("waiting", "a"))
        self.assertEqual(len(self.calls(1)), 1)

    def test_a_pending_stop_a_subagents_prompt_and_an_idle_prompt_still_end_in_one_finished_notice(self):
        # the same sequence: the idle_prompt must not make the session `done` early (the last stop would then send nothing)
        self.run_hook(fixture("UserPromptSubmit"), T0)
        self.run_hook(fixture("SubagentStart", agent_id="a"), T0 + 1)
        self.run_hook(fixture("Stop"), T0 + 100)
        self.assertSilent()
        self.run_hook(fixture("PermissionRequest_Write_subagent", agent_id="a"), T0 + 110)
        self.assertEqual([c[-2:] for c in self.calls(1)], [["work needs you", "Wants to use Write: out.txt"]])
        self.run_hook(fixture("Notification_idle_prompt"), T0 + 170)
        self.assertEqual(self.read()["state"], "waiting")
        self.assertEqual(len(self.calls(1)), 1)
        self.run_hook(fixture("SubagentStop", agent_id="a"), T0 + 200)
        self.assertEqual(self.read()["state"], "done")
        self.assertEqual([c[-2:] for c in self.calls(2)][1:], [["work finished", "The turn took 3 m 20 s."]])
        self.assertEqual(len(self.calls(2)), 2)

    def test_an_idle_prompt_over_a_plain_prompt_sends_nothing(self):
        self.run_hook(fixture("PermissionRequest"), T0)
        self.assertEqual(len(self.calls(1)), 1)
        self.run_hook(fixture("Notification_idle_prompt"), T0 + 60)
        self.assertEqual(self.read()["state"], "waiting")
        self.assertEqual(len(self.calls(1)), 1)


class NotifyTimeout(NotifyCase):
    """notify-send --action waits for the user's answer; the detached child is bounded by `timeout 600`."""

    def wrapper(self, factor="1"):
        """A `timeout` first on PATH that logs what it was asked and then enforces `factor` seconds in place of 600."""
        bin_dir = self.tmp / "tbin"
        bin_dir.mkdir()
        self.timeout_log = self.tmp / "timeout.log"
        self.timeout_rc = self.tmp / "timeout.rc"
        wrapper = bin_dir / "timeout"
        wrapper.write_text(
            f'#!/bin/bash\nprintf \'%s\\n\' "$1 $2" >> "{self.timeout_log}"\n'
            f'{shutil.which("timeout")} {factor} "${{@:2}}"\necho $? > "{self.timeout_rc}"\n')
        wrapper.chmod(0o755)
        return f"{bin_dir}:{FAKEBIN}:{os.environ['PATH']}"

    def test_notify_send_runs_under_a_ten_minute_timeout(self):
        path = self.wrapper()
        self.run_hook(fixture("PermissionRequest"), T0, PATH=path)
        self.assertEqual(len(self.calls(1)), 1)
        deadline = time.monotonic() + 5
        while not self.timeout_log.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertEqual(self.timeout_log.read_text().splitlines(), ["600 notify-send"])

    def test_a_notify_send_nobody_answers_is_stopped_by_it(self):
        path = self.wrapper(factor="1")      # the wrapper stands in for the 600 s with 1 s
        started = time.monotonic()
        self.run_hook(fixture("PermissionRequest"), T0, PATH=path, FAKE_NOTIFY_SLEEP="30")
        self.assertLess(time.monotonic() - started, 5)                     # the hook never waits for it
        deadline = time.monotonic() + 10
        while not self.timeout_rc.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual(self.timeout_rc.read_text().strip(), "124")      # timeout's own "timed out" status


class Action(NotifyCase):
    """Choosing "Go to session" makes notify-send print `go`; the detached child then runs clawd-go <session_id>."""

    def install(self, name, with_go):
        bin_dir = self.tmp / name / "bin"
        bin_dir.mkdir(parents=True)
        shutil.copy2(HOOK, bin_dir / "clawd-hook")
        if with_go:
            shutil.copy2(FAKEBIN / "clawd-go", bin_dir / "clawd-go")
        return bin_dir

    def test_the_action_runs_clawd_go_next_to_the_hook(self):
        bin_dir = self.install("pkg", with_go=True)  # fakebin's clawd-go is on PATH too, and must lose
        self.run_copy(bin_dir / "clawd-hook", fixture("PermissionRequest"), T0, FAKE_NOTIFY_ACTION="go")
        self.assertEqual(self.calls(1, self.go_log), [[str(bin_dir / "clawd-go"), SID]])
        # the icon is found from the hook's own location, too
        self.assertEqual(self.calls(1)[0][2:4], ["--icon", str(bin_dir.parent / "package/contents/images/clawd.svg")])

    def test_the_action_falls_back_to_clawd_go_on_the_path(self):
        bin_dir = self.install("pkg", with_go=False)
        self.run_copy(bin_dir / "clawd-hook", fixture("PermissionRequest"), T0, FAKE_NOTIFY_ACTION="go")
        self.assertEqual(self.calls(1, self.go_log), [[str(FAKEBIN / "clawd-go"), SID]])

    def test_no_action_no_clawd_go(self):
        for action in ("", "other"):
            with self.subTest(action=action):
                self.fresh()
                self.run_hook(fixture("PermissionRequest", session_id=f"x-{action}"), T0, FAKE_NOTIFY_ACTION=action)
                self.assertEqual(len(self.calls(1)), 1)
                self.assertEqual(self.calls(0, self.go_log), [])

    def test_the_icon_is_found_through_a_symlink_to_the_hook(self):
        link = self.tmp / "elsewhere" / "clawd-hook"
        link.parent.mkdir()
        link.symlink_to(HOOK)
        self.run_copy(link, fixture("PermissionRequest"), T0)
        self.assertEqual(self.calls(1)[0][2:4], ["--icon", str(ICON)])


class Icon(unittest.TestCase):
    def test_the_icon_is_a_static_clawd(self):
        svg = ET.parse(ICON).getroot()
        self.assertEqual(svg.tag, "{http://www.w3.org/2000/svg}svg")
        self.assertEqual(svg.get("viewBox"), "0 0 24 16")
        self.assertEqual({p.get("fill") for p in svg.iter("{http://www.w3.org/2000/svg}path")}, {"#D97757", "#141413"})
        self.assertEqual({el.tag.rpartition("}")[2] for el in svg.iter()}, {"svg", "title", "path"})  # nothing that moves or runs


if __name__ == "__main__":
    unittest.main()
