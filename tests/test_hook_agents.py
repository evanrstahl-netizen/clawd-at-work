"""Tests for the record bin/clawd-hook keeps of each live subagent (the `agents` list of the session file).

A subagent has its own record, {id, type, activity, detail, since, started}. Its tool events, which carry its agent_id,
update that record and nothing of the lead's: a subagent's `Bash · npm test` is not what the lead is doing. The state
machine of the session itself (working, waiting for you, the pending Stop, the two-hour expiry) is the one the other hook
tests describe; these tests are about what the records add to it.

Like the other hook tests, every run uses temp folders and a clean environment.
"""
import json
import os
import shutil
import subprocess
import unittest

from tests.test_hook import HOOK, KEYS, ROOT, SID, T0, HookCase, fixture

PREVIOUS_HOOK = ROOT / "tests" / "frozen" / "clawd-hook-b4170cd"   # the hook before the records, frozen (see its header)

RECORD_KEYS = {"id", "type", "activity", "detail", "since", "started"}
ACTIVITIES = {"brief", "think", "read", "write", "bash", "web"}
ASK = "Wants to use Write: out.txt"           # PermissionRequest_Write_subagent
READ = ("read", "Read · note1.txt")           # PreToolUse_Read_subagent
BASH = ("bash", "Bash · echo hi")             # PreToolUse_Bash_subagent
THINK = ("think", "Thinking")


def rec(agent_id, activity="brief", detail="Briefing", since=T0, started=None, type_="general-purpose"):
    """The record the hook writes."""
    return {"id": agent_id, "type": type_, "activity": activity, "detail": detail, "since": since,
            "started": since if started is None else started}


class AgentCase(HookCase):
    def start(self, *ids, now=T0):
        """A turn with the lead at work (Edit) and these subagents started one second apart."""
        self.event("UserPromptSubmit", now=now)
        self.event("PreToolUse_Edit", now=now)
        for i, name in enumerate(ids):
            self.agent("SubagentStart", name, now=now + 1 + i)
        return self.read()

    def by_id(self, s=None):
        return {a["id"]: a for a in (s or self.read())["agents"]}

    def tool(self, name, agent_id, now, **top):
        """A tool event of a subagent: the real payloads of its Read and Bash, with its agent_id."""
        return self.event(name, now=now, agent_id=agent_id, **top)

    def lead(self, s):
        """What the session says about the lead itself."""
        return {k: s[k] for k in ("state", "activity", "detail", "since", "turn_started", "waiting_agent")}

    def old_file(self, ids, started, **change):
        """The session file as the previous hook wrote it: ids and start times, no records."""
        doc = {**self.read(), "subagents": len(ids), "subagent_ids": ids, "subagent_started": started, **change}
        del doc["agents"]
        self.session_path().write_text(json.dumps(doc))
        return doc


class Lifecycle(AgentCase):
    def test_a_start_adds_a_record_in_the_briefing(self):
        s = self.agent("SubagentStart", "a", now=T0)
        self.assertEqual(s["agents"], [rec("a")])
        self.assertEqual(set(s["agents"][0]), RECORD_KEYS)
        self.assertEqual((s["subagents"], s["subagent_ids"], s["subagent_started"]), (1, ["a"], [T0]))
        self.assertEqual(set(s), KEYS)

    def test_the_agent_type_is_the_one_the_start_carries(self):
        for given, kept in (("general-purpose", "general-purpose"), ("Explore", "Explore"), (None, ""), (7, ""), ("", ""),
                            (["x"], ""), ({"a": 1}, ""), ("  spaced   out  ", "spaced out")):
            with self.subTest(agent_type=given):
                self.session_path().unlink(missing_ok=True)
                s = self.agent("SubagentStart", "a", now=T0, agent_type=given)
                self.assertEqual(s["agents"][0]["type"], kept)

    def test_a_start_without_any_agent_type_key(self):
        payload = {k: v for k, v in fixture("SubagentStart").items() if k != "agent_type"}
        self.run_hook(payload)
        self.assertEqual(self.read()["agents"], [rec("agentfixture0000001", type_="")])

    def test_a_start_leaves_what_the_lead_is_doing_alone(self):
        self.event("UserPromptSubmit", now=T0)
        before = self.event("PreToolUse_Edit", now=T0 + 1)
        s = self.agent("SubagentStart", "a", now=T0 + 2)
        self.assertEqual(self.lead(s), self.lead(before))

    def test_records_are_kept_in_start_order_and_a_stop_removes_its_own(self):
        for i, name in enumerate("abc"):
            self.agent("SubagentStart", name, now=T0 + i)
        s = self.agent("SubagentStop", "b", now=T0 + 5)
        self.assertEqual([a["id"] for a in s["agents"]], ["a", "c"])
        self.assertEqual((s["subagents"], s["subagent_ids"], s["subagent_started"]), (2, ["a", "c"], [T0, T0 + 2]))
        s = self.agent("SubagentStop", "a", now=T0 + 6)
        s = self.agent("SubagentStop", "c", now=T0 + 7)
        self.assertEqual((s["agents"], s["subagents"], s["subagent_ids"]), ([], 0, []))

    def test_a_second_stop_changes_nothing(self):
        self.agent("SubagentStart", "a", now=T0)
        self.agent("SubagentStart", "b", now=T0 + 1)
        self.agent("SubagentStop", "a", now=T0 + 2)
        before = self.session_path().read_bytes()
        s = self.agent("SubagentStop", "a", now=T0 + 3, stop_hook_active=True)
        self.assertEqual(self.session_path().read_bytes(), before)
        self.assertEqual([a["id"] for a in s["agents"]], ["b"])

    def test_a_stop_for_an_id_that_was_never_listed_changes_nothing(self):
        self.agent("SubagentStart", "a", now=T0)
        before = self.session_path().read_bytes()
        self.agent("SubagentStop", "never-started", now=T0 + 1)
        self.assertEqual(self.session_path().read_bytes(), before)

    def test_a_repeated_start_goes_back_to_the_briefing_at_the_end_of_the_list(self):
        self.agent("SubagentStart", "a", now=T0)
        self.agent("SubagentStart", "b", now=T0 + 1)
        self.tool("PreToolUse_Read_subagent", "a", T0 + 5)
        s = self.agent("SubagentStart", "a", now=T0 + 9, agent_type="Explore")
        self.assertEqual([a["id"] for a in s["agents"]], ["b", "a"])
        self.assertEqual(self.by_id(s)["a"], rec("a", since=T0 + 9, type_="Explore"))
        # a start that carries no type keeps the one the record has
        s = self.agent("SubagentStart", "a", now=T0 + 10, agent_type=None)
        self.assertEqual(self.by_id(s)["a"]["type"], "Explore")

    def test_a_repeated_start_while_briefing_keeps_the_time_of_the_briefing(self):
        self.agent("SubagentStart", "a", now=T0)
        s = self.agent("SubagentStart", "a", now=T0 + 4)
        self.assertEqual(self.by_id(s)["a"], rec("a", since=T0, started=T0 + 4))

    def test_a_start_without_an_agent_id_counts_but_makes_no_record(self):
        payload = {k: v for k, v in fixture("SubagentStart").items() if k != "agent_id"}
        self.run_hook(payload)
        s = self.read()
        self.assertEqual((s["subagents"], s["agents"], s["subagent_ids"]), (1, [], []))
        for bad in (None, 7, "", ["a"], {"x": 1}):
            with self.subTest(agent_id=bad):
                self.run_hook({**payload, "agent_id": bad}, now=T0 + 1)
                self.assertEqual(self.read()["agents"], [])

    def test_the_count_still_includes_agents_that_have_no_record(self):
        payload = {k: v for k, v in fixture("SubagentStart").items() if k != "agent_id"}
        self.run_hook(payload)
        s = self.agent("SubagentStart", "a", now=T0 + 1)
        # a start with an id counts the ids (as it always did), so the one without an id is no longer counted
        self.assertEqual((s["subagents"], [a["id"] for a in s["agents"]]), (1, ["a"]))
        self.run_hook(payload, now=T0 + 2)
        s = self.read()
        self.assertEqual((s["subagents"], [a["id"] for a in s["agents"]]), (2, ["a"]))

    def test_a_fresh_session_start_clears_the_records_and_a_compaction_keeps_them(self):
        self.start("a", "b")
        self.tool("PreToolUse_Read_subagent", "a", T0 + 10)
        before = self.event("PostToolUse", now=T0 + 11)
        after = self.event("SessionStart_compact", now=T0 + 12)
        self.assertEqual(after["agents"], before["agents"])
        self.assertEqual(len(after["agents"]), 2)
        for source in ("startup", "resume", "clear"):
            with self.subTest(source=source):
                s = self.event("SessionStart", now=T0 + 13, source=source)
                self.assertEqual((s["agents"], s["subagents"], s["subagent_ids"], s["subagent_started"]), ([], 0, [], []))
                self.start("a", "b", now=T0 + 20)

    def test_compact_without_a_file_starts_with_no_records(self):
        s = self.event("SessionStart_compact")
        self.assertEqual(s["agents"], [])

    def test_session_end_deletes_the_records_with_the_file(self):
        self.start("a")
        self.run_hook(fixture("SessionEnd"), now=T0 + 5)
        self.assertFalse(self.session_path().exists())

    def test_every_event_writes_the_whole_key_set(self):
        for name in ("SessionStart", "UserPromptSubmit", "PreToolUse_Edit", "PostToolUse", "PermissionRequest", "Stop",
                     "StopFailure", "Notification_idle_prompt", "SubagentStart", "SubagentStop"):
            with self.subTest(event=name):
                self.session_path().unlink(missing_ok=True)
                self.assertEqual(set(self.event(name)), KEYS)


