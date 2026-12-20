"""Tests for what bin/clawd-status makes of the hook's records of subagents (the `agents` of a session file): the `agents`
list of each session in `clawd-status sessions`, the meeting-room rule of `station`, and the overlay rules (approved,
interrupted, stale) now that a subagent's tool events no longer overwrite the lead's activity and detail.

Every run uses temp state, config and home folders and a clean environment, like the other status tests.
"""
import json
import os
import shutil
import subprocess
import unittest

from tests import test_status as ts
from tests.test_hook import HOOK, fixture
from tests.test_status import SID, T0, StatusCase, sid

AGENT_KEYS = {"id", "type", "activity", "detail", "waiting", "since"}


def rec(agent_id, activity="think", detail="Thinking", since=T0 - 30, type_="general-purpose", started=None, **over):
    """A record as the hook writes it."""
    doc = {"id": agent_id, "type": type_, "activity": activity, "detail": detail, "since": since,
           "started": since if started is None else started}
    doc.update(over)
    return doc


def out(agent_id, activity="think", detail="Thinking", since=T0 - 30, type_="general-purpose", waiting=False):
    """The same agent as `clawd-status sessions` reports it."""
    return {"id": agent_id, "type": type_, "activity": activity, "detail": detail, "waiting": waiting, "since": since}


