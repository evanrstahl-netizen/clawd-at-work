"""Tests for the history bin/clawd-hook appends: one JSON line per change of state, in
$CLAWD_STATE_DIR/history/<session_id>.jsonl, next to the session file.

Like the other hook tests, every run uses temp folders and a clean environment.
"""
import json
import os
import shutil
import stat
import unittest

from tests.test_hook import FIXTURES, SID, T0, HookCase, fixture

LINE_KEYS = {"t", "state", "activity", "detail", "project", "account"}
OTHER = {"label": "Other", "color": "#c8ced4"}


class HistoryCase(HookCase):
    @property
    def history_dir(self):
        return self.state / "history"

    def history_path(self, sid=SID):
        return self.history_dir / f"{sid}.jsonl"

    def lines(self, sid=SID):
        path = self.history_path(sid)
        if not path.exists():
            return []
        text = path.read_text(encoding="utf-8")
        self.assertTrue(text == "" or text.endswith("\n"), "every line ends with a newline")
        return [json.loads(line) for line in text.splitlines()]

    def states(self, sid=SID):
        return [line["state"] for line in self.lines(sid)]


class WhatIsAppended(HistoryCase):
    def test_a_line_only_on_a_change_of_state(self):
        steps = [
            ("SessionStart", ["ready"]),
            ("UserPromptSubmit", ["ready", "working"]),
            ("PreToolUse_Edit", ["ready", "working"]),  # still working: the activity changed, the state did not
            ("PostToolUse", ["ready", "working"]),
            ("PreToolUse_Bash", ["ready", "working"]),
            ("PermissionRequest", ["ready", "working", "waiting"]),
            ("Notification_permission_prompt", ["ready", "working", "waiting"]),  # still waiting
            ("PostToolUse", ["ready", "working", "waiting", "working"]),
            ("Stop", ["ready", "working", "waiting", "working", "done"]),
            ("Stop", ["ready", "working", "waiting", "working", "done"]),  # a Stop on a done session changes nothing
            ("Notification_idle_prompt", ["ready", "working", "waiting", "working", "done"]),  # done stays done
            ("UserPromptSubmit", ["ready", "working", "waiting", "working", "done", "working"]),
            ("StopFailure", ["ready", "working", "waiting", "working", "done", "working", "error"]),
        ]
        for i, (name, expect) in enumerate(steps):
            with self.subTest(step=i, event=name):
                self.run_hook(fixture(name), now=T0 + i)
                self.assertEqual(self.states(), expect)

    def test_the_line_holds_what_the_session_file_holds_and_no_more(self):
        self.write_accounts({"~/.claude": {"label": "Personal", "color": "#ffe08a"}})
        self.run_hook(fixture("SessionStart"), now=T0)
        s = self.event("PermissionRequest", now=T0 + 5)
        self.assertEqual(self.lines()[-1], {
            "t": T0 + 5, "state": "waiting", "activity": "none", "detail": s["detail"], "project": "work",
            "account": {"label": "Personal", "color": "#ffe08a"}, "prev_detail": "New session",
        })
        # no full path, no session id, no prompt text: only the project (the last part of the folder)
        for line in self.lines():
            self.assertNotIn("/tmp/clawd-fixture", json.dumps(line))
            self.assertNotIn(SID, json.dumps(line))
            self.assertLessEqual(set(line), LINE_KEYS | {"prev_detail"})

    def write_accounts(self, data):
        (self.config / "accounts.json").write_text(json.dumps(data))

    def test_the_first_line_has_no_prev_detail_and_later_ones_say_how_the_last_state_ended(self):
        self.run_hook(fixture("UserPromptSubmit"), now=T0)
        self.run_hook(fixture("PreToolUse_Edit"), now=T0 + 3)
        self.run_hook(fixture("Stop"), now=T0 + 9)
        first, second = self.lines()
        self.assertEqual(set(first), LINE_KEYS)
        self.assertEqual(first["detail"], "Thinking")
        self.assertEqual((second["state"], second["detail"], second["prev_detail"]), ("done", "Finished · 0 m 09 s", "Edit · sampler.py"))
        self.assertEqual(first["account"], OTHER)

    def test_details_stay_short_and_on_one_line(self):
        command = "echo \"quoted\" 'single'\n\t" + "x" * 500
        self.run_hook({**fixture("PreToolUse_Bash"), "tool_input": {"command": command}, "cwd": '/tmp/a "b"\n c/é'}, now=T0)
        self.run_hook(fixture("Stop"), now=T0 + 1)
        raw = self.history_path().read_text(encoding="utf-8")
        self.assertEqual(raw.count("\n"), 2)  # a line break in a command or a folder name must not split a line
        first, second = self.lines()
        for line in (first, second):
            for key in ("detail", "prev_detail", "project"):
                self.assertNotRegex(line.get(key, ""), r"[\x00-\x1f\x7f\u2028\u2029]")
            self.assertLessEqual(len(line["detail"]), 80)
        self.assertEqual(len(second["prev_detail"]), 80)
        self.assertEqual(first["project"], "é")

    def test_a_long_folder_name_is_cut_in_the_history_and_not_in_the_session_file(self):
        # the project is cut like the detail (80 characters, one line); the session file keeps what it always kept
        name = "very-long-project-name-" + "x" * 300
        cwd = f"/tmp/clawd-fixture/{name}"
        self.run_hook(fixture("UserPromptSubmit", cwd=cwd), now=T0)
        self.run_hook(fixture("SessionEnd", cwd=cwd), now=T0 + 5)
        first, end = self.lines()
        for entry in (first, end):
            self.assertEqual(len(entry["project"]), 80)
            self.assertTrue(entry["project"].startswith("very-long-project-name-xxx"))
            self.assertTrue(entry["project"].endswith("…"))
        self.assertEqual(len(self.history_path().read_text().splitlines()), 2)
        self.run_hook(fixture("UserPromptSubmit", cwd=cwd), now=T0 + 10)
        self.assertEqual(self.read()["project"], name)

    def test_a_folder_name_with_a_line_break_in_it_stays_on_one_line_in_the_history(self):
        self.run_hook(fixture("UserPromptSubmit", cwd="/tmp/a\nb\tc \u2028d"), now=T0)
        (entry,) = self.lines()
        self.assertEqual(entry["project"], "a b c d")
        self.assertNotRegex(entry["project"], r"[\x00-\x1f\x7f\u2028\u2029]")
        self.assertEqual(len(self.history_path().read_text().splitlines()), 1)

    def test_subagent_events_that_change_no_state_add_no_line(self):
        self.run_hook(fixture("UserPromptSubmit"), now=T0)
        for i, name in enumerate(("SubagentStart", "PreToolUse_Read_subagent", "PostToolUse_Read_subagent")):
            self.run_hook(fixture(name), now=T0 + 1 + i)
        self.run_hook(fixture("Stop"), now=T0 + 5)  # a subagent still runs: the turn is not over
        self.assertEqual(self.states(), ["working"])
        self.run_hook(fixture("SubagentStop"), now=T0 + 8)  # the last one ends the turn
        self.assertEqual(self.states(), ["working", "done"])
        self.assertEqual(self.lines()[-1]["detail"], "Finished · 0 m 08 s")

    def test_a_compaction_in_the_middle_of_a_turn_adds_no_line(self):
        self.run_hook(fixture("UserPromptSubmit"), now=T0)
        self.run_hook(fixture("SessionStart_compact"), now=T0 + 4)
        self.assertEqual(self.states(), ["working"])

    def test_a_new_session_after_a_clear_is_a_new_line(self):
        self.run_hook(fixture("UserPromptSubmit"), now=T0)
        self.run_hook(fixture("SessionStart", source="clear"), now=T0 + 4)
        self.assertEqual(self.states(), ["working", "ready"])

    def test_the_end_of_a_session_is_recorded_and_the_session_file_is_deleted(self):
        self.run_hook(fixture("SessionStart"), now=T0)
        self.run_hook(fixture("UserPromptSubmit"), now=T0 + 1)
        self.run_hook(fixture("PreToolUse_Edit"), now=T0 + 2)
        self.run_hook(fixture("SessionEnd"), now=T0 + 50)
        self.assertFalse(self.session_path().exists())
        end = self.lines()[-1]
        self.assertEqual(self.states(), ["ready", "working", "ended"])
        self.assertEqual(end, {
            "t": T0 + 50, "state": "ended", "activity": "none", "detail": "Session ended", "project": "work", "account": OTHER,
            "prev_detail": "Edit · sampler.py",
        })

    def test_a_second_session_end_and_one_for_a_session_never_seen_add_nothing(self):
        self.run_hook(fixture("SessionEnd"), now=T0)
        self.assertFalse(self.history_dir.exists())
        self.run_hook(fixture("SessionStart"), now=T0 + 1)
        self.run_hook(fixture("SessionEnd"), now=T0 + 2)
        self.run_hook(fixture("SessionEnd"), now=T0 + 3)
        self.assertEqual(self.states(), ["ready", "ended"])

    def test_a_resumed_session_continues_the_same_file_after_its_end(self):
        self.run_hook(fixture("SessionStart"), now=T0)
        self.run_hook(fixture("SessionEnd"), now=T0 + 10)
        self.run_hook(fixture("SessionStart", source="resume"), now=T0 + 5000)
        self.run_hook(fixture("UserPromptSubmit"), now=T0 + 5001)
        self.assertEqual(self.states(), ["ready", "ended", "ready", "working"])

    def test_sessions_have_files_of_their_own(self):
        other = "99999999-8888-4777-8666-555555555555"
        self.run_hook(fixture("UserPromptSubmit"), now=T0)
        self.run_hook({**fixture("Stop"), "session_id": other}, now=T0 + 1)
        self.assertEqual(sorted(p.name for p in self.history_dir.iterdir()), sorted([f"{SID}.jsonl", f"{other}.jsonl"]))
        self.assertEqual((self.states(), self.states(other)), (["working"], ["done"]))

    def test_the_history_does_not_touch_the_session_folder(self):
        self.run_hook(fixture("SessionStart"), now=T0)
        self.run_hook(fixture("UserPromptSubmit"), now=T0 + 1)
        self.assertEqual(sorted(p.name for p in self.sessions.iterdir()), [f".{SID}.lock", f"{SID}.json"])