class ToolEvents(AgentCase):
    def test_a_subagents_tool_events_update_its_record(self):
        self.start("a", "b")
        s = self.tool("PreToolUse_Read_subagent", "a", T0 + 10)
        self.assertEqual(self.by_id(s)["a"], rec("a", *READ, since=T0 + 10, started=T0 + 10))
        s = self.tool("PostToolUse_Read_subagent", "a", T0 + 11)
        self.assertEqual(self.by_id(s)["a"], rec("a", *THINK, since=T0 + 11, started=T0 + 11))
        s = self.tool("PreToolUse_Bash_subagent", "a", T0 + 12)
        self.assertEqual(self.by_id(s)["a"], rec("a", *BASH, since=T0 + 12, started=T0 + 12))
        s = self.tool("PostToolUse_Bash_subagent", "a", T0 + 13)
        self.assertEqual(self.by_id(s)["a"], rec("a", *THINK, since=T0 + 13, started=T0 + 13))
        s = self.tool("PostToolUseFailure", "a", T0 + 14)
        self.assertEqual(self.by_id(s)["a"], rec("a", *THINK, since=T0 + 13, started=T0 + 14))
        s = self.tool("PermissionDenied", "a", T0 + 15)
        self.assertEqual(self.by_id(s)["a"], rec("a", *THINK, since=T0 + 13, started=T0 + 15))
        # the sibling was not touched
        self.assertEqual(self.by_id(s)["b"], rec("b", since=T0 + 2))

    def test_since_is_when_the_activity_last_changed(self):
        self.start("a")
        self.tool("PreToolUse_Read_subagent", "a", T0 + 10)
        s = self.tool("PreToolUse_Read_subagent", "a", T0 + 15, tool_input={"file_path": "/tmp/clawd-fixture/work/note2.txt"})
        self.assertEqual(self.by_id(s)["a"], rec("a", "read", "Read · note2.txt", since=T0 + 10, started=T0 + 15))
        s = self.tool("PreToolUse_Bash_subagent", "a", T0 + 20)
        self.assertEqual((self.by_id(s)["a"]["activity"], self.by_id(s)["a"]["since"]), ("bash", T0 + 20))

    def test_tools_map_to_the_leads_activities_and_details(self):
        self.start("a")
        pre = fixture("PreToolUse_Read_subagent")
        rows = [
            ("Read", {"file_path": "/x/y/z.py"}, "read", "Read · z.py"),
            ("Grep", {"pattern": "def main"}, "read", "Grep · def main"),
            ("Glob", {"pattern": "**/*.py"}, "read", "Glob · **/*.py"),
            ("Write", {"file_path": "/x/out.txt", "content": "c"}, "write", "Write · out.txt"),
            ("MultiEdit", {"file_path": "/x/out.txt"}, "write", "MultiEdit · out.txt"),
            ("WebSearch", {"query": "plasma 6"}, "web", "WebSearch · plasma 6"),
            ("WebFetch", {"url": "https://example.org/"}, "web", "WebFetch · https://example.org/"),
            ("Bash", {"command": "make -j8"}, "bash", "Bash · make -j8"),
            ("mcp__thing__go", {}, "bash", "mcp__thing__go"),
            ("TodoWrite", {"todos": []}, "bash", "TodoWrite"),
            ("Bash", {"command": "x" * 200}, "bash", "Bash · " + "x" * 72 + "…"),
        ]
        for i, (tool, tool_input, activity, detail) in enumerate(rows):
            with self.subTest(tool=tool, detail=detail[:20]):
                self.run_hook({**pre, "agent_id": "a", "tool_name": tool, "tool_input": tool_input}, now=T0 + 10 + i)
                a = self.by_id()["a"]
                self.assertEqual((a["activity"], a["detail"]), (activity, detail))
                self.assertLessEqual(len(a["detail"]), 80)
                # and they are what the lead's own event would have said
                self.session_path().unlink()
                self.start("a")
                self.run_hook({k: v for k, v in pre.items() if k not in ("agent_id", "agent_type")}
                              | {"tool_name": tool, "tool_input": tool_input}, now=T0 + 10 + i)
                lead = self.read()
                self.assertEqual((lead["activity"], lead["detail"]), (activity, detail))

    def test_the_leads_detail_is_not_overwritten_by_a_subagents_tools(self):
        self.start("a", "b")
        before = self.event("PreToolUse_Edit", now=T0 + 5)
        self.assertEqual((before["activity"], before["detail"]), ("write", "Edit · sampler.py"))
        for i, (name, agent_id) in enumerate((("PreToolUse_Bash_subagent", "a"), ("PostToolUse_Bash_subagent", "a"),
                                              ("PreToolUse_Read_subagent", "b"), ("PostToolUse_Read_subagent", "b"),
                                              ("PostToolUseFailure", "a"), ("PermissionDenied", "b"))):
            with self.subTest(event=name, agent=agent_id):
                s = self.tool(name, agent_id, T0 + 6 + i)
                self.assertEqual(self.lead(s), self.lead(before))

    def test_the_leads_own_events_do_not_touch_the_records(self):
        self.start("a", "b")
        self.tool("PreToolUse_Read_subagent", "a", T0 + 10)
        before = self.read()["agents"]
        for i, name in enumerate(("PreToolUse_Bash", "PostToolUse", "PostToolUseFailure", "PermissionDenied", "PreToolUse_Edit",
                                  "Notification_idle_prompt", "UserPromptSubmit")):
            with self.subTest(event=name):
                s = self.event(name, now=T0 + 11 + i)
                self.assertEqual([{**a, "started": 0} for a in s["agents"]], [{**a, "started": 0} for a in before])

    def test_the_leads_own_tool_events_still_say_what_the_lead_does(self):
        self.start("a")
        s = self.event("PreToolUse_Bash", now=T0 + 10)
        self.assertEqual((s["state"], s["activity"], s["detail"]), ("working", "bash", "Bash · echo hello"))
        s = self.event("PostToolUse", now=T0 + 11)
        self.assertEqual((s["activity"], s["detail"]), ("think", "Thinking"))

    def test_an_event_without_an_agent_id_is_the_leads_even_with_agents_listed(self):
        self.start("a")
        payload = {k: v for k, v in fixture("PreToolUse_Read_subagent").items() if k not in ("agent_id", "agent_type")}
        self.run_hook(payload, now=T0 + 10)
        s = self.read()
        self.assertEqual((s["activity"], s["detail"]), ("read", "Read · note1.txt"))
        self.assertEqual(self.by_id(s)["a"], rec("a", since=T0 + 1))
        for bad in (None, 7, "", ["a"], {"x": 1}):
            with self.subTest(agent_id=bad):
                self.run_hook({**payload, "agent_id": bad, "tool_name": "Write", "tool_input": {"file_path": "/x/w.txt"}}, now=T0 + 11)
                s = self.read()
                self.assertEqual((s["activity"], s["detail"]), ("write", "Write · w.txt"))
                self.assertEqual(self.by_id(s)["a"], rec("a", since=T0 + 1))

    def test_the_type_is_filled_in_from_a_tool_event_when_the_start_had_none(self):
        self.start()
        payload = {k: v for k, v in fixture("SubagentStart").items() if k != "agent_type"}
        self.run_hook(payload, now=T0 + 1)
        self.assertEqual(self.read()["agents"][0]["type"], "")
        s = self.tool("PreToolUse_Read_subagent", "agentfixture0000001", T0 + 2)
        self.assertEqual(s["agents"][0]["type"], "general-purpose")
        # but a type the record has is not replaced
        s = self.tool("PreToolUse_Read_subagent", "agentfixture0000001", T0 + 3, agent_type="Explore")
        self.assertEqual(s["agents"][0]["type"], "general-purpose")

    def test_a_working_session_stays_as_it_is_and_a_finished_one_goes_back_to_work(self):
        self.start("a")
        before = self.read()
        s = self.tool("PreToolUse_Read_subagent", "a", T0 + 10)
        self.assertEqual((s["state"], s["since"]), (before["state"], before["since"]))
        # the lead's turn ended (an idle prompt, no Stop waiting) and the subagent is still at it
        self.event("Notification_idle_prompt", now=T0 + 100)
        self.assertEqual(self.read()["state"], "done")
        s = self.tool("PreToolUse_Read_subagent", "a", T0 + 110)
        self.assertEqual((s["state"], s["activity"], s["detail"], s["since"]), ("working", "think", "Thinking", T0 + 110))
        self.assertEqual(self.by_id(s)["a"]["detail"], READ[1])

    def test_a_subagents_tool_wakes_a_session_in_error_or_ready_without_naming_its_tool(self):
        for opener in ("StopFailure", "SessionStart"):
            with self.subTest(before=opener):
                self.session_path().unlink(missing_ok=True)
                self.event(opener, now=T0)
                self.agent("SubagentStart", "a", now=T0 + 1)
                s = self.tool("PreToolUse_Bash_subagent", "a", T0 + 5)
                self.assertEqual((s["state"], s["activity"], s["detail"], s["since"]), ("working", "think", "Thinking", T0 + 5))

    def test_an_agent_that_is_not_listed_is_not_revived_and_not_named_in_the_leads_detail(self):
        self.start("a")
        before = self.read()
        s = self.tool("PreToolUse_Bash_subagent", "ghost", T0 + 10)
        self.assertEqual(s["agents"], before["agents"])
        self.assertEqual((s["subagents"], s["subagent_ids"], s["subagent_started"]),
                         (before["subagents"], before["subagent_ids"], before["subagent_started"]))
        self.assertEqual(self.lead(s), self.lead(before))
        for name in ("PostToolUse_Read_subagent", "PostToolUseFailure", "PermissionDenied"):
            s = self.tool(name, "ghost", T0 + 11)
            self.assertEqual(s["agents"], before["agents"], name)
            self.assertEqual((s["activity"], s["detail"]), (before["activity"], before["detail"]), name)

    def test_an_unlisted_agent_wakes_a_finished_session_without_naming_its_tool(self):
        self.event("UserPromptSubmit", now=T0)
        self.event("Stop", now=T0 + 9)
        s = self.tool("PreToolUse_Bash_subagent", "ghost", T0 + 20)
        self.assertEqual((s["state"], s["activity"], s["detail"], s["since"], s["agents"]), ("working", "think", "Thinking", T0 + 20, []))

    def test_an_expired_agent_is_not_revived_by_a_late_event_either(self):
        self.start("a")
        s = self.tool("PreToolUse_Bash_subagent", "a", T0 + 1 + 7201)
        self.assertEqual((s["agents"], s["subagents"], s["subagent_ids"]), ([], 0, []))
        self.assertEqual(s["detail"], "Edit · sampler.py")    # and it did not write the lead's detail

    def test_a_missed_start_is_not_made_up_by_the_agents_tool_events(self):
        self.start()
        s = self.tool("PreToolUse_Read_subagent", "agentfixture0000001", T0 + 5)
        self.assertEqual((s["agents"], s["subagents"]), ([], 0))
        self.assertEqual(s["detail"], "Edit · sampler.py")