class Mapping(StatusCase):
    def agents(self, records, **over):
        self.write_session(agents=records, **over)
        return self.doc("sessions")["sessions"][0]["agents"]

    def test_a_record_becomes_the_agent_the_widget_gets(self):
        got = self.agents([rec("a", "brief", "Briefing", since=T0 - 5, type_="Explore", started=T0 - 3),
                           rec("b", "read", "Read · note1.txt", since=T0 - 20)])
        self.assertEqual(got, [out("a", "brief", "Briefing", T0 - 5, "Explore"), out("b", "read", "Read · note1.txt", T0 - 20)])
        for agent in got:
            self.assertEqual(set(agent), AGENT_KEYS)

    def test_the_agents_come_with_the_rest_of_the_session_and_the_count_is_the_files(self):
        written = self.write_session(subagents=3, subagent_ids=["a"], subagent_started=[T0 - 30], agents=[rec("a")])
        got = self.doc("sessions")["sessions"][0]
        self.assertEqual(got["subagents"], 3)                    # counted ones that have no record are still counted
        self.assertEqual(got["subagent_ids"], written["subagent_ids"])
        self.assertEqual(got["agents"], [out("a")])

    def test_a_session_without_records_has_none(self):
        self.write_session(subagents=2)                          # a file of the previous hook: ids and times, no records
        got = self.doc("sessions")["sessions"][0]
        self.assertEqual((got["agents"], got["subagents"]), ([], 2))

    def test_a_list_that_is_not_a_list_is_none(self):
        for bad in (None, "text", 7, {"a": rec("a")}, True, 1.5):
            with self.subTest(agents=bad):
                self.assertEqual(self.agents(bad), [])

    def test_records_in_start_order_and_at_most_64(self):
        got = self.agents([rec(f"agent-{i:02d}", since=T0 - 100 + i) for i in range(70)])
        self.assertEqual([a["id"] for a in got], [f"agent-{i:02d}" for i in range(6, 70)])    # the newest 64, still in order
        self.assertEqual(len(self.agents([rec(f"agent-{i}") for i in range(64)])), 64)
        self.assertEqual([a["id"] for a in self.agents([rec("z"), rec("a"), rec("m")])], ["z", "a", "m"])   # not sorted

    def test_an_activity_that_is_not_one_of_the_six_is_think(self):
        for activity in ("brief", "think", "read", "write", "bash", "web"):
            self.assertEqual(self.agents([rec("a", activity)])[0]["activity"], activity)
        for bad in ("none", "meeting", "BRIEF", "", "dance", 7, None, ["brief"], {"a": 1}, True):
            with self.subTest(activity=bad):
                self.assertEqual(self.agents([rec("a", bad)])[0]["activity"], "think")
        got = self.agents([{"id": "a"}])                          # a record that lacks the field
        self.assertEqual(got[0]["activity"], "think")

    HOSTILE = ["line one\nline two", "a\r\nb\tc", "a b c", "bell\x07 esc\x1b[31m del\x7f end", "nul\u0000byte",
               "\u0085next​line﻿mark", "  padded  ", "\n\n", "é" * 3000]

    def assert_plain(self, text, limit):
        self.assertIsInstance(text, str)
        self.assertLessEqual(len(text), limit)
        self.assertNotRegex(text, r"[\x00-\x1f\x7f-\x9f  ​﻿]")
        self.assertEqual(text, text.strip())

    def test_strings_are_cleaned_to_one_line_and_capped(self):
        for i, hostile in enumerate(self.HOSTILE):
            with self.subTest(i=i):
                got = self.agents([rec("id-" + hostile, "bash", hostile, type_=hostile)])
                self.assertEqual(len(got), 1)
                self.assert_plain(got[0]["id"], 64)
                self.assert_plain(got[0]["type"], 64)
                self.assert_plain(got[0]["detail"], 80)

    def test_the_cleaning_keeps_what_is_text(self):
        got = self.agents([rec("a", "bash", "<b>Bash</b> · a  &  b", type_="  Explore  ")])
        self.assertEqual((got[0]["detail"], got[0]["type"]), ("<b>Bash</b> · a & b", "Explore"))
        long = "x" * 300
        got = self.agents([rec("a", "bash", long, type_=long)])
        self.assertEqual((got[0]["detail"], got[0]["type"]), ("x" * 79 + "…", "x" * 63 + "…"))
        self.assertEqual(self.agents([rec("a", "bash", "y" * 80)])[0]["detail"], "y" * 80)       # exactly 80 is kept

    def test_fields_of_the_wrong_kind_are_empty_text(self):
        for bad in (None, 7, ["x"], {"a": 1}, True):
            with self.subTest(value=bad):
                got = self.agents([rec("a", type_=bad, detail=bad)])
                self.assertEqual((got[0]["type"], got[0]["detail"]), ("", ""))

    def test_a_record_without_a_usable_id_is_left_out(self):
        got = self.agents([None, 7, "x", [], {}, {"id": ""}, {"id": 5}, {"id": ["a"]}, {"id": None}, {"id": " \n  "}, rec("ok")])
        self.assertEqual([a["id"] for a in got], ["ok"])

    def test_since_is_a_whole_number_of_seconds(self):
        rows = [(T0 - 7, T0 - 7), (T0 - 7.9, T0 - 8), (0, 0), ("x", T0 - 9), (None, T0 - 9), (-5, T0 - 9), (1e30, T0 - 9), (True, T0 - 9)]
        for since, want in rows:
            with self.subTest(since=since):
                self.assertEqual(self.agents([rec("a", since=since, started=T0 - 9)])[0]["since"], want)
        # neither a since nor a started: the time of the poll
        self.assertEqual(self.agents([{"id": "a", "activity": "read"}])[0]["since"], T0)

    def test_waiting_is_the_agent_whose_question_is_open(self):
        rows = [
            ("waiting", "b", [False, True, False]),
            ("waiting", "", [False, False, False]),     # the lead asked
            ("waiting", None, [False, False, False]),   # a file with no word on who asked
            ("waiting", "stranger", [False, False, False]),
            ("waiting", 7, [False, False, False]),
            ("working", "b", [False, False, False]),    # a question that is over
            ("done", "b", [False, False, False]),
            ("error", "b", [False, False, False]),
        ]
        for state, asker, want in rows:
            with self.subTest(state=state, waiting_agent=asker):
                got = self.agents([rec("a"), rec("b"), rec("c")], state=state, waiting_agent=asker)
                self.assertEqual([a["waiting"] for a in got], want)

    def test_waiting_only_for_the_exact_id(self):
        got = self.agents([rec("a"), rec("ab"), rec("A")], state="waiting", waiting_agent="a")
        self.assertEqual([a["waiting"] for a in got], [True, False, False])

    def test_an_id_that_is_cleaned_still_matches_the_question_by_its_own_text(self):
        # the hook wrote the id as it came; `waiting_agent` is that text, and the id shown is the cleaned one
        got = self.agents([rec("x\ny")], state="waiting", waiting_agent="x\ny")
        self.assertEqual((got[0]["id"], got[0]["waiting"]), ("x y", True))

    def test_a_session_that_is_idle_still_reports_its_agents(self):
        self.write_session(state="done", activity="none", since=T0 - 5000, agents=[rec("a", "read", "Read · x")])
        got = self.doc("sessions")["sessions"][0]
        self.assertEqual((got["state"], got["agents"]), ("idle", [out("a", "read", "Read · x")]))

    def test_every_session_has_its_own_agents(self):
        self.write_session(sid(1), agents=[rec("a")])
        self.write_session(sid(2), agents=[rec("b"), rec("c")])
        self.write_session(sid(3))
        by = {s["session_id"]: [a["id"] for a in s["agents"]] for s in self.doc("sessions")["sessions"]}
        self.assertEqual(by, {sid(1): ["a"], sid(2): ["b", "c"], sid(3): []})

    def test_a_damaged_record_costs_only_itself(self):
        self.write_session(sid(1), agents=[{"id": "a", "since": {"x": 1}, "detail": {"y": 2}}, rec("b")])
        self.write_session(sid(2), agents="garbage")
        doc = self.doc("sessions")
        self.assertEqual(len(doc["sessions"]), 2)
        self.assertEqual([a["id"] for s in doc["sessions"] for a in s["agents"]], ["a", "b"])

    def test_the_status_script_reads_a_file_of_64_long_records_whole(self):
        records = [rec(f"{i:02d}-" + "i" * 60, "bash", "Bash · " + "c" * 70, type_="t" * 64) for i in range(64)]
        self.write_session(agents=records, subagents=64)
        self.assertGreater((self.sessions / f"{SID}.json").stat().st_size, 15000)
        got = self.doc("sessions")["sessions"][0]["agents"]
        self.assertEqual(len(got), 64)
        self.assertEqual(got[63]["id"], records[63]["id"])


