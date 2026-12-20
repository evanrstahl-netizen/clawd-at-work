"""Tests for what bin/clawd-hook records for `clawd-status usage`: three values of the payload (the transcript's path, the
model and the context window of the lead), in the session file under `usage`, and nothing else of it; and the switch
$CLAWD_STATE_DIR/no-usage that turns the recording off.

Like the other hook tests, every run uses temp folders and a clean environment.
"""
import json
import subprocess
import time
import unittest

from tests.test_hook import KEYS, SID, T0, HookCase, fixture
from tests.usage_helpers import STATUS

TRANSCRIPT = "/home/user/.claude/projects/-tmp-clawd-fixture-work/11111111-2222-4333-8444-555555555555.jsonl"
MODEL = "example-model-large"            # what the recorded payloads carry
LIMIT = 1000000


class Recorded(HookCase):
    def usage(self):
        return self.read()["usage"]

    def test_a_tool_event_of_the_lead_records_the_path_the_model_and_the_window(self):
        self.event("PreToolUse_Edit")
        self.assertEqual(self.usage(), {"transcript": TRANSCRIPT, "model": MODEL, "context_limit": LIMIT})

    def test_every_event_that_carries_them_does(self):
        for name in ("PreToolUse_Read", "PreToolUse_Bash", "PostToolUse", "PostToolUseFailure", "Stop"):
            with self.subTest(event=name):
                self.assertEqual(self.event(name)["usage"], {"transcript": TRANSCRIPT, "model": MODEL, "context_limit": LIMIT})

    def test_an_event_without_a_model_keeps_what_was_recorded_and_still_gives_the_path(self):
        self.event("PreToolUse_Edit")
        self.event("UserPromptSubmit")        # no model, no context_window in this payload
        self.assertEqual(self.usage(), {"transcript": TRANSCRIPT, "model": MODEL, "context_limit": LIMIT})
        moved = fixture("UserPromptSubmit", transcript_path="/home/user/.claude/projects/-tmp-other/other.jsonl")
        self.run_hook(moved, now=T0 + 1)
        self.assertEqual(self.usage()["transcript"], "/home/user/.claude/projects/-tmp-other/other.jsonl")
        self.assertEqual(self.usage()["model"], MODEL)

    def test_a_session_that_has_not_seen_a_model_yet_has_nulls(self):
        self.event("SessionStart")
        self.assertEqual(self.usage(), {"transcript": TRANSCRIPT, "model": None, "context_limit": None})

    def test_a_subagents_event_changes_neither_the_model_nor_the_window(self):
        self.event("PreToolUse_Edit")
        # the subagent runs another model with another window: it is not the lead's
        self.run_hook(fixture("PreToolUse_Read_subagent", model="other-model", context_window={"context_window_size": 200000}), now=T0 + 1)
        self.assertEqual(self.usage(), {"transcript": TRANSCRIPT, "model": MODEL, "context_limit": LIMIT})
        self.run_hook(fixture("SubagentStop", model="other-model", context_window={"context_window_size": 200000}, agent_id="agentfixture0000001"), now=T0 + 2)
        self.assertEqual(self.usage(), {"transcript": TRANSCRIPT, "model": MODEL, "context_limit": LIMIT})

    def test_a_new_model_brings_its_own_window(self):
        self.event("PreToolUse_Edit")
        self.run_hook(fixture("PreToolUse_Edit", model="example-model-small", context_window={"context_window_size": 200000}), now=T0 + 1)
        self.assertEqual(self.usage(), {"transcript": TRANSCRIPT, "model": "example-model-small", "context_limit": 200000})
        # a payload that names a model but no window: the old window belonged to the old model
        self.run_hook(fixture("PreToolUse_Edit", model="example-model-large", context_window=None), now=T0 + 2)
        self.assertEqual(self.usage(), {"transcript": TRANSCRIPT, "model": "example-model-large", "context_limit": None})
        # the lead's events carry the model and the window together; one that names the model and no window leaves it unknown
        self.run_hook(fixture("PreToolUse_Edit", model="example-model-small", context_window={"context_window_size": 64000}), now=T0 + 3)
        self.run_hook(fixture("PreToolUse_Edit", model="example-model-small", context_window=None), now=T0 + 4)
        self.assertEqual(self.usage(), {"transcript": TRANSCRIPT, "model": "example-model-small", "context_limit": None})
        # an event without a model (a prompt, a start) changes neither
        self.run_hook(fixture("PreToolUse_Edit", model="example-model-small", context_window={"context_window_size": 64000}), now=T0 + 5)
        self.run_hook(fixture("UserPromptSubmit"), now=T0 + 6)
        self.assertEqual(self.usage(), {"transcript": TRANSCRIPT, "model": "example-model-small", "context_limit": 64000})

    def test_a_payload_that_makes_no_sense_never_stops_the_session_file_being_written(self):
        # the hook copies what the payload says (`clawd-status usage` checks the kinds and the ranges), and an event with odd
        # values in these fields is still an event: the state is written
        for window in ("text", 5, [1, 2], None, {"context_window_size": "x"}, {"context_window_size": None}):
            with self.subTest(window=window):
                self.session_path().unlink(missing_ok=True)
                self.run_hook(fixture("PreToolUse_Edit", context_window=window, model="m", transcript_path=["x"]), now=T0)
                self.assertEqual(self.read()["state"], "working")
                self.assertIn("usage", self.read())
        for odd in (5, ["x"], {"a": 1}, None, ""):
            with self.subTest(odd=odd):
                self.session_path().unlink(missing_ok=True)
                self.run_hook(fixture("PreToolUse_Edit", model=odd, transcript_path=odd), now=T0)
                self.assertEqual(self.read()["state"], "working")

    def test_a_payload_without_a_model_leaves_the_model_and_the_window_that_were_recorded(self):
        self.event("PreToolUse_Edit")
        self.run_hook(fixture("PreToolUse_Edit", model=None, context_window={"context_window_size": 5}), now=T0 + 1)
        self.assertEqual(self.usage(), {"transcript": TRANSCRIPT, "model": MODEL, "context_limit": LIMIT})

    def test_the_session_file_gains_the_one_key_and_nothing_else(self):
        for name in ("SessionStart", "UserPromptSubmit", "PreToolUse_Edit", "PermissionRequest", "Stop", "SubagentStart"):
            with self.subTest(event=name):
                self.assertEqual(set(self.event(name)), KEYS)
                self.assertIn("usage", KEYS)

    def test_no_text_of_the_payload_reaches_the_session_file_or_the_history(self):
        marker = "MARKER-do-not-keep-0451"
        payloads = [
            fixture("UserPromptSubmit", prompt=f"please {marker}"),
            fixture("Stop", last_assistant_message=f"done {marker}"),
            fixture("PostToolUse", tool_response={"stdout": f"output {marker}"}),
        ]
        for i, payload in enumerate(payloads):
            self.run_hook(payload, now=T0 + i)
        for path in self.state.rglob("*"):
            if path.is_file():
                self.assertNotIn(marker, path.read_text(encoding="utf-8", errors="replace"), str(path))