class Prompts(AgentCase):
    def test_a_subagents_permission_request(self):
        self.start("a", "b")
        s = self.event("PermissionRequest_Write_subagent", now=T0 + 10, agent_id="a")
        self.assertEqual((s["state"], s["activity"], s["detail"], s["since"], s["waiting_agent"]), ("waiting", "none", ASK, T0 + 10, "a"))
        self.assertEqual(self.by_id(s)["a"], rec("a", "write", ASK, since=T0 + 10, started=T0 + 10))
        self.assertEqual(self.by_id(s)["b"], rec("b", since=T0 + 2))

    def test_the_leads_prompt_names_no_agent(self):
        self.start("a")
        s = self.event("PermissionRequest", now=T0 + 10)
        self.assertEqual((s["state"], s["waiting_agent"]), ("waiting", ""))
        self.assertEqual(self.by_id(s)["a"], rec("a", since=T0 + 1))

    def test_a_sibling_goes_on_working_while_the_prompt_is_open(self):
        self.start("a", "b")
        asked = self.event("PermissionRequest_Write_subagent", now=T0 + 10, agent_id="a")
        s = self.tool("PreToolUse_Bash_subagent", "b", T0 + 11)
        self.assertEqual(self.lead(s), self.lead(asked))                       # the question is still what the session says
        self.assertEqual(self.by_id(s)["b"], rec("b", *BASH, since=T0 + 11, started=T0 + 11))
        self.assertEqual(self.by_id(s)["a"], self.by_id(asked)["a"])           # a still holds its question
        s = self.tool("PostToolUse_Bash_subagent", "b", T0 + 12)
        self.assertEqual(self.by_id(s)["b"], rec("b", *THINK, since=T0 + 12, started=T0 + 12))
        self.assertEqual((s["state"], s["waiting_agent"], s["detail"]), ("waiting", "a", ASK))

    def test_a_subagents_tools_go_on_while_the_leads_own_prompt_is_open(self):
        self.start("a")
        asked = self.event("PermissionRequest", now=T0 + 10)
        s = self.tool("PreToolUse_Read_subagent", "a", T0 + 11)
        self.assertEqual(self.lead(s), self.lead(asked))
        self.assertEqual(self.by_id(s)["a"], rec("a", *READ, since=T0 + 11, started=T0 + 11))

    def test_the_leads_own_events_leave_a_subagents_prompt_open_and_its_record_alone(self):
        self.start("a")
        asked = self.event("PermissionRequest_Write_subagent", now=T0 + 10, agent_id="a")
        s = self.event("PreToolUse_Edit", now=T0 + 11)
        self.assertEqual(self.lead(s), self.lead(asked))
        self.assertEqual(s["agents"], asked["agents"])

    def test_the_askers_next_event_ends_the_prompt_and_updates_its_record(self):
        for name, record in (("PostToolUse_Read_subagent", rec("a", *THINK, since=T0 + 12, started=T0 + 12)),
                             ("PostToolUseFailure", rec("a", *THINK, since=T0 + 12, started=T0 + 12)),
                             ("PermissionDenied", rec("a", *THINK, since=T0 + 12, started=T0 + 12)),
                             ("PreToolUse_Read_subagent", rec("a", *READ, since=T0 + 12, started=T0 + 12))):
            with self.subTest(event=name):
                self.session_path().unlink(missing_ok=True)
                self.start("a", "b")
                self.event("PermissionRequest_Write_subagent", now=T0 + 10, agent_id="a")
                self.tool("PostToolUse_Bash_subagent", "b", T0 + 11)
                s = self.tool(name, "a", T0 + 12)
                # the prompt is over; the lead is simply working, and what the agent runs is in the agent's record
                self.assertEqual((s["state"], s["activity"], s["detail"], s["since"], s["waiting_agent"]),
                                 ("working", "think", "Thinking", T0 + 12, None))
                self.assertEqual(self.by_id(s)["a"], record)

    def test_the_askers_stop_ends_its_prompt_and_removes_its_record(self):
        self.start("a", "b")
        self.event("PermissionRequest_Write_subagent", now=T0 + 10, agent_id="a")
        s = self.agent("SubagentStop", "a", now=T0 + 11)
        self.assertEqual((s["state"], s["detail"], s["waiting_agent"]), ("working", "Thinking", None))
        self.assertEqual([a["id"] for a in s["agents"]], ["b"])

    def test_the_request_of_an_agent_that_is_not_listed_asks_without_a_record(self):
        self.start("a")
        s = self.event("PermissionRequest_Write_subagent", now=T0 + 10, agent_id="ghost")
        self.assertEqual((s["state"], s["detail"], s["waiting_agent"]), ("waiting", ASK, "ghost"))
        self.assertEqual([a["id"] for a in s["agents"]], ["a"])
        self.assertEqual(self.by_id(s)["a"], rec("a", since=T0 + 1))

    def test_the_permission_prompt_notification_keeps_the_question_in_both_places(self):
        self.start("a")
        self.event("PermissionRequest_Write_subagent", now=T0 + 10, agent_id="a")
        s = self.event("Notification_permission_prompt", now=T0 + 16)
        self.assertEqual((s["state"], s["detail"], s["since"], s["waiting_agent"]), ("waiting", ASK, T0 + 10, "a"))
        self.assertEqual(self.by_id(s)["a"], rec("a", "write", ASK, since=T0 + 10, started=T0 + 10))

    def test_a_question_that_a_subagent_asks_through_a_notification(self):
        self.start("a")
        s = self.event("Notification_elicitation_dialog", now=T0 + 10, agent_id="a")
        self.assertEqual((s["state"], s["detail"], s["waiting_agent"]), ("waiting", "Has a question for you", "a"))
        self.assertEqual(self.by_id(s)["a"]["detail"], "Has a question for you")

    def test_a_newer_prompt_belongs_to_its_own_agent(self):
        self.start("a", "b")
        self.event("PermissionRequest_Write_subagent", now=T0 + 10, agent_id="a")
        s = self.event("PermissionRequest_Write_subagent", now=T0 + 11, agent_id="b")
        self.assertEqual((s["waiting_agent"], s["since"]), ("b", T0 + 10))
        self.assertEqual((self.by_id(s)["a"]["detail"], self.by_id(s)["b"]["detail"]), (ASK, ASK))

    def test_the_session_file_with_a_prompt_has_one_line_and_the_whole_key_set(self):
        self.start("a")
        self.event("PermissionRequest_Write_subagent", now=T0 + 10, agent_id="a")
        text = self.session_path().read_text()
        self.assertEqual(text.count("\n"), 1)
        self.assertEqual(set(json.loads(text)), KEYS)