class WhatIsLeftAlone(HistoryCase):
    def test_garbage_appends_nothing_and_creates_nothing(self):
        self.run_hook(fixture("UserPromptSubmit"), now=T0)
        before = self.history_path().read_bytes()
        cut_off = json.dumps(fixture("Stop"))[:-25]  # killed mid-write: this session's id, no closing brace
        for bad in ("", "{", "[]", "null", '"text"', "{}", '{"session_id": "x"', cut_off, b"\xff\xfe\x00"):
            with self.subTest(stdin=bad[:30]):
                done = self.run_raw(bad, now=T0 + 1)
                self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""))
                self.assertEqual(self.history_path().read_bytes(), before)
        self.assertEqual([p.name for p in self.history_dir.iterdir()], [f"{SID}.jsonl"])

    def test_garbage_alone_creates_no_history_folder(self):
        for bad in ("", "{", "[]", "null", "{}", b"\xff\xfe\x00"):
            self.run_raw(bad)
        self.assertFalse(self.history_dir.exists())

    def test_hostile_session_ids_write_no_history(self):
        for sid in ("../../evil", "a/b", "", ".hidden name", "x" * 300):
            with self.subTest(sid=sid[:20]):
                self.run_hook({**fixture("SessionStart"), "session_id": sid})
        self.assertEqual([p for p in self.tmp.rglob("*") if p.is_file()], [])

    def test_events_without_a_state_add_nothing(self):
        self.run_hook(fixture("PreToolUse_Edit"), now=T0)
        before = self.history_path().read_bytes()
        for payload in (
            {**fixture("SessionStart"), "hook_event_name": "PreCompact"},
            {**fixture("Notification_idle_prompt"), "notification_type": "auth_success"},
        ):
            self.run_hook(payload, now=T0 + 5)
            self.assertEqual(self.history_path().read_bytes(), before)

    def test_files_are_private(self):
        self.run_hook(fixture("SessionStart"), now=T0)
        self.assertEqual(stat.S_IMODE(self.history_path().stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.history_dir.stat().st_mode), 0o700)

    def test_a_history_folder_that_is_not_one_does_not_stop_the_session_file(self):
        self.history_dir.write_text("in the way")
        self.run_hook(fixture("UserPromptSubmit"), now=T0)
        self.assertEqual(self.read()["state"], "working")
        self.assertEqual(self.history_dir.read_text(), "in the way")

    def test_a_history_file_that_cannot_be_written_does_not_stop_the_session_file(self):
        self.history_dir.mkdir()
        self.history_path().mkdir()  # a folder where the file should be
        self.run_hook(fixture("UserPromptSubmit"), now=T0)
        self.run_hook(fixture("Stop"), now=T0 + 1)
        self.assertEqual(self.read()["state"], "done")

    def test_an_unwritable_state_folder_writes_nothing_anywhere(self):
        blocker = self.tmp / "blocker"
        blocker.write_text("not a folder")
        for name in ("SessionStart", "UserPromptSubmit", "Stop", "SessionEnd"):
            self.run_hook(fixture(name), CLAWD_STATE_DIR=str(blocker / "state"))
        self.assertEqual(blocker.read_text(), "not a folder")
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["blocker", "config", "home", "state"])
        self.assertEqual([list(d.iterdir()) for d in (self.state, self.config, self.home)], [[], [], []])

    def test_every_recorded_payload_is_silent_with_history_on(self):
        for path in sorted(FIXTURES.glob("*.json")):
            with self.subTest(fixture=path.name):
                self.run_hook(json.loads(path.read_text()))

    def test_a_damaged_history_file_is_appended_to_as_it_is(self):
        self.history_dir.mkdir()
        self.history_path().write_text('{"t": 5, "state": "work\nnot json\n')
        self.run_hook(fixture("UserPromptSubmit"), now=T0)
        text = self.history_path().read_text()
        self.assertTrue(text.startswith('{"t": 5, "state": "work\nnot json\n'))  # the hook never rewrites a file
        self.assertEqual(json.loads(text.splitlines()[-1])["state"], "working")