class Bounded(HookCase):
    """What the hook does with values that are the wrong kind or too big: it copies three values and must never be slowed, stopped or
    made to write a file that `clawd-status sessions` cannot read by them (it reads at most 64 KB of a session file)."""

    def sessions_listed(self):
        done = subprocess.run([str(STATUS), "sessions"], capture_output=True, env=self.env())
        return [s["session_id"] for s in json.loads(done.stdout)["sessions"]]

    def timed(self, payload, now=T0):
        started = time.monotonic()
        self.run_hook(payload, now)
        return time.monotonic() - started

    def test_a_model_of_100_kb_is_not_recorded_and_costs_no_time_and_no_session(self):
        took = self.timed(fixture("PreToolUse_Edit", model="m" * 100_000))
        self.assertLess(took, 1.0)                            # it was 1.7 s: the time grew with the square of the length
        self.assertLess(self.session_path().stat().st_size, 8192)
        self.assertEqual(self.read()["state"], "working")
        self.assertEqual(self.read()["usage"], {"transcript": TRANSCRIPT, "model": None, "context_limit": None})
        self.assertEqual(self.sessions_listed(), [SID])       # a file over 64 KB made the session vanish from the widget

    def test_a_transcript_path_of_100_kb_is_not_recorded_either(self):
        took = self.timed(fixture("PreToolUse_Edit", transcript_path="/" + "x" * 100_000 + ".jsonl"))
        self.assertLess(took, 1.0)
        self.assertLess(self.session_path().stat().st_size, 8192)
        self.assertEqual(self.read()["usage"], {"transcript": None, "model": MODEL, "context_limit": LIMIT})
        self.assertEqual(self.sessions_listed(), [SID])

    def test_the_longest_values_that_are_kept_and_the_shortest_that_are_not(self):
        usage = self.event("PreToolUse_Edit", model="m" * 64, transcript_path="/" + "x" * 1023)["usage"]
        self.assertEqual((len(usage["model"]), len(usage["transcript"])), (64, 1024))
        usage = self.event("PreToolUse_Edit", model="m" * 65, transcript_path="/" + "x" * 1024)["usage"]
        self.assertEqual((usage["model"], usage["transcript"]), ("m" * 64, "/" + "x" * 1023))    # not recorded: the earlier ones stay

    def test_a_context_window_of_the_wrong_kind_is_not_a_limit(self):
        for window in ("text", 5, [1, 2], None, True, {"context_window_size": "x"}, {"context_window_size": None}, {"context_window_size": [1]},
                       {"context_window_size": {"a": 1}}, {"context_window_size": True}, {"context_window_size": "9" * 100_000}):
            with self.subTest(window=str(window)[:40]):
                self.session_path().unlink(missing_ok=True)
                self.run_hook(fixture("PreToolUse_Edit", context_window=window), now=T0)
                self.assertEqual(self.read()["state"], "working")
                self.assertIsNone(self.read()["usage"]["context_limit"])

    def test_values_of_the_wrong_kind_are_never_recorded(self):
        for odd in (5, ["x"], {"a": 1}, True, False, 1.5):
            with self.subTest(odd=odd):
                self.session_path().unlink(missing_ok=True)
                self.run_hook(fixture("PreToolUse_Edit", model=odd, transcript_path=odd), now=T0)
                self.assertEqual(self.read()["state"], "working")
                self.assertEqual(self.read()["usage"], {"transcript": None, "model": None, "context_limit": None})

    WRONG_USAGE = ["abc", "", 5, 0, 1.5, True, False, None, [1], [], [{"model": "x"}], {}, {"model": 5, "transcript": [1], "context_limit": "x"},
                   {"model": {"a": 1}, "transcript": {"b": 2}, "context_limit": [3]}, {"model": "m" * 100_000, "transcript": "/" + "x" * 5000},
                   {"model": None, "transcript": None, "context_limit": None}, {"context_limit": 1e308}]

    def test_a_previous_usage_of_every_wrong_kind_never_stops_the_hook(self):
        for wrong in self.WRONG_USAGE:
            with self.subTest(previous=str(wrong)[:40]):
                self.session_path().unlink(missing_ok=True)
                self.event("UserPromptSubmit", now=T0)
                doc = self.read()
                doc["usage"] = wrong
                self.session_path().write_text(json.dumps(doc))
                # an event that carries no model (it reads the previous record), then one that does, then one that does not again
                self.run_hook(fixture("PostToolUse", model=None, context_window=None), now=T0 + 1)
                after = self.read()
                self.assertEqual(after["state"], "working", "the event was not written")
                self.assertEqual(after["since"], T0)
                self.assertEqual(set(after["usage"]), {"transcript", "model", "context_limit"})
                self.assertEqual(after["usage"]["transcript"], TRANSCRIPT)
                self.assertLess(self.session_path().stat().st_size, 8192)
                self.run_hook(fixture("Stop"), now=T0 + 2)
                self.assertEqual(self.read()["state"], "done")
                self.assertEqual(self.read()["usage"], {"transcript": TRANSCRIPT, "model": MODEL, "context_limit": LIMIT})

    def test_a_previous_usage_with_a_good_part_keeps_that_part(self):
        self.event("UserPromptSubmit", now=T0)
        doc = self.read()
        doc["usage"] = {"model": "example-model-small", "transcript": "/home/user/x.jsonl", "context_limit": "x"}
        self.session_path().write_text(json.dumps(doc))
        self.run_hook(fixture("UserPromptSubmit"), now=T0 + 1)
        self.assertEqual(self.read()["usage"], {"transcript": TRANSCRIPT, "model": "example-model-small", "context_limit": None})