class PendingStop(AgentCase):
    def two_running(self):
        self.start("a", "b")

    def test_a_subagents_tools_leave_the_waiting_text_alone(self):
        self.two_running()
        waiting = self.event("Stop", now=T0 + 100)
        self.assertEqual((waiting["state"], waiting["detail"], waiting["stop_pending"]), ("working", "waiting on 2 subagents", True))
        for i, (name, agent_id) in enumerate((("PreToolUse_Bash_subagent", "a"), ("PostToolUse_Bash_subagent", "a"),
                                              ("PreToolUse_Read_subagent", "b"))):
            with self.subTest(event=name):
                s = self.tool(name, agent_id, T0 + 101 + i)
                self.assertEqual(self.lead(s), self.lead(waiting))
                self.assertEqual((s["subagents"], s["stop_pending"]), (2, True))
        self.assertEqual(self.by_id()["b"], rec("b", *READ, since=T0 + 103, started=T0 + 103))

    def test_the_waiting_text_follows_the_count_while_the_agents_work(self):
        self.two_running()
        self.event("Stop", now=T0 + 100)
        self.tool("PreToolUse_Bash_subagent", "a", T0 + 101)
        s = self.agent("SubagentStop", "a", now=T0 + 102)
        self.assertEqual((s["state"], s["detail"], [a["id"] for a in s["agents"]]), ("working", "waiting on 1 subagent", ["b"]))
        s = self.agent("SubagentStart", "c", now=T0 + 103)
        self.assertEqual((s["detail"], len(s["agents"])), ("waiting on 2 subagents", 2))
        self.tool("PreToolUse_Read_subagent", "c", T0 + 104)
        self.assertEqual(self.read()["detail"], "waiting on 2 subagents")

    def test_the_last_subagent_stop_finishes_the_turn_and_empties_the_list(self):
        self.two_running()
        self.event("Stop", now=T0 + 100)
        self.tool("PreToolUse_Bash_subagent", "a", T0 + 101)
        self.agent("SubagentStop", "a", now=T0 + 110)
        s = self.agent("SubagentStop", "b", now=T0 + 130)
        self.assertEqual((s["state"], s["detail"], s["agents"], s["stop_pending"]), ("done", "Finished · 2 m 10 s", [], False))

    def test_the_wait_text_comes_back_when_the_asker_is_cleared_during_a_pending_stop(self):
        self.two_running()
        self.event("Stop", now=T0 + 100)
        asked = self.event("PermissionRequest_Write_subagent", now=T0 + 101, agent_id="a")
        self.assertEqual((asked["state"], asked["stop_pending"]), ("waiting", True))
        s = self.tool("PostToolUse_Bash_subagent", "a", T0 + 102)
        self.assertEqual((s["state"], s["detail"], s["stop_pending"]), ("working", "waiting on 2 subagents", True))
        self.assertEqual(self.by_id(s)["a"], rec("a", *THINK, since=T0 + 102, started=T0 + 102))

    def test_the_wait_text_is_kept_when_the_askers_own_stop_clears_its_prompt(self):
        # a and b run, the lead's Stop waits for them, b asks and then stops: its prompt goes with it, and the lead still waits for a
        self.two_running()
        self.event("Stop", now=T0 + 100)
        asked = self.event("PermissionRequest_Write_subagent", now=T0 + 101, agent_id="b")
        self.assertEqual((asked["state"], asked["stop_pending"]), ("waiting", True))
        s = self.agent("SubagentStop", "b", now=T0 + 102)
        self.assertEqual((s["state"], s["activity"], s["detail"], s["since"], s["waiting_agent"]),
                         ("working", "think", "waiting on 1 subagent", T0 + 102, None))
        self.assertEqual((s["stop_pending"], s["subagents"], [a["id"] for a in s["agents"]]), (True, 1, ["a"]))
        s = self.tool("PreToolUse_Read_subagent", "a", T0 + 103)        # a's tools leave the text alone
        self.assertEqual((s["state"], s["detail"], s["stop_pending"]), ("working", "waiting on 1 subagent", True))
        s = self.agent("SubagentStop", "a", now=T0 + 104)
        self.assertEqual((s["state"], s["stop_pending"], s["agents"]), ("done", False, []))

    def test_the_askers_stop_without_a_pending_stop_still_says_thinking(self):
        self.start("a", "b")
        self.event("PermissionRequest_Write_subagent", now=T0 + 10, agent_id="b")
        s = self.agent("SubagentStop", "b", now=T0 + 11)
        self.assertEqual((s["state"], s["detail"], s["stop_pending"]), ("working", "Thinking", False))

    def test_the_expiry_that_empties_the_list_finishes_a_pending_stop(self):
        self.start("leaked")
        self.event("Stop", now=T0 + 100)
        s = self.agent("SubagentStop", "other", now=T0 + 1 + 7201)
        self.assertEqual((s["state"], s["agents"], s["stop_pending"], s["subagents"]), ("done", [], False, 0))

    def test_an_agents_own_events_keep_the_pending_stop_waiting(self):
        self.start("a")
        self.event("Stop", now=T0 + 100)
        for t in (6000, 12000, 18000):
            self.tool("PreToolUse_Read_subagent", "a", T0 + t)
        s = self.event("Stop", now=T0 + 20000)
        self.assertEqual((s["state"], s["detail"], s["stop_pending"], len(s["agents"])), ("working", "waiting on 1 subagent", True, 1))
        s = self.agent("SubagentStop", "a", now=T0 + 20100)
        self.assertEqual((s["state"], s["agents"]), ("done", []))

    def test_a_new_prompt_clears_the_flag_and_keeps_the_records(self):
        self.two_running()
        self.event("Stop", now=T0 + 100)
        s = self.event("UserPromptSubmit", now=T0 + 120)
        self.assertEqual((s["stop_pending"], len(s["agents"])), (False, 2))

    def test_a_stop_with_a_subagents_prompt_open_only_sets_the_flag(self):
        self.two_running()
        asked = self.event("PermissionRequest_Write_subagent", now=T0 + 10, agent_id="a")
        s = self.event("Stop", now=T0 + 20)
        self.assertEqual((s["state"], s["detail"], s["waiting_agent"], s["stop_pending"]), ("waiting", ASK, "a", True))
        self.assertEqual(s["agents"], asked["agents"])