class Station(StatusCase):
    def station(self, state="working", activity="read", agents=(), **over):
        self.write_session(state=state, activity=activity, agents=list(agents), since=over.pop("since", T0 - 5), **over)
        return self.doc("sessions")["sessions"][0]["station"]

    def test_the_meeting_room_only_while_an_agent_is_being_briefed(self):
        rows = [
            ("working", "read", [rec("a", "brief")], "meeting"),
            ("working", "none", [rec("a", "brief")], "meeting"),
            ("working", "think", [rec("a", "brief"), rec("b", "bash")], "meeting"),
            ("working", "write", [rec("a", "read"), rec("b", "brief"), rec("c", "web")], "meeting"),
            ("working", "think", [rec("a", "brief")] * 3, "meeting"),
            # the briefing is over: the lead stands where its own activity says
            ("working", "read", [rec("a", "read")], "read"),
            ("working", "write", [rec("a", "bash"), rec("b", "web")], "write"),
            ("working", "bash", [rec("a", "think")], "bash"),
            ("working", "web", [rec("a", "write")], "web"),
            ("working", "think", [rec("a", "bash")], "think"),
            ("working", "none", [rec("a", "bash")], "think"),
            ("working", "dance", [rec("a", "bash")], "think"),
            # a record's own word has to be `brief`
            ("working", "read", [rec("a", "BRIEF")], "read"),
            ("working", "read", [rec("a", "briefing")], "read"),
            ("working", "read", [rec("a", ["brief"])], "read"),
            ("working", "read", [rec("a", None)], "read"),
            # no records
            ("working", "bash", [], "bash"),
            # only a working session is in the meeting room
            ("waiting", "none", [rec("a", "brief")], "waiting"),
            ("done", "none", [rec("a", "brief")], "done"),
            ("error", "none", [rec("a", "brief")], "error"),
            ("ready", "none", [rec("a", "brief")], "ready"),
        ]
        for state, activity, agents, want in rows:
            with self.subTest(state=state, activity=activity, activities=[a["activity"] for a in agents]):
                self.assertEqual(self.station(state, activity, agents), want)

    def test_an_idle_session_is_idle_not_in_the_meeting_room(self):
        self.assertEqual(self.station("done", "none", [rec("a", "brief")], since=T0 - 5000), "idle")

    def test_the_count_alone_does_not_make_a_meeting(self):
        self.assertEqual(self.station("working", "bash", [], subagents=4), "bash")
        self.assertEqual(self.station("working", "read", [rec("a", "read")], subagents=4), "read")

    def test_the_sort_order_and_the_summary_do_not_depend_on_the_station(self):
        self.write_session(sid(1), state="working", activity="read", agents=[rec("a", "brief")], since=T0 - 50)
        self.write_session(sid(2), state="working", activity="read", agents=[], since=T0 - 90)
        doc = self.doc("sessions")
        self.assertEqual([s["session_id"] for s in doc["sessions"]], [sid(2), sid(1)])
        self.assertEqual([s["station"] for s in doc["sessions"]], ["read", "meeting"])