class TurnedOff(HistoryCase):
    def test_a_no_history_file_stops_the_recording_and_nothing_else(self):
        (self.state / "no-history").write_text("")
        for i, name in enumerate(("SessionStart", "UserPromptSubmit", "PermissionRequest", "Stop", "SessionEnd")):
            self.run_hook(fixture(name), now=T0 + i)
            if name != "SessionEnd":
                self.assertEqual(self.read()["state"], {"SessionStart": "ready", "UserPromptSubmit": "working",
                                                        "PermissionRequest": "waiting", "Stop": "done"}[name])
        self.assertFalse(self.session_path().exists())
        self.assertFalse(self.history_dir.exists())

    def test_turning_it_off_and_on_again(self):
        self.run_hook(fixture("SessionStart"), now=T0)
        (self.state / "no-history").write_text("")
        self.run_hook(fixture("UserPromptSubmit"), now=T0 + 1)
        self.assertEqual(self.states(), ["ready"])
        (self.state / "no-history").unlink()
        self.run_hook(fixture("Stop"), now=T0 + 2)  # working -> done is a change from the session file's point of view
        self.assertEqual(self.states(), ["ready", "done"])


class Concurrency(HistoryCase):
    def test_overlapping_events_of_one_session_append_whole_lines_and_never_a_repeat(self):
        for _ in range(4):
            self.history_path().unlink(missing_ok=True)
            self.session_path().unlink(missing_ok=True)
            payloads = [fixture("UserPromptSubmit"), fixture("Stop")] * 6
            self.run_together(payloads)
            lines = self.lines()  # every line parses: nothing was interleaved
            self.assertGreaterEqual(len(lines), 1)
            states = [line["state"] for line in lines]
            for a, b in zip(states, states[1:]):
                self.assertNotEqual(a, b, f"two lines in a row for {a}: {states}")
            self.assertEqual(states[-1], self.read()["state"])  # the history ends where the session file does
            self.assertTrue(all(line["t"] == T0 for line in lines))

    def test_overlapping_events_that_all_mean_the_same_state_append_one_line(self):
        self.run_together([fixture("UserPromptSubmit")] * 10)
        self.assertEqual(self.states(), ["working"])

    def test_overlapping_sessions_do_not_mix_their_files(self):
        ids = [f"00000000-0000-4000-8000-{n:012d}" for n in range(6)]
        self.run_together([{**fixture("UserPromptSubmit"), "session_id": sid} for sid in ids])
        for sid in ids:
            self.assertEqual(self.states(sid), ["working"])