class Expiry(AgentCase):
    def test_a_subagents_own_tool_events_renew_it_and_nobody_elses_do(self):
        self.agent("SubagentStart", "a", now=T0)
        self.agent("SubagentStart", "b", now=T0 + 1)
        s = self.tool("PreToolUse_Read_subagent", "a", T0 + 7000)
        self.assertEqual([(a["id"], a["started"]) for a in s["agents"]], [("a", T0 + 7000), ("b", T0 + 1)])
        self.assertEqual(s["subagent_started"], [T0 + 7000, T0 + 1])
        s = self.event("PostToolUse", now=T0 + 7100)               # the lead's event renews nobody
        self.assertEqual(s["subagent_started"], [T0 + 7000, T0 + 1])
        s = self.tool("PostToolUse_Read_subagent", "ghost", T0 + 7101)   # neither does an agent that is not listed
        self.assertEqual(s["subagent_started"], [T0 + 7000, T0 + 1])

    def test_a_silent_agent_is_dropped_after_two_hours_by_any_event(self):
        for name in ("PostToolUse", "PreToolUse_Edit", "PermissionRequest", "Notification_idle_prompt", "UserPromptSubmit"):
            with self.subTest(event=name):
                self.session_path().unlink(missing_ok=True)
                self.agent("SubagentStart", "old", now=T0)
                self.agent("SubagentStart", "recent", now=T0 + 3600)
                s = self.event(name, now=T0 + 7200)
                self.assertEqual([a["id"] for a in s["agents"]], ["old", "recent"])
                s = self.event(name, now=T0 + 7201)
                self.assertEqual((s["subagents"], [a["id"] for a in s["agents"]], s["subagent_ids"]), (1, ["recent"], ["recent"]))
                s = self.event(name, now=T0 + 3600 + 7201)
                self.assertEqual((s["subagents"], s["agents"]), (0, []))

    def test_the_time_limit_can_be_set_with_an_environment_variable(self):
        ttl = {"CLAWD_SUBAGENT_TTL": "30"}
        self.agent("SubagentStart", "a", now=T0)
        self.assertEqual(len(self.event("PostToolUse", now=T0 + 30, extra=ttl)["agents"]), 1)
        self.assertEqual(self.event("PostToolUse", now=T0 + 31, extra=ttl)["agents"], [])

    def test_the_set_is_capped_at_64_and_keeps_the_newest(self):
        for i in range(70):
            s = self.agent("SubagentStart", f"agent-{i:02d}", now=T0 + i)
        self.assertEqual([a["id"] for a in s["agents"]], [f"agent-{i:02d}" for i in range(6, 70)])
        self.assertEqual((s["subagents"], s["subagent_ids"], s["subagent_started"]),
                         (64, [f"agent-{i:02d}" for i in range(6, 70)], [T0 + i for i in range(6, 70)]))
        self.assertLess(self.session_path().stat().st_size, 12000)       # short ids: about 9 KB
        # an agent that fell off the end is unknown: its stop changes nothing, and its tools do not bring it back
        before = self.session_path().read_bytes()
        self.agent("SubagentStop", "agent-00", now=T0 + 100)
        self.assertEqual(self.session_path().read_bytes(), before)
        s = self.tool("PreToolUse_Read_subagent", "agent-00", T0 + 101)
        self.assertEqual(len(s["agents"]), 64)
        s = self.agent("SubagentStop", "agent-69", now=T0 + 102)
        self.assertEqual(len(s["agents"]), 63)

    def test_a_full_set_with_long_details_still_fits_in_the_file_budget(self):
        for i in range(64):
            self.agent("SubagentStart", f"{i:02d}-" + "i" * 60, now=T0 + i, agent_type="t" * 100)
            self.tool("PreToolUse_Bash_subagent", f"{i:02d}-" + "i" * 60, T0 + 100 + i, tool_input={"command": "c" * 200})
        size = self.session_path().stat().st_size
        self.assertLess(size, 28000)             # every text at its cap: about 24 KB, and the status script reads 64 KB
        self.assertGreater(size, 20000)
        s = self.read()
        self.assertEqual((len(s["agents"]), len(s["agents"][0]["type"]), len(s["agents"][0]["detail"])), (64, 64, 80))