class WithTheHook(StatusCase):
    """What the hook writes, read by the script: the lead's detail, the agents, and who waits."""

    def hook(self, name, now=T0, **top):
        env = {"PATH": os.environ["PATH"], "HOME": str(self.home), "CLAWD_STATE_DIR": str(self.state),
               "CLAWD_CONFIG_DIR": str(self.config), "CLAWD_NOW": str(now), "LC_ALL": "C.UTF-8"}
        done = subprocess.run([str(HOOK)], input=json.dumps(fixture(name, **top)).encode(), capture_output=True, env=env)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""))

    def session(self, now=T0 + 100):
        return self.doc("sessions", now=now)["sessions"][0]

    def test_a_subagent_at_work(self):
        self.hook("UserPromptSubmit", T0)
        self.hook("PreToolUse_Edit", T0 + 1)
        self.hook("SubagentStart", T0 + 2, agent_id="a")
        self.hook("SubagentStart", T0 + 3, agent_id="b", agent_type="Explore")
        got = self.session(T0 + 4)
        self.assertEqual((got["state"], got["station"], got["detail"]), ("working", "meeting", "Edit · sampler.py"))
        self.assertEqual(got["agents"], [out("a", "brief", "Briefing", T0 + 2), out("b", "brief", "Briefing", T0 + 3, "Explore")])
        self.hook("PreToolUse_Bash_subagent", T0 + 5, agent_id="a")
        self.hook("PreToolUse_Read_subagent", T0 + 6, agent_id="b")
        got = self.session(T0 + 7)
        # nobody is being briefed any more: the lead is where its own activity puts it, and its detail is its own
        self.assertEqual((got["state"], got["station"], got["activity"], got["detail"]), ("working", "write", "write", "Edit · sampler.py"))
        self.assertEqual([(a["activity"], a["detail"], a["since"]) for a in got["agents"]],
                         [("bash", "Bash · echo hi", T0 + 5), ("read", "Read · note1.txt", T0 + 6)])
        self.hook("SubagentStart", T0 + 8, agent_id="c")
        self.assertEqual(self.session(T0 + 9)["station"], "meeting")

    def test_a_subagents_question(self):
        self.hook("UserPromptSubmit", T0)
        self.hook("SubagentStart", T0 + 1, agent_id="a")
        self.hook("SubagentStart", T0 + 2, agent_id="b")
        self.hook("PermissionRequest_Write_subagent", T0 + 10, agent_id="b")
        got = self.session(T0 + 11)
        self.assertEqual((got["state"], got["station"], got["detail"]), ("waiting", "waiting", "Wants to use Write: out.txt"))
        self.assertEqual([(a["id"], a["waiting"], a["activity"]) for a in got["agents"]], [("a", False, "brief"), ("b", True, "write")])
        self.assertEqual(self.doc("sessions", now=T0 + 11)["waiting"], 1)