class TheContract(HistoryCase):
    """One jq call per run, nothing printed, and a quick run: with the history on, as before."""

    def counting_jq(self):
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir(exist_ok=True)
        count = self.tmp / "jq-count"
        wrapper = bin_dir / "jq"
        wrapper.write_text(f'#!/bin/bash\necho x >> "{count}"\nexec "{shutil.which("jq")}" "$@"\n')
        wrapper.chmod(0o755)
        return f"{bin_dir}:{os.environ['PATH']}", count

    def test_one_jq_call_per_run_whether_or_not_a_line_is_appended(self):
        path, count = self.counting_jq()
        runs = ("SessionStart", "UserPromptSubmit", "PreToolUse_Edit", "PermissionRequest", "Stop", "SessionEnd")
        for i, name in enumerate(runs):
            self.run_hook(fixture(name), now=T0 + i, PATH=path)
        self.assertEqual(len(count.read_text().splitlines()), len(runs))
        self.assertEqual(self.states(), ["ready", "working", "waiting", "done", "ended"])

    def test_the_appending_starts_no_program_of_its_own(self):
        # the append is a shell redirect: with only jq, flock, mv and mkdir on PATH the line is still written
        bin_dir = self.tmp / "only"
        bin_dir.mkdir()
        for name in ("jq", "flock", "mv", "mkdir", "rm", "cat"):
            (bin_dir / name).symlink_to(shutil.which(name))
        self.run_hook(fixture("UserPromptSubmit"), now=T0, PATH=str(bin_dir))
        self.run_hook(fixture("Stop"), now=T0 + 1, PATH=str(bin_dir))
        self.assertEqual(self.states(), ["working", "done"])


if __name__ == "__main__":
    unittest.main()