class Healing(AgentCase):
    def test_a_file_of_the_previous_hook_keeps_its_live_subagents(self):
        self.event("PreToolUse_Edit", now=T0)
        old = self.old_file(["a", "b"], [T0 + 1, T0 + 5])
        self.assertNotIn("agents", old)
        s = self.event("PostToolUse", now=T0 + 10)
        self.assertEqual(s["agents"], [rec("a", *THINK, since=T0 + 1, started=T0 + 1, type_=""),
                                       rec("b", *THINK, since=T0 + 5, started=T0 + 5, type_="")])
        self.assertEqual((s["subagents"], s["subagent_ids"], s["subagent_started"]), (2, ["a", "b"], [T0 + 1, T0 + 5]))

    def test_every_kind_of_event_heals_it(self):
        # (event, the agent_id it carries, the agents that are listed afterwards)
        rows = [("PreToolUse_Edit", None, "ab"), ("PostToolUse", None, "ab"), ("Stop", None, "ab"), ("Notification_idle_prompt", None, "ab"),
                ("UserPromptSubmit", None, "ab"), ("PermissionRequest", None, "ab"), ("StopFailure", None, "ab"),
                ("SessionStart_compact", None, "ab"), ("SubagentStart", "c", "abc"), ("SubagentStop", "a", "b"),
                ("PreToolUse_Read_subagent", "b", "ab")]
        for name, agent_id, listed in rows:
            with self.subTest(event=name):
                self.session_path().unlink(missing_ok=True)
                self.event("PreToolUse_Edit", now=T0)
                self.old_file(["a", "b"], [T0 + 1, T0 + 2])
                s = self.event(name, now=T0 + 10, **({"agent_id": agent_id} if agent_id else {}))
                self.assertEqual("".join(a["id"] for a in s["agents"]), listed)
                self.assertEqual(s["subagents"], len(listed))
                for a in s["agents"]:
                    self.assertEqual(set(a), RECORD_KEYS)

    def test_a_healed_agent_is_updated_by_its_next_event_and_stopped_as_usual(self):
        self.event("PreToolUse_Edit", now=T0)
        self.old_file(["a", "b"], [T0 + 1, T0 + 2])
        s = self.tool("PreToolUse_Bash_subagent", "a", T0 + 10)
        self.assertEqual(self.by_id(s)["a"], rec("a", *BASH, since=T0 + 10, started=T0 + 10))
        self.assertEqual((s["detail"], s["activity"]), ("Edit · sampler.py", "write"))      # the lead's own
        s = self.agent("SubagentStop", "b", now=T0 + 11)
        self.assertEqual((s["subagents"], [a["id"] for a in s["agents"]]), (1, ["a"]))

    def test_a_healed_file_with_a_pending_stop_still_finishes(self):
        self.event("UserPromptSubmit", now=T0)
        self.old_file(["a", "b"], [T0 + 1, T0 + 2], stop_pending=True, state="working", detail="waiting on 2 subagents")
        self.agent("SubagentStop", "a", now=T0 + 10)
        self.assertEqual(self.read()["state"], "working")
        s = self.agent("SubagentStop", "b", now=T0 + 20)
        self.assertEqual((s["state"], s["agents"], s["stop_pending"]), ("done", [], False))

    def test_a_healed_agent_expires_by_its_old_start_time(self):
        self.event("PreToolUse_Edit", now=T0)
        self.old_file(["a", "b"], [T0 + 1, T0 + 5000])
        s = self.event("PostToolUse", now=T0 + 7202)
        self.assertEqual([a["id"] for a in s["agents"]], ["b"])

    def test_the_old_arrays_in_the_worst_shapes(self):
        self.event("PreToolUse_Edit", now=T0)
        for ids, started in ((["a", "b", "c"], [T0]), (["a", "b"], "text"), (["a"], [None]), (["a", 7, None, "", "d"], [T0] * 5),
                             (["a"], [9_999_999_999]), ("text", [T0]), (None, None)):
            with self.subTest(ids=ids, started=started):
                self.old_file(ids if isinstance(ids, list) else [], [], subagent_ids=ids, subagent_started=started, subagents=1)
                s = self.event("PostToolUse", now=T0 + 10)
                for a in s["agents"]:
                    self.assertEqual(set(a), RECORD_KEYS)
                    self.assertLessEqual(a["started"], T0 + 10)
                    self.assertTrue(a["id"])
                self.assertEqual(s["subagent_ids"], [a["id"] for a in s["agents"]])
                self.assertEqual(len(s["subagent_started"]), len(s["agents"]))

    def test_agents_that_is_not_a_list_is_taken_for_missing(self):
        self.event("PreToolUse_Edit", now=T0)
        for bad in ("text", 7, {"a": {"id": "a"}}, None, True):
            with self.subTest(agents=bad):
                doc = self.read()
                doc.update(agents=bad, subagents=2, subagent_ids=["a", "b"], subagent_started=[T0 + 1, T0 + 2])
                self.session_path().write_text(json.dumps(doc))
                s = self.event("PostToolUse", now=T0 + 10)
                self.assertEqual([a["id"] for a in s["agents"]], ["a", "b"])
                self.assertEqual(s["subagents"], 2)

    def test_damaged_records_are_skipped_or_repaired(self):
        self.event("PreToolUse_Edit", now=T0)
        doc = self.read()
        doc["agents"] = [None, 7, "x", [], {}, {"id": ""}, {"id": 5}, {"id": ["a"]},
                         {"id": "ok", "type": ["x"], "activity": "dance", "detail": 5, "since": "x", "started": 9_999_999_999,
                          "future": {"a": 1}},
                         {"id": "fine", "type": "Explore", "activity": "read", "detail": "Read · a.py", "since": T0 + 3, "started": T0 + 4}]
        doc["subagents"] = 2
        self.session_path().write_text(json.dumps(doc))
        s = self.event("PostToolUse", now=T0 + 10)
        self.assertEqual(s["agents"], [rec("ok", *THINK[:1], detail="", since=T0 + 10, started=T0 + 10, type_=""),
                                       rec("fine", "read", "Read · a.py", since=T0 + 3, started=T0 + 4, type_="Explore")])
        self.assertEqual(s["subagents"], 2)

    def test_the_arrays_are_not_trusted_over_the_records(self):
        self.start("a")
        doc = self.read()
        doc.update(subagent_ids=["a", "stray"], subagent_started=[T0, T0], subagents=2)
        self.session_path().write_text(json.dumps(doc))
        s = self.event("PostToolUse", now=T0 + 10)
        self.assertEqual((s["subagent_ids"], [a["id"] for a in s["agents"]]), (["a"], ["a"]))

    def test_unknown_keys_do_not_break_it(self):
        self.start("a")
        doc = self.read()
        doc["something_new"] = {"x": 1}
        doc["agents"][0]["something_new"] = [1, 2]
        self.session_path().write_text(json.dumps(doc))
        s = self.tool("PreToolUse_Read_subagent", "a", T0 + 10)
        self.assertNotIn("something_new", s)
        self.assertEqual(self.by_id(s)["a"], rec("a", *READ, since=T0 + 10, started=T0 + 10))
        # an event with keys nobody knows, and an agent_type of some other kind
        self.run_hook({**fixture("PreToolUse_Read_subagent"), "agent_id": "a", "future": {"x": 1}, "agent_type": {"nested": True}}, now=T0 + 11)
        self.assertEqual(self.by_id()["a"], rec("a", *READ, since=T0 + 10, started=T0 + 11))

    def test_a_rollback_to_the_previous_hook_loses_nothing(self):
        # the previous hook reads subagent_ids and subagent_started: they are written beside the records
        self.start("a", "b")
        s = self.tool("PreToolUse_Read_subagent", "a", T0 + 10)
        self.assertEqual((s["subagent_ids"], s["subagent_started"], s["subagents"]), (["a", "b"], [T0 + 10, T0 + 2], 2))


