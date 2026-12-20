"""Tests for what bin/clawd-hook records for `clawd-status usage`: three values of the payload (the transcript's path, the
model and the context window of the lead), in the session file under `usage`, and nothing else of it; and the switch
$CLAWD_STATE_DIR/no-usage that turns the recording off.

Like the other hook tests, every run uses temp folders and a clean environment.
"""
import json
import unittest

from tests.test_hook import KEYS, SID, T0, HookCase, fixture

TRANSCRIPT = "/home/user/.claude/projects/-tmp-clawd-fixture-work/11111111-2222-4333-8444-555555555555.jsonl"
MODEL = "claude-haiku-5-5"            # what the recorded payloads carry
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


class Switch(HookCase):
    def test_with_no_usage_the_session_file_has_no_usage_key(self):
        (self.state).mkdir(exist_ok=True)
        (self.state / "no-usage").touch()
        s = self.event("PreToolUse_Edit")
        self.assertNotIn("usage", s)
        self.assertEqual(set(s), KEYS - {"usage"})
        self.assertNotIn("claude-haiku", self.session_path().read_text())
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