class EveryString(HookCase):
    """Every string the hook copies out of a payload into the session file or the history is cut or refused: 100 KB of any of them takes
    no time and leaves a file that `clawd-status sessions` can read (a 100 KB `cwd` took 6.9 s and wrote 200 KB)."""

    BIG = 100_000

    def listed(self):
        done = subprocess.run([str(STATUS), "sessions"], capture_output=True, env=self.env())
        return [s["session_id"] for s in json.loads(done.stdout)["sessions"]]

    def check(self, name, **top):
        self.session_path().unlink(missing_ok=True)
        started = time.monotonic()
        self.run_hook(fixture(name, **top), now=T0)
        took = time.monotonic() - started
        self.assertLess(took, 1.0, f"{name} took {took:.2f} s")
        self.assertLess(self.session_path().stat().st_size, 16384, name)
        hist = self.state / "history" / f"{SID}.jsonl"
        if hist.exists():
            self.assertLess(hist.stat().st_size, 4096, name)
        self.assertEqual(self.listed(), [SID], name)
        return self.read()

    def test_a_cwd_of_100_kb_counts_as_none_and_the_previous_one_is_kept(self):
        s = self.check("PreToolUse_Edit", cwd="/" + "d" * self.BIG)
        self.assertEqual((s["cwd"], s["project"]), ("", ""))
        self.session_path().unlink()
        self.run_hook(fixture("UserPromptSubmit", cwd="/home/user/projects/docs-site"), now=T0)
        self.run_hook(fixture("PreToolUse_Edit", cwd="/" + "d" * self.BIG), now=T0 + 1)
        s = self.read()
        self.assertEqual((s["cwd"], s["project"], s["state"]), ("/home/user/projects/docs-site", "docs-site", "working"))

    def test_the_longest_cwd_that_is_kept_and_the_shortest_that_is_not(self):
        self.assertEqual(len(self.check("PreToolUse_Edit", cwd="/" + "d" * 4095)["cwd"]), 4096)
        self.assertEqual(self.check("PreToolUse_Edit", cwd="/" + "d" * 4096)["cwd"], "")
        s = self.check("PreToolUse_Edit", cwd="/a/" + "p" * 3000)
        self.assertEqual(len(s["project"]), 3000)             # the project is a part of the cwd, so it is bounded by it (and kept, as ever)

    def test_a_session_end_with_a_100_kb_cwd_writes_a_small_history_line(self):
        self.run_hook(fixture("UserPromptSubmit"), now=T0)
        started = time.monotonic()
        self.run_hook(fixture("SessionEnd", cwd="/" + "d" * self.BIG), now=T0 + 1)
        self.assertLess(time.monotonic() - started, 1.0)
        lines = (self.state / "history" / f"{SID}.jsonl").read_text().splitlines()
        self.assertLess(max(len(l) for l in lines), 2048)
        self.assertEqual(json.loads(lines[-1])["state"], "ended")

    def test_100_kb_in_every_other_string_of_a_payload(self):
        big = "w" * self.BIG
        cases = [
            ("PreToolUse_Bash", {"tool_name": big}),
            ("PreToolUse_Bash", {"tool_input": {"command": big}}),
            ("PreToolUse_Read", {"tool_input": {"file_path": "/" + big}}),
            ("PreToolUse_Read", {"tool_input": {"file_path": big + "/" + big}}),
            ("PreToolUse_Read", {"tool_input": {"pattern": big}}),
            ("PreToolUse_WebSearch", {"tool_input": {"query": big}}),
            ("PreToolUse_Task", {"tool_input": {"description": big, "prompt": big}}),
            ("PreToolUse_Read", {"tool_input": {"url": big}}),
            ("PermissionRequest", {"tool_input": {"command": big}, "tool_name": big}),
            ("Notification_permission_prompt", {"message": big}),
            ("Notification_elicitation_dialog", {"message": big}),
            ("Notification_idle_prompt", {"message": big}),
            ("StopFailure", {"last_assistant_message": big, "error": big}),
            ("Stop", {"last_assistant_message": big}),
            ("UserPromptSubmit", {"prompt": big}),
            ("PostToolUse", {"tool_response": {"stdout": big}}),
            ("SubagentStart", {"agent_id": big, "agent_type": big}),
            ("PreToolUse_Read_subagent", {"agent_id": big, "agent_type": big}),
            ("SubagentStop", {"agent_id": big, "last_assistant_message": big}),
            ("PermissionRequest_Write_subagent", {"agent_id": big, "agent_type": big, "tool_name": big}),
            ("SessionStart", {"source": big}),
            ("PreToolUse_Edit", {"permission_mode": big, "prompt_id": big, "hook_event_name_extra": big}),
        ]
        for name, top in cases:
            with self.subTest(event=name, fields=",".join(top)):
                self.check(name, **top)