class HostileText(AgentCase):
    HOSTILE = [
        "line one\nline two",
        "carriage\r\nreturn\ttab",
        "a b c",
        "bell\x07 esc\x1b[31m del\x7f end",
        "<b>bold</b> & <script>alert(1)</script>",
        "é" * 3000,
        "nul\u0000byte",
        "  leading and trailing  ",
        "\n\n\n",
        "'; DROP TABLE agents; --",
        "$(touch /tmp/clawd-pwned) `id`",
    ]

    def assert_one_line(self, text, limit):
        self.assertIsInstance(text, str)
        self.assertLessEqual(len(text), limit)
        self.assertNotRegex(text, r"[\x00-\x1f\x7f-\x9f  ]")
        self.assertEqual(text, text.strip())

    def whole_file(self):
        text = self.session_path().read_text(encoding="utf-8")
        self.assertEqual(text.count("\n"), 1)
        self.assertTrue(text.endswith("\n"))
        return json.loads(text)

    def test_hostile_agent_types(self):
        for i, hostile in enumerate(self.HOSTILE):
            with self.subTest(i=i):
                self.session_path().unlink(missing_ok=True)
                self.agent("SubagentStart", "a", now=T0, agent_type=hostile)
                s = self.whole_file()
                self.assert_one_line(s["agents"][0]["type"], 64)
                self.assertEqual(s["agents"][0]["activity"], "brief")

    def test_hostile_agent_ids_are_cut_and_still_stop(self):
        for i, hostile in enumerate(self.HOSTILE):
            with self.subTest(i=i):
                self.session_path().unlink(missing_ok=True)
                self.agent("SubagentStart", hostile, now=T0)
                s = self.whole_file()
                self.assertEqual((s["subagents"], len(s["agents"])), (1, 1))
                self.assertLessEqual(len(s["agents"][0]["id"]), 64)
                self.tool("PreToolUse_Read_subagent", hostile, T0 + 1)
                self.assertEqual(self.whole_file()["agents"][0]["activity"], "read")
                self.assertEqual(self.agent("SubagentStop", hostile, now=T0 + 2)["agents"], [])

    def test_hostile_tool_input_in_an_agents_detail(self):
        self.start("a")
        for i, hostile in enumerate(self.HOSTILE):
            for key in ("command", "file_path", "pattern", "query", "url", "description"):
                with self.subTest(i=i, key=key):
                    self.tool("PreToolUse_Bash_subagent", "a", T0 + 10, tool_input={key: hostile})
                    a = self.whole_file()["agents"][0]
                    self.assert_one_line(a["detail"], 80)
                    self.assertEqual(a["activity"], "bash")
                    lead = self.read()
                    self.assertEqual(lead["detail"], "Edit · sampler.py")

    def test_hostile_tool_names(self):
        self.start("a")
        for i, hostile in enumerate(self.HOSTILE):
            with self.subTest(i=i):
                self.tool("PreToolUse_Bash_subagent", "a", T0 + 10, tool_name=hostile)
                a = self.whole_file()["agents"][0]
                self.assert_one_line(a["detail"], 80)
                self.assertIn(a["activity"], ACTIVITIES)

    def test_hostile_questions_in_an_agents_record(self):
        self.start("a")
        for i, hostile in enumerate(self.HOSTILE):
            with self.subTest(i=i):
                s = self.event("PermissionRequest_Write_subagent", now=T0 + 10, agent_id="a", tool_input={"command": hostile})
                self.assert_one_line(s["agents"][0]["detail"], 80)
                self.assert_one_line(s["detail"], 80)
                self.event("PostToolUse_Read_subagent", now=T0 + 11, agent_id="a")

    def test_values_of_the_wrong_kind(self):
        self.start("a")
        for bad in (None, 7, 1.5, True, [], ["x"], {}, {"a": 1}):
            with self.subTest(value=bad):
                self.run_hook({**fixture("PreToolUse_Read_subagent"), "agent_id": "a", "tool_name": bad, "tool_input": bad,
                               "agent_type": bad}, now=T0 + 10)
                a = self.whole_file()["agents"][0]
                self.assertEqual(set(a), RECORD_KEYS)
                self.assertIn(a["activity"], ACTIVITIES)
                self.assertTrue(a["detail"])

    def test_an_agent_type_that_looks_like_markup_is_stored_as_text(self):
        s = self.agent("SubagentStart", "a", now=T0, agent_type="<b>x</b>")
        self.assertEqual(s["agents"][0]["type"], "<b>x</b>")      # the widget shows plain text; nothing here parses it


class Concurrency(AgentCase):
    def test_thirty_overlapping_events_for_six_agents_leave_whole_consistent_records(self):
        ids = [f"agent-{i}" for i in range(6)]
        starts = [fixture("SubagentStart", agent_id=name) for name in ids]
        for _ in range(3):
            self.session_path().unlink(missing_ok=True)
            self.start()
            self.run_together(starts)
            events = []
            for i in range(30):
                name = ("PreToolUse_Read_subagent", "PostToolUse_Read_subagent", "PreToolUse_Bash_subagent",
                        "PostToolUse_Bash_subagent", "PostToolUse_Read_subagent")[i % 5]
                events.append(fixture(name, agent_id=ids[i % 6]))
            self.run_together(events)
            text = self.session_path().read_text()
            self.assertEqual(text.count("\n"), 1)
            s = json.loads(text)
            self.assertEqual(set(s), KEYS)
            self.assertEqual(sorted(a["id"] for a in s["agents"]), ids)        # six records, one each
            self.assertEqual((s["subagents"], sorted(s["subagent_ids"])), (6, ids))
            allowed = {("read", "Read · note1.txt"), ("bash", "Bash · echo hi"), THINK}
            for a in s["agents"]:
                self.assertEqual(set(a), RECORD_KEYS)
                self.assertIn((a["activity"], a["detail"]), allowed)
                self.assertGreaterEqual(a["started"], T0)
            self.assertEqual(s["detail"], "Edit · sampler.py")            # the lead's own, whatever order they ran in
            self.assertEqual(sorted(p.name for p in self.sessions.iterdir()), [f".{SID}.lock", f"{SID}.json"])

    def test_overlapping_starts_stops_and_tools_agree_with_the_count(self):
        events = []
        for i in range(6):
            events += [fixture("SubagentStart", agent_id=f"agent-{i}"), fixture("PreToolUse_Read_subagent", agent_id=f"agent-{i}")]
        for _ in range(3):
            self.session_path().unlink(missing_ok=True)
            self.start()
            self.run_together(events)
            s = self.read()
            # a tool event that ran before its agent's start is an unlisted agent's and leaves no record; either way
            # the list and the count agree
            self.assertEqual(s["subagents"], len(s["agents"]))
            self.assertEqual(s["subagent_ids"], [a["id"] for a in s["agents"]])
            self.run_together([fixture("SubagentStop", agent_id=f"agent-{i}") for i in range(6)])
            s = self.read()
            self.assertEqual((s["agents"], s["subagents"]), ([], 0))


class OneJq(AgentCase):
    """Bash and exactly one jq per invocation, whatever the event and however many agents are listed."""

    def jq_log(self):
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir(exist_ok=True)
        log = self.tmp / "jq.log"
        wrapper = bin_dir / "jq"
        wrapper.write_text(f'#!/bin/bash\necho run >> "{log}"\nexec "{shutil.which("jq")}" "$@"\n')
        wrapper.chmod(0o755)
        return log, f"{bin_dir}:{os.environ['PATH']}"

    def test_one_jq_run_per_event_with_20_agents(self):
        self.start(*[f"agent-{i}" for i in range(20)])
        log, path = self.jq_log()
        names = ["PreToolUse_Read_subagent", "PostToolUse_Read_subagent", "PreToolUse_Bash_subagent", "PermissionRequest_Write_subagent",
                 "PostToolUse_Bash_subagent", "SubagentStart", "SubagentStop", "PreToolUse_Edit", "PostToolUse", "Stop",
                 "Notification_idle_prompt", "UserPromptSubmit", "PermissionRequest", "StopFailure", "SessionStart_compact"]
        for i, name in enumerate(names):
            self.run_hook(fixture(name, agent_id=f"agent-{i}") if name.endswith("subagent") or name.startswith("Subagent")
                          else fixture(name), now=T0 + 10 + i, PATH=path)
        self.assertEqual(len(log.read_text().splitlines()), len(names))
        self.assertEqual(set(self.read()), KEYS)

    def test_nothing_is_printed_by_any_event_with_agents_listed(self):
        self.start("a", "b")
        for name in ("PreToolUse_Read_subagent", "PermissionRequest_Write_subagent", "SubagentStop", "SubagentStart"):
            done = self.run_raw(json.dumps(fixture(name, agent_id="a")), now=T0 + 10)
            self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""))