class Overlay(StatusCase):
    """The process tree's corrections, now that the lead's detail is the lead's own whatever its subagents run."""

    def setUp(self):
        super().setUp()
        self.proc = ts.FakeProc(self.tmp / "proc")
        self.claude_start = ts.tick(T0 - 100_000)
        self.proc.add(ts.SPID, self.claude_start, parent=None, comm="claude")
        self.proc.add(ts.MCP_PID, ts.tick(T0 - 99_990), parent=ts.SPID, comm="node-MainThread", args=["node", "/opt/mcp/server.js"])

    def put(self, mtime=None, **over):
        doc = self.write_session(SID, pid=ts.SPID, pid_start=str(self.claude_start), **over)
        if mtime is not None:
            os.utime(self.sessions / f"{SID}.json", (mtime, mtime))
        return doc

    def one(self, now=T0):
        got = self.doc("sessions", now=now, CLAWD_PROC_DIR=str(self.proc.root))["sessions"]
        self.assertEqual(len(got), 1)
        return got[0]

    def ask(self, command, asker, agents, since=T0 - 100):
        return self.put(state="waiting", activity="none", detail=ts.shown(command), since=since, waiting_agent=asker,
                        subagents=len(agents), subagent_ids=[a["id"] for a in agents], agents=agents)

    # --- approved ---

    def test_a_subagents_prompt_that_was_approved_reports_nobody_waiting(self):
        agents = [rec("a", "bash", "Wants to run Bash: make -j8", since=T0 - 100), rec("b", "read", "Read · x", since=T0 - 60)]
        self.ask("make -j8", "a", agents)
        asked = self.one()
        self.assertEqual((asked["state"], [a["waiting"] for a in asked["agents"]]), ("waiting", [True, False]))
        self.proc.add(5001, ts.tick(T0 - 50), parent=ts.SPID, args=ts.wrapper("make -j8"))
        got = self.one()
        self.assertEqual((got["state"], got["inferred"], got["station"], got["detail"]), ("working", "approved", "bash", "Running Bash: make -j8"))
        self.assertEqual([a["waiting"] for a in got["agents"]], [False, False])
        # the asker's record says what the session says now (the command runs); the other agent is as the hook wrote it
        self.assertEqual([(a["id"], a["activity"], a["detail"]) for a in got["agents"]],
                         [("a", "bash", "Running Bash: make -j8"), ("b", "read", "Read · x")])

    def test_only_the_asker_of_an_approved_prompt_changes_its_text(self):
        # a sibling whose own detail happens to start the same way is not the asker
        agents = [rec("a", "bash", "Wants to run Bash: make -j8", since=T0 - 100), rec("b", "bash", "Wants to run Bash: other", since=T0 - 90)]
        self.ask("make -j8", "a", agents)
        self.proc.add(5001, ts.tick(T0 - 50), parent=ts.SPID, args=ts.wrapper("make -j8"))
        got = self.one()
        self.assertEqual([a["detail"] for a in got["agents"]], ["Running Bash: make -j8", "Wants to run Bash: other"])

    def test_an_approved_prompt_with_an_agent_in_its_briefing_is_in_the_meeting_room(self):
        agents = [rec("a", "bash", "Wants to run Bash: make -j8", since=T0 - 100), rec("b", "brief", "Briefing", since=T0 - 5)]
        self.ask("make -j8", "a", agents)
        self.proc.add(5001, ts.tick(T0 - 50), parent=ts.SPID, args=ts.wrapper("make -j8"))
        got = self.one()
        self.assertEqual((got["state"], got["station"], got["inferred"]), ("working", "meeting", "approved"))

    def test_the_leads_prompt_that_was_approved_leaves_the_agents_alone(self):
        agents = [rec("a", "read", "Read · x", since=T0 - 60)]
        self.ask("make -j8", "", agents)
        self.proc.add(5001, ts.tick(T0 - 50), parent=ts.SPID, args=ts.wrapper("make -j8"))
        got = self.one()
        self.assertEqual((got["state"], got["inferred"], got["station"]), ("working", "approved", "bash"))
        self.assertEqual(got["agents"], [out("a", "read", "Read · x", T0 - 60)])

    def test_a_prompt_that_is_not_running_stays_the_hooks_with_its_asker(self):
        agents = [rec("a", "bash", "Wants to run Bash: make -j8"), rec("b")]
        self.ask("make -j8", "a", agents)
        got = self.one()
        self.assertEqual((got["state"], got["station"], [a["waiting"] for a in got["agents"]]), ("waiting", "waiting", [True, False]))
        self.assertNotIn("inferred", got)

    def test_a_prompt_for_another_tool_is_not_looked_at_as_a_command(self):
        agents = [rec("a", "write", "Wants to use Write: out.txt")]
        self.put(state="waiting", activity="none", detail="Wants to use Write: out.txt", since=T0 - 100, waiting_agent="a",
                 subagents=1, subagent_ids=["a"], agents=agents)
        got = self.one()
        self.assertEqual((got["state"], got["agents"][0]["waiting"]), ("waiting", True))

    # --- interrupted ---

    def busy(self, detail, activity="bash", mtime=T0 - 120, **over):
        fields = {"state": "working", "activity": activity, "detail": detail, "since": mtime - 100, "turn_started": mtime - 100}
        fields.update(over)
        return self.put(mtime=mtime, **fields)

    def test_the_leads_bash_with_no_command_running_is_interrupted_when_it_has_no_subagents(self):
        self.busy("Bash · sleep 40", subagents=0, agents=[])
        got = self.one()
        self.assertEqual((got["state"], got["inferred"], got["agents"]), ("idle", "interrupted", []))

    def test_with_subagents_the_rule_stays_out_of_it_as_it_always_did(self):
        # a listed subagent may be writing without a sound; its tool events no longer put `Bash · …` in the lead's detail, so
        # the lead's own Bash was the one that ended, and that is all the more reason not to guess about the rest
        agents = [rec("a", "bash", "Bash · npm test", since=T0 - 300)]
        self.busy("Bash · sleep 40", subagents=1, subagent_ids=["a"], agents=agents)
        got = self.one()
        self.assertEqual((got["state"], got["station"]), ("working", "bash"))
        self.assertNotIn("inferred", got)
        self.assertEqual([a["id"] for a in got["agents"]], ["a"])

    # --- stale ---

    def test_a_lead_that_waits_for_a_subagent_is_a_long_tool_in_flight(self):
        # the detail is now the lead's own `Agent · …` for as long as its subagent works: the tool the rule calls "an agent"
        agents = [rec("a", "read", "Read · x", since=T0 - 1500)]
        self.busy("Agent · survey the tests", subagents=1, subagent_ids=["a"], agents=agents, mtime=T0 - 1500)
        self.assertNotIn("stale", self.one())
        self.assertEqual(self.one(now=T0 + 2100)["stale"], True)       # 3600 s of silence

    def test_a_lead_thinking_while_its_subagents_work_is_marked_after_ten_minutes(self):
        agents = [rec("a", "read", "Read · x", since=T0 - 700)]
        self.busy("Thinking", activity="think", subagents=1, subagent_ids=["a"], agents=agents, mtime=T0 - 700)
        got = self.one()
        self.assertEqual((got["state"], got["stale"], got["stale_s"]), ("working", True, 700))
        self.assertEqual([a["id"] for a in got["agents"]], ["a"])

    def test_stale_does_not_touch_the_agents_or_the_station(self):
        agents = [rec("a", "brief", "Briefing", since=T0 - 700)]
        self.busy("Thinking", activity="think", subagents=1, subagent_ids=["a"], agents=agents, mtime=T0 - 700)
        got = self.one()
        self.assertEqual((got["stale"], got["station"], got["agents"]), (True, "meeting", [out("a", "brief", "Briefing", T0 - 700)]))

    def test_a_pending_stop_keeps_its_agents_and_its_station(self):
        agents = [rec("a", "read", "Read · x", since=T0 - 1600)]
        self.busy("waiting on 1 subagent", activity="think", subagents=1, subagent_ids=["a"], agents=agents, stop_pending=True,
                  mtime=T0 - 1500)
        got = self.one()
        self.assertEqual((got["state"], got["station"], got["stale"]), ("working", "think", True))
        self.assertEqual([a["id"] for a in got["agents"]], ["a"])


class Cost(StatusCase):
    def test_a_poll_of_many_sessions_with_many_agents_is_one_jq_call(self):
        # steady state: nothing but jq is started (see bench_status for the time it takes)
        for n in range(1, 6):
            self.write_session(sid(n), agents=[rec(f"agent-{n}-{i}", "read", "Read · a.py") for i in range(6)], subagents=6)
        names = ["jq", "bash", "cat", "stat", "rm", "mkdir", "date"]
        fakes = self.tmp / "spy"
        fakes.mkdir()
        log = self.tmp / "spy.log"
        for name in names:
            real = shutil.which(name)
            (fakes / name).write_text(f'#!/bin/bash\necho {name} >> "{log}"\nexec "{real}" "$@"\n')
            (fakes / name).chmod(0o755)
        done = self.run_status("sessions", path=f"{fakes}:{os.environ['PATH']}")
        self.assertEqual(done.returncode, 0)
        self.assertEqual(len(json.loads(done.stdout)["sessions"]), 5)
        self.assertEqual(log.read_text().split(), ["jq"])


if __name__ == "__main__":
    unittest.main()