class Switch(HookCase):
    def test_with_no_usage_the_session_file_has_no_usage_key(self):
        (self.state).mkdir(exist_ok=True)
        (self.state / "no-usage").touch()
        s = self.event("PreToolUse_Edit")
        self.assertNotIn("usage", s)
        self.assertEqual(set(s), KEYS - {"usage"})
        self.assertNotIn("example-model-large", self.session_path().read_text())
        self.assertNotIn(".jsonl", self.session_path().read_text())

    def test_switching_it_off_drops_what_was_recorded_at_the_next_event_and_on_again_brings_it_back(self):
        self.event("PreToolUse_Edit")
        self.assertIn("usage", self.read())
        (self.state / "no-usage").touch()
        self.event("PostToolUse")
        self.assertNotIn("usage", self.read())
        (self.state / "no-usage").unlink()
        self.event("PostToolUse")
        self.assertEqual(self.read()["usage"], {"transcript": TRANSCRIPT, "model": MODEL, "context_limit": LIMIT})

    def test_the_switch_does_not_touch_the_history_or_the_other_files(self):
        (self.state / "no-usage").touch()
        self.event("UserPromptSubmit")
        self.event("Stop", now=T0 + 90)
        self.assertEqual(sorted(p.name for p in self.sessions.iterdir()), [f".{SID}.lock", f"{SID}.json"])
        lines = (self.state / "history" / f"{SID}.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(l)["state"] for l in lines], ["working", "done"])


if __name__ == "__main__":
    unittest.main()