class PreviousHook(AgentCase):
    """The hook of before the records (a frozen copy) and this one take turns on one session file. Each reads what the other
    wrote, so a hook that is put back, or an upgrade in the middle of a session, loses no subagent."""

    def step(self, hook, name, now, **top):
        done = subprocess.run([str(hook)], input=json.dumps(fixture(name, **top)).encode(), capture_output=True, env=self.env(now))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""))
        return self.read()

    def test_the_frozen_hook_is_the_previous_one(self):
        self.assertTrue(os.access(PREVIOUS_HOOK, os.X_OK))
        s = self.step(PREVIOUS_HOOK, "SubagentStart", T0, agent_id="a")
        self.assertNotIn("agents", s)                                       # it knows no records
        self.assertEqual((s["subagent_ids"], s["subagent_started"]), (["a"], [T0]))

    def test_the_previous_hook_reads_what_this_one_wrote(self):
        old, new = PREVIOUS_HOOK, HOOK
        self.step(new, "UserPromptSubmit", T0)
        self.step(new, "SubagentStart", T0 + 1, agent_id="a", agent_type="Explore")
        s = self.step(new, "SubagentStart", T0 + 2, agent_id="b")
        self.assertEqual([a["id"] for a in s["agents"]], ["a", "b"])
        # a tool event of a (it renews a), the stop of b, the lead's Stop (pending): all by the previous hook
        s = self.step(old, "PreToolUse_Read_subagent", T0 + 10, agent_id="a")
        self.assertEqual((s["subagents"], s["subagent_ids"], s["subagent_started"]), (2, ["a", "b"], [T0 + 10, T0 + 2]))
        s = self.step(old, "SubagentStop", T0 + 11, agent_id="b")
        self.assertEqual((s["subagents"], s["subagent_ids"]), (1, ["a"]))
        s = self.step(old, "Stop", T0 + 12)
        self.assertEqual((s["state"], s["detail"], s["stop_pending"], s["subagents"]), ("working", "waiting on 1 subagent", True, 1))
        # this hook takes the file back: a is still there, as a record, and its stop finishes the turn
        s = self.step(new, "PostToolUse_Read_subagent", T0 + 13, agent_id="a")
        self.assertEqual((s["subagents"], s["subagent_ids"], s["stop_pending"]), (1, ["a"], True))
        self.assertEqual(s["agents"], [rec("a", *THINK, since=T0 + 10, started=T0 + 13, type_="general-purpose")])
        s = self.step(new, "SubagentStop", T0 + 14, agent_id="a")
        self.assertEqual((s["state"], s["detail"], s["subagents"], s["agents"], s["stop_pending"]),
                         ("done", "Finished · 0 m 14 s", 0, [], False))

    def test_this_hook_reads_what_the_previous_one_wrote(self):
        old, new = PREVIOUS_HOOK, HOOK
        self.step(old, "UserPromptSubmit", T0)
        self.step(old, "SubagentStart", T0 + 1, agent_id="a")
        s = self.step(old, "SubagentStart", T0 + 2, agent_id="b")
        self.assertEqual((s["subagent_ids"], "agents" in s), (["a", "b"], False))
        # a tool event of a: the file is healed, a's record says what a does, b is thinking since its start
        s = self.step(new, "PreToolUse_Bash_subagent", T0 + 10, agent_id="a")
        self.assertEqual(s["agents"], [rec("a", *BASH, since=T0 + 10, started=T0 + 10),
                                       rec("b", *THINK, since=T0 + 2, started=T0 + 2, type_="")])
        self.assertEqual((s["subagents"], s["activity"], s["detail"]), (2, "think", "Thinking"))       # the lead's own
        s = self.step(new, "SubagentStop", T0 + 11, agent_id="b")
        self.assertEqual((s["subagents"], [a["id"] for a in s["agents"]]), (1, ["a"]))
        s = self.step(new, "Stop", T0 + 12)
        self.assertEqual((s["state"], s["detail"], s["stop_pending"]), ("working", "waiting on 1 subagent", True))
        # and back to the previous hook for the last stop
        s = self.step(old, "SubagentStop", T0 + 13, agent_id="a")
        self.assertEqual((s["state"], s["detail"], s["subagents"], s["subagent_ids"], s["stop_pending"]),
                         ("done", "Finished · 0 m 13 s", 0, [], False))

    def test_the_usage_record_is_tolerated_by_the_previous_hook_and_comes_back(self):
        old, new = PREVIOUS_HOOK, HOOK
        s = self.step(new, "PreToolUse_Edit", T0)
        self.assertEqual(s["usage"]["model"], "example-model-large")
        # the previous hook knows no `usage`: it does its work as ever and the key is not in what it writes
        s = self.step(old, "PostToolUse", T0 + 1)
        self.assertNotIn("usage", s)
        self.assertEqual((s["state"], s["detail"]), ("working", "Thinking"))
        # this hook takes the file back: the path is in every payload, the model and the window come with the next tool event
        s = self.step(new, "UserPromptSubmit", T0 + 2)
        self.assertEqual(set(s["usage"]), {"transcript", "model", "context_limit"})
        self.assertIsNotNone(s["usage"]["transcript"])
        self.assertEqual((s["usage"]["model"], s["usage"]["context_limit"]), (None, None))
        s = self.step(new, "PreToolUse_Edit", T0 + 3)
        self.assertEqual((s["usage"]["model"], s["usage"]["context_limit"]), ("example-model-large", 1000000))

    def test_a_pending_stop_survives_changes_of_hook_in_the_middle(self):
        order = [PREVIOUS_HOOK, HOOK, PREVIOUS_HOOK, HOOK]
        self.step(order[0], "UserPromptSubmit", T0)
        for i, name in enumerate("abc"):
            self.step(order[i % 2], "SubagentStart", T0 + 1 + i, agent_id=name)
        self.step(order[2], "Stop", T0 + 10)
        for i, name in enumerate("abc"):
            s = self.step(order[(i + 1) % 4], "SubagentStop", T0 + 11 + i, agent_id=name)
            self.assertEqual(s["subagents"], 2 - i)
            self.assertEqual(s["state"], "working" if i < 2 else "done")
        self.assertEqual((s["subagent_ids"], s["stop_pending"]), ([], False))


class Garbage(AgentCase):
    def test_garbage_stdin_leaves_the_records_and_the_history_alone(self):
        self.start("a", "b")
        self.tool("PreToolUse_Read_subagent", "a", T0 + 5)
        history = (self.state / "history" / f"{SID}.jsonl").read_bytes()
        before = self.session_path().read_bytes()
        cut_off = json.dumps(fixture("PreToolUse_Read_subagent"))[:-30]
        for bad in ("", "{", "[]", "null", '"text"', "{}", '{"session_id": "x"', cut_off, b"\xff\xfe\x00",
                    json.dumps({**fixture("PreToolUse_Read_subagent"), "session_id": "someone-else"})[:50]):
            with self.subTest(stdin=bad[:30]):
                done = self.run_raw(bad, now=T0 + 6)
                self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""))
                self.assertEqual(self.session_path().read_bytes(), before)
                self.assertEqual((self.state / "history" / f"{SID}.jsonl").read_bytes(), history)

    def test_a_payload_whose_session_id_does_not_match_changes_nothing(self):
        self.start("a")
        before = self.session_path().read_bytes()
        payload = json.dumps({"x": "y" * 10, **fixture("PreToolUse_Read_subagent")})
        mismatched = payload.replace(SID, "22222222-2222-4333-8444-555555555555", 1)
        self.run_raw(mismatched, now=T0 + 6)
        self.assertEqual(self.session_path().read_bytes(), before)


class History(AgentCase):
    def lines(self):
        path = self.state / "history" / f"{SID}.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def test_agent_activity_is_not_logged(self):
        self.start("a", "b")
        before = self.lines()
        self.tool("PreToolUse_Read_subagent", "a", T0 + 10)
        self.tool("PostToolUse_Read_subagent", "a", T0 + 11)
        self.tool("PreToolUse_Bash_subagent", "b", T0 + 12)
        self.agent("SubagentStart", "c", now=T0 + 13)
        self.agent("SubagentStop", "c", now=T0 + 14)
        self.assertEqual(self.lines(), before)
        for line in before:
            self.assertEqual(set(line) - {"prev_detail"}, {"t", "state", "activity", "detail", "project", "account"})

    def test_a_change_of_state_is_logged_as_ever(self):
        self.start("a")
        self.event("PermissionRequest_Write_subagent", now=T0 + 10, agent_id="a")
        self.tool("PostToolUse_Read_subagent", "a", T0 + 12)
        lines = self.lines()
        self.assertEqual([line["state"] for line in lines], ["working", "waiting", "working"])
        self.assertEqual((lines[1]["detail"], lines[1]["prev_detail"]), (ASK, "Edit · sampler.py"))
        self.assertEqual((lines[2]["detail"], lines[2]["prev_detail"]), ("Thinking", ASK))

    def test_the_last_thing_a_working_stretch_did_is_the_leads_own(self):
        self.start("a")
        self.tool("PreToolUse_Bash_subagent", "a", T0 + 10)
        self.event("Stop", now=T0 + 20)
        self.agent("SubagentStop", "a", now=T0 + 21)
        done = [line for line in self.lines() if line["state"] == "done"]
        self.assertEqual(done[0]["prev_detail"], "waiting on 1 subagent")


if __name__ == "__main__":
    unittest.main()
