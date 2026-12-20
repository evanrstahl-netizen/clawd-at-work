"""Tests for bin/clawd-hook: Claude Code hook JSON on stdin -> one session file.

Every run uses temp state, config and home folders and a clean environment, so the
real folders are never touched and the host terminal's variables cannot leak in.
"""
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / "bin" / "clawd-hook"
FIXTURES = ROOT / "tests" / "fixtures"

SID = "11111111-2222-4333-8444-555555555555"
FIXTURE_CWD = "/tmp/clawd-fixture/work"
T0 = 1_000_000

KEYS = {
    "session_id", "cwd", "project", "state", "activity", "detail", "since", "turn_started",
    "subagents", "subagent_ids", "subagent_started", "agents", "stop_pending", "waiting_agent", "pid", "pid_start", "host", "konsole",
    "account", "usage",
}
OTHER = {"label": "Other", "color": "#c8ced4"}


def fixture(name, **top):
    """A recorded payload, with top-level fields replaced (tool_input etc. are replaced whole)."""
    data = json.loads((FIXTURES / f"{name}.json").read_text())
    data.update(top)
    return data


def proc_start(pid):
    """Field 22 of /proc/<pid>/stat (the comm field may hold spaces, so split after the last ')')."""
    stat = Path(f"/proc/{pid}/stat").read_text()
    return stat[stat.rindex(")") + 2:].split()[19]


class HookCase(unittest.TestCase):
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

    def env(self, now=T0, **extra):
        env = {
            "PATH": os.environ["PATH"],
            "HOME": str(self.home),
            "CLAWD_STATE_DIR": str(self.state),
            "CLAWD_CONFIG_DIR": str(self.config),
        }
        if now is not None:  # None: the hook reads the real clock
            env["CLAWD_NOW"] = str(now)
        env.update(extra)
        return env

    def run_raw(self, data, now=T0, **extra):
        if isinstance(data, str):
            data = data.encode()
        return subprocess.run([str(HOOK)], input=data, capture_output=True, env=self.env(now, **extra))

    def run_hook(self, payload, now=T0, **extra):
        done = self.run_raw(json.dumps(payload), now, **extra)
        self.assertEqual(done.returncode, 0)
        self.assertEqual(done.stdout, b"")
        self.assertEqual(done.stderr, b"")
        return done

    def run_together(self, payloads, now=T0):
        """Start one hook per payload, feed them all at once, and wait for every one."""
        procs = [
            subprocess.Popen([str(HOOK)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env(now))
            for _ in payloads
        ]
        for proc, payload in zip(procs, payloads):
            proc.stdin.write(json.dumps(payload).encode())
            proc.stdin.close()
        for proc in procs:
            self.assertEqual(proc.wait(), 0)
            self.assertEqual((proc.stdout.read(), proc.stderr.read()), (b"", b""))
            proc.stdout.close()
            proc.stderr.close()

    def session_path(self, sid=SID):
        return self.sessions / f"{sid}.json"

    def read(self, sid=SID):
        return json.loads(self.session_path(sid).read_text(encoding="utf-8"))

    def event(self, name, now=T0, extra=None, **top):
        """Run one fixture through the hook and return the resulting session file."""
        self.run_hook(fixture(name, **top), now, **(extra or {}))
        return self.read()

    def agent(self, name, agent_id, now=T0, **top):
        """SubagentStart or SubagentStop for one subagent of the lead session."""
        return self.event(name, now=now, agent_id=agent_id, **top)


class EventToState(HookCase):
    # (fixture, expected state, activity, detail)
    ROWS = [
        ("SessionStart", "ready", "none", "New session"),
        ("UserPromptSubmit", "working", "think", "Thinking"),
        ("PreToolUse_Read", "working", "read", "Read · sampler.py"),
        ("PreToolUse_Edit", "working", "write", "Edit · sampler.py"),
        ("PreToolUse_Bash", "working", "bash", "Bash · echo hello"),
        ("PreToolUse_WebSearch", "working", "web", "WebSearch · plasma 6 release notes"),
        ("PreToolUse_Agent", "working", "bash", "Agent · Read sampler.py and reply one word"),
        ("PreToolUse_Task", "working", "bash", "Task · Read sampler.py and reply one word"),
        ("PostToolUse", "working", "think", "Thinking"),
        ("PostToolUseFailure", "working", "think", "Thinking"),
        ("PermissionDenied", "working", "think", "Thinking"),
        ("PermissionRequest", "waiting", "none", "Wants to run Bash: touch /tmp/claude_denied_probe_file"),
        ("Notification_permission_prompt", "waiting", "none", "Claude needs your permission to use Bash"),
        ("Notification_idle_prompt", "done", "none", "Waiting for your reply"),
        ("Notification_elicitation_dialog", "waiting", "none", "Has a question for you"),
        ("Stop", "done", "none", "Finished"),
        ("StopFailure", "error", "none", "API Error: Connection refused — a firewall or proxy may be blocking it (ECONNRE…"),
    ]

    def test_event_to_state(self):
        for name, state, activity, detail in self.ROWS:
            with self.subTest(event=name):
                path = self.session_path()
                path.unlink(missing_ok=True)
                s = self.event(name)
                self.assertEqual(set(s), KEYS)
                self.assertEqual(s["session_id"], SID)
                self.assertEqual(s["cwd"], FIXTURE_CWD)
                self.assertEqual(s["project"], "work")
                self.assertEqual((s["state"], s["activity"], s["detail"]), (state, activity, detail))
                self.assertEqual(s["since"], T0)
                self.assertEqual(s["turn_started"], T0 if name == "UserPromptSubmit" else None)
                self.assertEqual(s["subagents"], 0)
                self.assertLessEqual(len(s["detail"]), 80)

    def test_only_the_session_file_is_left_behind(self):
        self.event("SessionStart")
        self.event("PreToolUse_Edit", now=T0 + 1)
        self.assertEqual(sorted(p.name for p in self.sessions.iterdir()), [f".{SID}.lock", f"{SID}.json"])  # no temp files

    def test_tool_to_activity(self):
        pre = fixture("PreToolUse_Edit")
        rows = {
            "read": ["Read", "Grep", "Glob", "NotebookRead"],
            "write": ["Write", "Edit", "MultiEdit", "NotebookEdit"],
            "web": ["WebSearch", "WebFetch"],
            "bash": ["Bash", "Agent", "Task", "mcp__thing__go", "TodoWrite"],
        }
        for activity, tools in rows.items():
            for tool in tools:
                with self.subTest(tool=tool):
                    self.run_hook({**pre, "tool_name": tool})
                    self.assertEqual(self.read()["activity"], activity)

    def test_working_again_after_waiting(self):
        self.event("PermissionRequest", now=T0)
        s = self.event("PostToolUse", now=T0 + 7)
        self.assertEqual((s["state"], s["activity"], s["detail"], s["since"]), ("working", "think", "Thinking", T0 + 7))

    def test_permission_prompt_keeps_the_more_specific_detail(self):
        self.event("PermissionRequest", now=T0)
        s = self.event("Notification_permission_prompt", now=T0 + 1)
        self.assertEqual(s["state"], "waiting")
        self.assertEqual(s["detail"], "Wants to run Bash: touch /tmp/claude_denied_probe_file")
        self.assertEqual(s["since"], T0)

    def test_stop_reports_the_turn_length(self):
        for seconds, text in ((252, "Finished · 4 m 12 s"), (61, "Finished · 1 m 01 s"), (9, "Finished · 0 m 09 s")):
            with self.subTest(seconds=seconds):
                self.event("UserPromptSubmit", now=T0)
                s = self.event("Stop", now=T0 + seconds)
                self.assertEqual((s["state"], s["detail"], s["turn_started"]), ("done", text, T0))

    def test_session_start_resets_a_session(self):
        self.event("UserPromptSubmit", now=T0)
        self.event("SubagentStart", now=T0 + 1)
        self.event("Stop", now=T0 + 2)  # live subagent: the stop is pending
        self.assertEqual(self.read()["stop_pending"], True)
        s = self.event("SessionStart", now=T0 + 3)
        self.assertEqual((s["state"], s["turn_started"], s["subagents"]), ("ready", None, 0))
        self.assertEqual((s["subagent_ids"], s["stop_pending"]), ([], False))

    def test_compact_keeps_the_session_going(self):
        # auto-compaction fires SessionStart (source "compact") in the middle of a turn
        self.event("UserPromptSubmit", now=T0)
        self.event("PreToolUse_Edit", now=T0 + 2)
        before = self.event("SubagentStart", now=T0 + 3)
        after = self.event(
            "SessionStart_compact", now=T0 + 9,
            extra={"KONSOLE_DBUS_SERVICE": ":1.9", "KONSOLE_DBUS_WINDOW": "/Windows/2", "KONSOLE_DBUS_SESSION": "/Sessions/5"},
        )
        for key in ("state", "activity", "detail", "since", "turn_started", "subagents", "subagent_ids", "stop_pending"):
            self.assertEqual(after[key], before[key], key)
        self.assertEqual((after["state"], after["turn_started"], after["subagents"]), ("working", T0, 1))
        self.assertEqual((after["subagent_ids"], after["stop_pending"]), (["agentfixture0000001"], False))
        # what belongs to the process is refreshed
        self.assertEqual(after["konsole"], {"service": ":1.9", "window": "/Windows/2", "session": "/Sessions/5"})
        self.event("SubagentStop", now=T0 + 19)  # a Stop with a subagent still running would wait for it
        self.assertEqual(self.event("Stop", now=T0 + 20)["detail"], "Finished · 0 m 20 s")

    def test_compact_without_a_session_file_starts_ready(self):
        s = self.event("SessionStart_compact")
        self.assertEqual((s["state"], s["detail"], s["turn_started"], s["subagents"]), ("ready", "New session", None, 0))
        self.assertEqual((s["subagent_ids"], s["stop_pending"]), ([], False))

    def test_other_session_start_sources_still_reset(self):
        for source in ("startup", "resume", "clear"):
            with self.subTest(source=source):
                self.event("UserPromptSubmit", now=T0)
                s = self.event("SessionStart", now=T0 + 5, source=source)
                self.assertEqual((s["state"], s["turn_started"], s["since"]), ("ready", None, T0 + 5))

    def test_session_end_deletes_the_file(self):
        self.event("PreToolUse_Edit")
        self.event("SubagentStart")  # leaves the session's lock file behind
        self.assertTrue(self.session_path().exists())
        self.run_hook(fixture("SessionEnd"))
        self.assertEqual(list(self.sessions.glob(".*")) + list(self.sessions.glob("*")), [])
        self.run_hook(fixture("SessionEnd"))  # nothing left to delete: still fine

    def test_events_without_a_state_are_ignored(self):
        self.event("PreToolUse_Edit")
        before = self.session_path().read_bytes()
        for payload in (
            {**fixture("SessionStart"), "hook_event_name": "PreCompact"},
            {**fixture("Notification_idle_prompt"), "notification_type": "auth_success"},
        ):
            self.run_hook(payload, now=T0 + 5)
            self.assertEqual(self.session_path().read_bytes(), before)

    def test_pid_is_the_parent_process(self):
        s = self.event("SessionStart")
        self.assertEqual(s["pid"], os.getpid())
        self.assertEqual(s["pid_start"], proc_start(os.getpid()))
        self.assertIsInstance(s["pid_start"], str)

    def test_project_is_home_for_the_home_folder(self):
        s = self.event("SessionStart", cwd=str(self.home))
        self.assertEqual((s["cwd"], s["project"]), (str(self.home), "Home"))
        s = self.event("SessionStart", cwd=str(self.home) + "/")
        self.assertEqual(s["project"], "Home")
        s = self.event("SessionStart", cwd="/tmp/some/deep/my-project/")
        self.assertEqual(s["project"], "my-project")


class DetailText(HookCase):
    def test_detail_text(self):
        pre = fixture("PreToolUse_Edit")
        cases = [
            ({**pre, "tool_name": "Edit", "tool_input": {"file_path": "/a/b/sampler.py"}}, "Edit · sampler.py"),
            ({**pre, "tool_name": "Bash", "tool_input": {"command": "uv run pytest -q"}}, "Bash · uv run pytest -q"),
            ({**pre, "tool_name": "Grep", "tool_input": {"pattern": "def sample"}}, "Grep · def sample"),
            ({**pre, "tool_name": "WebFetch", "tool_input": {"url": "https://example.com/x"}}, "WebFetch · https://example.com/x"),
            ({**pre, "tool_name": "NotebookEdit", "tool_input": {"notebook_path": "/n/a.ipynb"}}, "NotebookEdit · a.ipynb"),
            ({**pre, "tool_name": "mcp__x__y", "tool_input": {}}, "mcp__x__y"),
            ({**pre, "tool_name": "Bash", "tool_input": {}}, "Bash"),
            ({**pre, "tool_name": "Bash", "tool_input": {"command": "  \n "}}, "Bash"),
            (
                {**fixture("PermissionRequest"), "tool_input": {"command": "git push origin main"}},
                "Wants to run Bash: git push origin main",
            ),
            (
                {**fixture("PermissionRequest"), "tool_name": "Edit", "tool_input": {"file_path": "/a/b/sampler.py"}},
                "Wants to use Edit: sampler.py",
            ),
            ({**fixture("PermissionRequest"), "tool_name": "Edit", "tool_input": {}}, "Wants to use Edit"),
        ]
        for payload, detail in cases:
            with self.subTest(detail=detail):
                self.run_hook(payload)
                self.assertEqual(self.read()["detail"], detail)

    def test_stop_failure_without_a_message_names_the_error(self):
        payload = {k: v for k, v in fixture("StopFailure").items() if k != "last_assistant_message"}
        self.run_hook(payload)
        self.assertEqual(self.read()["detail"], "Error · server_error")


class Subagents(HookCase):
    """SubagentStart and SubagentStop: a set of live agent ids, `subagents` is its size."""

    def test_subagents_counted(self):
        self.event("PreToolUse_Agent", now=T0)
        s = self.agent("SubagentStart", "a", now=T0 + 1)
        self.assertEqual((s["subagents"], s["subagent_ids"]), (1, ["a"]))
        s = self.agent("SubagentStart", "b", now=T0 + 2)
        self.assertEqual((s["subagents"], s["subagent_ids"]), (2, ["a", "b"]))
        s = self.agent("SubagentStop", "a", now=T0 + 3)
        self.assertEqual((s["subagents"], s["subagent_ids"]), (1, ["b"]))
        # a subagent event changes neither the state nor the activity
        self.assertEqual((s["state"], s["activity"], s["since"]), ("working", "bash", T0))

    def test_subagents_never_below_zero(self):
        self.assertEqual(self.event("SubagentStop")["subagents"], 0)
        self.assertEqual(self.event("SubagentStop", now=T0 + 1)["subagents"], 0)
        self.assertEqual(self.event("SubagentStart", now=T0 + 2)["subagents"], 1)
        self.assertEqual(self.event("SubagentStop", now=T0 + 3)["subagents"], 0)
        self.assertEqual(self.event("SubagentStop", now=T0 + 4)["subagents"], 0)

    def test_a_second_stop_for_one_subagent_does_not_count_for_another(self):
        # seen in a real run: the same agent_id stops twice, the second time with stop_hook_active true
        self.agent("SubagentStart", "a", now=T0)
        self.agent("SubagentStart", "b", now=T0 + 1)
        self.assertEqual(self.agent("SubagentStop", "a", now=T0 + 2)["subagents"], 1)
        s = self.agent("SubagentStop", "a", now=T0 + 3, stop_hook_active=True)
        self.assertEqual((s["subagents"], s["subagent_ids"]), (1, ["b"]))
        s = self.agent("SubagentStop", "b", now=T0 + 4)
        self.assertEqual((s["subagents"], s["subagent_ids"]), (0, []))

    def test_a_stop_for_an_unknown_id_changes_nothing(self):
        self.agent("SubagentStart", "a", now=T0)
        self.agent("SubagentStart", "b", now=T0 + 1)
        before = self.session_path().read_bytes()
        s = self.agent("SubagentStop", "never-started", now=T0 + 2)
        self.assertEqual(self.session_path().read_bytes(), before)
        self.assertEqual((s["subagents"], s["subagent_ids"]), (2, ["a", "b"]))

    def test_a_repeated_start_is_one_subagent(self):
        self.agent("SubagentStart", "a", now=T0)
        s = self.agent("SubagentStart", "a", now=T0 + 1)
        self.assertEqual((s["subagents"], s["subagent_ids"]), (1, ["a"]))
        s = self.agent("SubagentStop", "a", now=T0 + 2)
        self.assertEqual((s["subagents"], s["subagent_ids"]), (0, []))

    def test_without_an_agent_id_the_count_goes_up_and_down(self):
        def anon(name, now, **top):
            payload = {k: v for k, v in fixture(name).items() if k != "agent_id"}
            self.run_hook({**payload, **top}, now)
            return self.read()

        self.assertEqual(anon("SubagentStop", T0)["subagents"], 0)  # floor 0
        self.assertEqual(anon("SubagentStart", T0 + 1)["subagents"], 1)
        s = anon("SubagentStart", T0 + 2)
        self.assertEqual((s["subagents"], s["subagent_ids"]), (2, []))
        self.assertEqual(anon("SubagentStop", T0 + 3)["subagents"], 1)
        self.assertEqual(anon("SubagentStop", T0 + 4)["subagents"], 0)
        self.assertEqual(anon("SubagentStop", T0 + 5)["subagents"], 0)
        # an agent_id that is not a usable string is no agent_id
        for bad in (None, 7, "", ["a"], {"x": 1}):
            with self.subTest(agent_id=bad):
                self.assertEqual(anon("SubagentStart", T0 + 6, agent_id=bad)["subagents"], 1)
                self.assertEqual(anon("SubagentStop", T0 + 7, agent_id=bad)["subagents"], 0)

    def test_the_set_is_capped_and_keeps_the_newest(self):
        def name(i):    # ids of 64 characters, the longest the hook keeps, so that the size below is the worst case for the ids
            return f"agent-{i:02d}-" + "x" * 55

        for i in range(70):
            s = self.agent("SubagentStart", name(i), now=T0 + i)
        self.assertEqual(s["subagents"], 64)
        self.assertEqual(s["subagent_ids"], [name(i) for i in range(6, 70)])
        # 64 records of 64-character ids: about 16 KB. With every text at its cap (type 64, detail 80) a full file is about 24 KB
        # (tests/test_hook_agents.py); clawd-status reads up to 64 KB of a file
        self.assertLess(self.session_path().stat().st_size, 28000)
        # an id that fell off the end is unknown: its stop changes nothing
        self.assertEqual(self.agent("SubagentStop", name(0), now=T0 + 100)["subagents"], 64)
        self.assertEqual(self.agent("SubagentStop", name(69), now=T0 + 101)["subagents"], 63)

    def test_a_long_agent_id_is_cut_the_same_way_both_times(self):
        long_id = "x" * 500
        s = self.agent("SubagentStart", long_id, now=T0)
        self.assertEqual((s["subagents"], [len(i) for i in s["subagent_ids"]]), (1, [64]))
        self.assertEqual(self.agent("SubagentStop", long_id, now=T0 + 1)["subagents"], 0)

    def test_a_file_from_before_the_ids_is_healed_by_the_first_id_event(self):
        # the old hook wrote a count and no ids; those subagents' stops arrive as unknown ids and must not leave the count up
        self.sessions.mkdir()
        old = {**json.loads(json.dumps(self.event("PreToolUse_Edit"))), "subagents": 2}
        del old["subagent_ids"], old["stop_pending"], old["agents"]
        self.session_path().write_text(json.dumps(old))
        s = self.agent("SubagentStop", "started-before-the-upgrade", now=T0 + 1)
        self.assertEqual((s["subagents"], s["subagent_ids"], s["stop_pending"]), (0, [], False))
        self.session_path().write_text(json.dumps(old))
        s = self.agent("SubagentStart", "new", now=T0 + 2)
        self.assertEqual((s["subagents"], s["subagent_ids"]), (1, ["new"]))
        # and with no ids to go by, an old file's count still moves by one
        self.session_path().write_text(json.dumps(old))
        self.assertEqual(self.event("PreToolUse_Edit", now=T0 + 3)["subagents"], 2)

    def test_start_times_are_kept_beside_the_ids(self):
        self.agent("SubagentStart", "a", now=T0)
        s = self.agent("SubagentStart", "b", now=T0 + 5)
        self.assertEqual((s["subagent_ids"], s["subagent_started"]), (["a", "b"], [T0, T0 + 5]))
        s = self.agent("SubagentStop", "a", now=T0 + 6)
        self.assertEqual((s["subagent_ids"], s["subagent_started"]), (["b"], [T0 + 5]))
        self.assertEqual(self.event("PostToolUse", now=T0 + 7)["subagent_started"], [T0 + 5])  # other events keep them

    def test_a_repeated_start_renews_the_time(self):
        self.agent("SubagentStart", "a", now=T0)
        self.agent("SubagentStart", "b", now=T0 + 1)
        s = self.agent("SubagentStart", "a", now=T0 + 9)
        self.assertEqual((s["subagents"], s["subagent_ids"], s["subagent_started"]), (2, ["b", "a"], [T0 + 1, T0 + 9]))

    def test_ids_older_than_two_hours_are_dropped_by_any_event(self):
        for name in ("PostToolUse", "PreToolUse_Edit", "PermissionRequest", "Notification_idle_prompt", "UserPromptSubmit"):
            with self.subTest(event=name):
                self.session_path().unlink(missing_ok=True)
                self.agent("SubagentStart", "old", now=T0)
                self.agent("SubagentStart", "recent", now=T0 + 3600)
                s = self.event(name, now=T0 + 7200)  # exactly two hours: not older than that
                self.assertEqual((s["subagents"], s["subagent_ids"]), (2, ["old", "recent"]))
                s = self.event(name, now=T0 + 7201)
                self.assertEqual((s["subagents"], s["subagent_ids"], s["subagent_started"]), (1, ["recent"], [T0 + 3600]))
                s = self.event(name, now=T0 + 3600 + 7201)
                self.assertEqual((s["subagents"], s["subagent_ids"], s["subagent_started"]), (0, [], []))

    def test_expiry_on_a_start_and_a_stop(self):
        self.agent("SubagentStart", "old", now=T0)
        s = self.agent("SubagentStart", "new", now=T0 + 8000)
        self.assertEqual((s["subagents"], s["subagent_ids"]), (1, ["new"]))
        self.agent("SubagentStart", "old2", now=T0 + 8001)
        s = self.agent("SubagentStop", "never-started", now=T0 + 8001 + 7201)  # both are old now
        self.assertEqual((s["subagents"], s["subagent_ids"], s["subagent_started"]), (0, [], []))

    def test_the_time_limit_can_be_set_with_an_environment_variable(self):
        ttl = {"CLAWD_SUBAGENT_TTL": "30"}
        self.agent("SubagentStart", "a", now=T0)
        self.assertEqual(self.event("PostToolUse", now=T0 + 30, extra=ttl)["subagents"], 1)
        self.assertEqual(self.event("PostToolUse", now=T0 + 31, extra=ttl)["subagents"], 0)
        for bad in ("", "abc", "-5", "1e3", "3.5", "99999999999999999999"):
            with self.subTest(ttl=bad):
                self.agent("SubagentStart", "a", now=T0)
                s = self.event("PostToolUse", now=T0 + 100, extra={"CLAWD_SUBAGENT_TTL": bad})
                self.assertEqual(s["subagents"], 1)  # a value that is no number of seconds means the default two hours
                self.assertEqual(self.event("PostToolUse", now=T0 + 7201, extra={"CLAWD_SUBAGENT_TTL": bad})["subagents"], 0)
        self.agent("SubagentStart", "a", now=T0)
        self.assertEqual(self.event("PostToolUse", now=T0 + 5, extra={"CLAWD_SUBAGENT_TTL": "007"})["subagents"], 1)
        self.assertEqual(self.event("PostToolUse", now=T0 + 8, extra={"CLAWD_SUBAGENT_TTL": "007"})["subagents"], 0)

    def old_file(self, **change):
        """The session file as the hook of before the records wrote it (ids and times, no `agents`), with fields replaced or
        (None) removed."""
        doc = {**self.read(), **change}
        for key in [k for k, v in doc.items() if v is None and k in change]:
            del doc[key]
        del doc["agents"]
        self.session_path().write_text(json.dumps(doc))

    def test_ids_without_start_times_start_now(self):
        # a file from the hook of the first fix: ids, no times; the first touch dates them
        self.agent("SubagentStart", "a", now=T0)
        self.agent("SubagentStart", "b", now=T0 + 1)
        self.old_file(subagent_started=None)
        s = self.event("PostToolUse", now=T0 + 10)
        self.assertEqual((s["subagent_ids"], s["subagent_started"]), (["a", "b"], [T0 + 10, T0 + 10]))
        self.assertEqual(self.event("PostToolUse", now=T0 + 10 + 7200)["subagents"], 2)
        self.assertEqual(self.event("PostToolUse", now=T0 + 10 + 7201)["subagents"], 0)

    def test_damaged_start_times(self):
        self.agent("SubagentStart", "a", now=T0)
        self.agent("SubagentStart", "b", now=T0 + 1)
        self.agent("SubagentStart", "c", now=T0 + 2)
        # too short, not a number, and a time in the future (a clock that went back): each is taken as "now"
        for damaged in ([T0], [T0, "x", None], [T0, T0 + 1, 9_999_999_999], "text", {"a": 1}):
            with self.subTest(started=damaged):
                self.old_file(subagent_ids=["a", "b", "c"], subagent_started=damaged, subagents=3)
                s = self.event("PostToolUse", now=T0 + 10)
                self.assertEqual(s["subagent_ids"], ["a", "b", "c"])
                self.assertEqual(len(s["subagent_started"]), 3)
                self.assertTrue(all(isinstance(t, int) and t <= T0 + 10 for t in s["subagent_started"]), s["subagent_started"])

    def test_expiry_takes_the_dropped_ids_off_the_count(self):
        # a count that holds one subagent without an id (an event without agent_id) keeps it
        self.agent("SubagentStart", "old", now=T0)
        self.old_file(subagents=2)
        s = self.event("PostToolUse", now=T0 + 7201)
        self.assertEqual((s["subagents"], s["subagent_ids"]), (1, []))

    # ---- a subagent's own events renew its time (they carry its agent_id), so only a silent one expires ----

    def test_the_default_limit_is_two_hours(self):
        self.agent("SubagentStart", "a", now=T0)
        self.assertEqual(self.event("PostToolUse", now=T0 + 3601)["subagents"], 1)     # the old limit was an hour
        self.assertEqual(self.event("PostToolUse", now=T0 + 7200)["subagents"], 1)
        self.assertEqual(self.event("PostToolUse", now=T0 + 7201)["subagents"], 0)

    def test_a_subagents_tool_events_renew_its_time(self):
        for name in ("PreToolUse_Read_subagent", "PostToolUse_Read_subagent", "PermissionRequest_Write_subagent"):
            with self.subTest(event=name):
                self.session_path().unlink(missing_ok=True)
                self.agent("SubagentStart", "a", now=T0)
                self.agent("SubagentStart", "b", now=T0 + 1)
                s = self.event(name, now=T0 + 7000, agent_id="a")
                self.assertEqual((s["subagent_ids"], s["subagent_started"]), (["a", "b"], [T0 + 7000, T0 + 1]))
        # b was silent since T0 + 1 and is gone at T0 + 7202; a spoke at T0 + 7000 and lives on while it keeps speaking
        s = self.event("PostToolUse_Read_subagent", now=T0 + 14000, agent_id="a")
        self.assertEqual((s["subagents"], s["subagent_ids"], s["subagent_started"]), (1, ["a"], [T0 + 14000]))
        s = self.event("PostToolUse", now=T0 + 14000 + 7200)       # the lead's event does not renew anyone
        self.assertEqual(s["subagents"], 1)
        s = self.event("PostToolUse", now=T0 + 14000 + 7201)
        self.assertEqual((s["subagents"], s["subagent_ids"]), (0, []))

    def test_only_the_subagent_that_spoke_is_renewed(self):
        self.agent("SubagentStart", "a", now=T0)
        self.agent("SubagentStart", "b", now=T0 + 5)
        self.event("PostToolUse_Read_subagent", now=T0 + 100, agent_id="b")
        s = self.event("PostToolUse", now=T0 + 101)          # the lead
        self.assertEqual((s["subagent_ids"], s["subagent_started"]), (["a", "b"], [T0, T0 + 100]))
        s = self.event("PostToolUse_Read_subagent", now=T0 + 102, agent_id="stranger")   # a subagent the hook never saw start
        self.assertEqual((s["subagent_ids"], s["subagent_started"], s["subagents"]), (["a", "b"], [T0, T0 + 100], 2))

    def test_an_expired_id_is_not_revived_by_a_late_event(self):
        self.agent("SubagentStart", "a", now=T0)
        s = self.event("PostToolUse_Read_subagent", now=T0 + 7201, agent_id="a")
        self.assertEqual((s["subagents"], s["subagent_ids"], s["subagent_started"]), (0, [], []))

    def test_a_subagents_own_subagent_stop_and_start_are_not_renewals(self):
        self.agent("SubagentStart", "a", now=T0)
        s = self.agent("SubagentStop", "a", now=T0 + 10)
        self.assertEqual((s["subagents"], s["subagent_ids"]), (0, []))      # a stop removes it, it does not renew it

    def test_a_renewing_event_keeps_the_pending_stop_waiting(self):
        self.event("UserPromptSubmit", now=T0)
        self.agent("SubagentStart", "a", now=T0 + 1)
        self.event("Stop", now=T0 + 100)
        # the subagent works on for three hours and is still counted
        for t in (6000, 12000, 18000):
            self.event("PostToolUse_Read_subagent", now=T0 + t, agent_id="a")
        s = self.event("Stop", now=T0 + 20000)
        self.assertEqual((s["state"], s["detail"], s["stop_pending"]), ("working", "waiting on 1 subagent", True))
        s = self.agent("SubagentStop", "a", now=T0 + 20100)
        self.assertEqual((s["state"], s["detail"]), ("done", "Finished · 335 m 00 s"))

    def test_overlapping_subagent_events_are_all_counted(self):
        # Claude Code starts hooks without waiting for the last one: each run must see the previous run's set
        starts = [fixture("SubagentStart", agent_id=f"agent-{i}") for i in range(3)]
        stops = [fixture("SubagentStop", agent_id=f"agent-{i}") for i in range(3)]
        for _ in range(5):
            self.run_together(starts)
            s = self.read()
            self.assertEqual((s["subagents"], sorted(s["subagent_ids"])), (3, ["agent-0", "agent-1", "agent-2"]))
            self.run_together(stops)
            s = self.read()
            self.assertEqual((s["subagents"], s["subagent_ids"]), (0, []))

    def test_overlapping_double_stops_keep_the_others(self):
        starts = [fixture("SubagentStart", agent_id=f"agent-{i}") for i in range(3)]
        again = fixture("SubagentStop", agent_id="agent-0", stop_hook_active=True)
        for _ in range(5):
            self.run_together(starts)
            self.run_together([fixture("SubagentStop", agent_id="agent-0"), again, again, fixture("SubagentStop", agent_id="agent-1")])
            s = self.read()
            self.assertEqual((s["subagents"], s["subagent_ids"]), (1, ["agent-2"]))
            self.run_together([fixture("SubagentStop", agent_id="agent-2")])

    def test_subagent_events_overlapping_other_events_keep_the_count(self):
        # every event rewrites the whole file, so a tool event that read the old set must not write it back over a newer one
        tools = [fixture("PreToolUse_Edit"), fixture("PostToolUse"), fixture("PreToolUse_Bash"), fixture("PostToolUseFailure")]
        starts = [fixture("SubagentStart", agent_id=f"agent-{i}") for i in range(3)]
        stops = [fixture("SubagentStop", agent_id=f"agent-{i}") for i in range(3)]
        for _ in range(10):
            self.run_together([tools[0], starts[0], tools[1], starts[1], tools[2], starts[2], tools[3]])
            s = self.read()
            self.assertEqual((s["subagents"], sorted(s["subagent_ids"])), (3, ["agent-0", "agent-1", "agent-2"]))
            self.run_together([stops[0], tools[0], stops[1], tools[1], stops[2], tools[2], tools[3]])
            s = self.read()
            self.assertEqual((s["subagents"], s["subagent_ids"]), (0, []))

    def test_other_events_keep_the_count(self):
        self.agent("SubagentStart", "a")
        self.agent("SubagentStart", "b")
        for name in ("PreToolUse_Edit", "PostToolUse", "PermissionRequest", "Notification_idle_prompt"):
            s = self.event(name, now=T0 + 1)
            self.assertEqual((s["subagents"], s["subagent_ids"]), (2, ["a", "b"]), name)


class StopWithLiveSubagents(HookCase):
    """The lead's Stop can fire while its subagents still run: the turn is not over until the last one stops."""

    def two_running(self):
        self.event("UserPromptSubmit", now=T0)
        self.agent("SubagentStart", "a", now=T0 + 1)
        self.agent("SubagentStart", "b", now=T0 + 2)

    def test_stop_with_live_subagents_stays_working(self):
        self.two_running()
        s = self.event("Stop", now=T0 + 100)
        self.assertEqual((s["state"], s["activity"], s["detail"]), ("working", "think", "waiting on 2 subagents"))
        self.assertEqual((s["since"], s["turn_started"]), (T0, T0))  # still the same working stretch
        self.assertEqual((s["subagents"], s["subagent_ids"], s["stop_pending"]), (2, ["a", "b"], True))
        self.assertLessEqual(len(s["detail"]), 80)

    def test_the_detail_says_one_subagent(self):
        self.event("UserPromptSubmit", now=T0)
        self.agent("SubagentStart", "a", now=T0 + 1)
        self.assertEqual(self.event("Stop", now=T0 + 5)["detail"], "waiting on 1 subagent")

    def test_stop_from_another_state_becomes_working(self):
        self.agent("SubagentStart", "a", now=T0)
        self.event("PermissionRequest", now=T0 + 1)
        s = self.event("Stop", now=T0 + 2)
        self.assertEqual((s["state"], s["activity"], s["since"], s["stop_pending"]), ("working", "think", T0 + 2, True))

    def test_the_last_subagent_stop_finishes_the_turn(self):
        self.two_running()
        self.event("Stop", now=T0 + 100)
        s = self.agent("SubagentStop", "a", now=T0 + 110)
        self.assertEqual((s["state"], s["detail"], s["since"]), ("working", "waiting on 1 subagent", T0))
        self.assertEqual((s["subagents"], s["subagent_ids"], s["stop_pending"]), (1, ["b"], True))
        s = self.agent("SubagentStop", "b", now=T0 + 130)
        # the same file a Stop at that moment would have written
        self.assertEqual((s["state"], s["activity"], s["detail"]), ("done", "none", "Finished · 2 m 10 s"))
        self.assertEqual((s["since"], s["turn_started"]), (T0 + 130, T0))
        self.assertEqual((s["subagents"], s["subagent_ids"], s["stop_pending"]), (0, [], False))
        self.assertEqual(set(s), KEYS)

    def test_the_resolved_file_equals_a_plain_stop(self):
        self.two_running()
        self.event("Stop", now=T0 + 100)
        self.agent("SubagentStop", "a", now=T0 + 110)
        self.agent("SubagentStop", "b", now=T0 + 130)
        resolved = self.read()
        self.session_path().unlink()
        self.event("UserPromptSubmit", now=T0)
        self.event("Stop", now=T0 + 130)
        self.assertEqual(resolved, self.read())

    def test_a_real_run_with_two_subagents(self):
        # the order of events seen in a real run: Stop fired right after the two starts, and agent a stopped twice
        self.event("UserPromptSubmit", now=T0)
        self.agent("SubagentStart", "a", now=T0 + 1)
        self.agent("SubagentStart", "b", now=T0 + 1)
        states = [self.event("Stop", now=T0 + 1)["state"]]
        states.append(self.agent("SubagentStop", "a", now=T0 + 2)["state"])
        states.append(self.agent("SubagentStop", "b", now=T0 + 3)["state"])
        states.append(self.agent("SubagentStop", "a", now=T0 + 4, stop_hook_active=True)["state"])
        states.append(self.event("Stop", now=T0 + 4)["state"])
        s = self.event("Stop", now=T0 + 5)
        states.append(s["state"])
        self.assertEqual(states, ["working", "working", "done", "done", "done", "done"])
        self.assertEqual((s["subagents"], s["subagent_ids"], s["stop_pending"]), (0, [], False))

    def test_a_double_stop_does_not_end_the_wait_early(self):
        self.two_running()
        self.event("Stop", now=T0 + 100)
        self.agent("SubagentStop", "a", now=T0 + 101)
        s = self.agent("SubagentStop", "a", now=T0 + 102, stop_hook_active=True)
        self.assertEqual((s["state"], s["subagents"], s["stop_pending"]), ("working", 1, True))
        self.assertEqual(self.agent("SubagentStop", "b", now=T0 + 103)["state"], "done")

    def test_a_stop_without_subagents_is_a_plain_stop(self):
        self.event("UserPromptSubmit", now=T0)
        s = self.event("Stop", now=T0 + 9)
        self.assertEqual((s["state"], s["detail"], s["stop_pending"]), ("done", "Finished · 0 m 09 s", False))
        self.agent("SubagentStart", "a", now=T0 + 20)
        self.agent("SubagentStop", "a", now=T0 + 21)
        self.assertEqual(self.read()["state"], "done")  # no stop was pending: the subagent events change nothing else

    def test_a_subagent_stop_without_a_pending_stop_changes_no_state(self):
        self.event("UserPromptSubmit", now=T0)
        self.agent("SubagentStart", "a", now=T0 + 1)
        s = self.agent("SubagentStop", "a", now=T0 + 2)
        self.assertEqual((s["state"], s["detail"], s["since"], s["stop_pending"]), ("working", "Thinking", T0, False))

    def test_a_new_prompt_clears_the_flag(self):
        self.two_running()
        self.event("Stop", now=T0 + 100)
        s = self.event("UserPromptSubmit", now=T0 + 120)
        self.assertEqual((s["state"], s["detail"], s["stop_pending"], s["subagents"]), ("working", "Thinking", False, 2))
        self.agent("SubagentStop", "a", now=T0 + 130)
        s = self.agent("SubagentStop", "b", now=T0 + 131)
        self.assertEqual((s["state"], s["detail"], s["stop_pending"], s["subagents"]), ("working", "Thinking", False, 0))

    def test_session_start_clears_the_set_and_the_flag(self):
        self.two_running()
        self.event("Stop", now=T0 + 100)
        for source in ("startup", "resume", "clear"):
            with self.subTest(source=source):
                s = self.event("SessionStart", now=T0 + 200, source=source)
                self.assertEqual((s["state"], s["subagents"], s["subagent_ids"], s["stop_pending"]), ("ready", 0, [], False))
                self.two_running()
                self.event("Stop", now=T0 + 100)

    def test_compact_keeps_the_set_and_the_flag(self):
        self.two_running()
        before = self.event("Stop", now=T0 + 100)
        after = self.event("SessionStart_compact", now=T0 + 101)
        for key in ("state", "detail", "since", "subagents", "subagent_ids", "stop_pending"):
            self.assertEqual(after[key], before[key], key)
        self.assertEqual(self.agent("SubagentStop", "a", now=T0 + 102)["state"], "working")
        self.assertEqual(self.agent("SubagentStop", "b", now=T0 + 103)["state"], "done")

    def test_other_events_keep_the_flag(self):
        self.two_running()
        self.event("Stop", now=T0 + 100)
        for name in ("PreToolUse_Edit", "PostToolUse", "Notification_idle_prompt"):
            with self.subTest(event=name):
                s = self.event(name, now=T0 + 101)
                self.assertEqual((s["stop_pending"], s["subagents"], s["state"]), (True, 2, "working"))

    def test_an_error_ends_the_wait(self):
        self.two_running()
        self.event("Stop", now=T0 + 100)
        s = self.event("StopFailure", now=T0 + 101)
        self.assertEqual((s["state"], s["stop_pending"], s["subagents"]), ("error", False, 2))
        self.agent("SubagentStop", "a", now=T0 + 102)
        s = self.agent("SubagentStop", "b", now=T0 + 103)
        self.assertEqual((s["state"], s["stop_pending"], s["subagents"]), ("error", False, 0))  # the error is not hidden

    def test_a_question_to_you_is_not_hidden_by_the_last_stop(self):
        self.two_running()
        self.event("Stop", now=T0 + 100)
        self.event("PermissionRequest", now=T0 + 101)
        self.agent("SubagentStop", "a", now=T0 + 102)
        s = self.agent("SubagentStop", "b", now=T0 + 103)
        self.assertEqual((s["state"], s["since"], s["stop_pending"], s["subagents"]), ("waiting", T0 + 101, False, 0))

    def test_without_agent_ids_the_count_decides(self):
        def anon(name, now):
            payload = {k: v for k, v in fixture(name).items() if k != "agent_id"}
            self.run_hook(payload, now)
            return self.read()

        self.event("UserPromptSubmit", now=T0)
        anon("SubagentStart", T0 + 1)
        anon("SubagentStart", T0 + 2)
        s = self.event("Stop", now=T0 + 3)
        self.assertEqual((s["state"], s["detail"], s["stop_pending"], s["subagent_ids"]), ("working", "waiting on 2 subagents", True, []))
        self.assertEqual(anon("SubagentStop", T0 + 4)["state"], "working")
        s = anon("SubagentStop", T0 + 5)
        self.assertEqual((s["state"], s["detail"], s["stop_pending"]), ("done", "Finished · 0 m 05 s", False))

    def test_a_stop_for_an_unknown_id_does_not_finish_the_wait(self):
        self.two_running()
        self.event("Stop", now=T0 + 100)
        before = self.session_path().read_bytes()
        self.agent("SubagentStop", "never-started", now=T0 + 101)
        self.assertEqual(self.session_path().read_bytes(), before)

    def test_stops_overlapping_the_lead_stop_all_end_in_done(self):
        # whatever order the lock lets them in, the last event leaves the turn finished, once
        for _ in range(10):
            self.two_running()
            self.run_together([fixture("Stop"), fixture("SubagentStop", agent_id="a"), fixture("SubagentStop", agent_id="b"),
                               fixture("SubagentStop", agent_id="a", stop_hook_active=True)])
            s = self.read()
            self.assertEqual((s["state"], s["subagents"], s["subagent_ids"], s["stop_pending"]), ("done", 0, [], False))
            self.event("SessionStart", now=T0 + 500)

    def leaked(self):
        """A turn whose lead stops while one subagent that never sends its SubagentStop is still listed."""
        self.event("UserPromptSubmit", now=T0)
        self.agent("SubagentStart", "leaked", now=T0 + 1)
        s = self.event("Stop", now=T0 + 100)
        self.assertEqual((s["state"], s["stop_pending"]), ("working", True))

    def test_a_leaked_id_does_not_hold_a_later_stop_forever(self):
        self.event("UserPromptSubmit", now=T0)
        self.agent("SubagentStart", "leaked", now=T0 + 1)
        s = self.event("Stop", now=T0 + 3000)  # still inside the two hours: it may be running
        self.assertEqual((s["state"], s["detail"]), ("working", "waiting on 1 subagent"))
        self.event("UserPromptSubmit", now=T0 + 7000)
        s = self.event("Stop", now=T0 + 7500)  # more than two hours after its start
        self.assertEqual((s["state"], s["detail"], s["subagents"], s["subagent_ids"]), ("done", "Finished · 8 m 20 s", 0, []))
        self.assertEqual(s["stop_pending"], False)

    def test_the_expiry_that_empties_the_set_finishes_a_pending_stop(self):
        self.leaked()
        # the next SubagentStop (an id nobody knows) finds the leaked one expired, and the last one gone
        s = self.agent("SubagentStop", "other", now=T0 + 7500)
        self.assertEqual((s["state"], s["activity"], s["detail"]), ("done", "none", "Finished · 125 m 00 s"))
        self.assertEqual((s["since"], s["subagents"], s["subagent_ids"], s["subagent_started"], s["stop_pending"]),
                         (T0 + 7500, 0, [], [], False))

    def last_stop_with_a_leaked_id(self, now):
        self.event("UserPromptSubmit", now=T0)
        self.agent("SubagentStart", "leaked", now=T0 + 1)
        self.agent("SubagentStart", "b", now=T0 + 6000)
        self.event("Stop", now=T0 + 6100)
        return self.agent("SubagentStop", "b", now=now)

    def test_the_expiry_with_one_live_subagent_left_to_stop(self):
        # b stops while the leaked one has been listed for two hours and a second: nothing is left, the turn ends
        s = self.last_stop_with_a_leaked_id(T0 + 7202)
        self.assertEqual((s["state"], s["subagent_ids"], s["stop_pending"], s["detail"]), ("done", [], False, "Finished · 120 m 02 s"))

    def test_without_the_expiry_the_leaked_id_still_holds_the_wait(self):
        s = self.last_stop_with_a_leaked_id(T0 + 7201)  # exactly two hours: not older than that
        self.assertEqual((s["state"], s["subagent_ids"], s["stop_pending"]), ("working", ["leaked"], True))

    def test_the_time_limit_applies_to_the_wait_too(self):
        ttl = {"CLAWD_SUBAGENT_TTL": "20"}
        self.event("UserPromptSubmit", now=T0)
        self.agent("SubagentStart", "leaked", now=T0 + 1)
        self.event("Stop", now=T0 + 5)
        s = self.agent("SubagentStop", "other", now=T0 + 21, extra=ttl)
        self.assertEqual(s["state"], "working")  # 20 s is not more than 20 s
        s = self.agent("SubagentStop", "other", now=T0 + 22, extra=ttl)
        self.assertEqual((s["state"], s["detail"]), ("done", "Finished · 0 m 22 s"))

    def test_a_tool_event_after_the_expiry_ends_the_wait_without_finishing(self):
        # the lead is evidently working again: its pending Stop is stale, and it is not "done"
        self.leaked()
        s = self.event("PostToolUse", now=T0 + 7500)
        self.assertEqual((s["state"], s["activity"], s["detail"], s["since"]), ("working", "think", "Thinking", T0))
        self.assertEqual((s["subagents"], s["subagent_ids"], s["stop_pending"]), (0, [], False))
        s = self.event("Stop", now=T0 + 7510)
        self.assertEqual((s["state"], s["detail"], s["since"]), ("done", "Finished · 125 m 10 s", T0 + 7510))

    def test_a_new_subagent_after_the_expiry_does_not_inherit_the_stale_wait(self):
        self.leaked()
        s = self.agent("SubagentStart", "fresh", now=T0 + 7500)
        self.assertEqual((s["subagent_ids"], s["stop_pending"], s["state"]), (["fresh"], False, "working"))
        self.assertEqual(s["detail"], "Thinking")  # the "waiting on 1 subagent" of the stale wait is gone
        self.agent("SubagentStop", "fresh", now=T0 + 7501)
        self.assertEqual(self.read()["state"], "working")  # no Stop is waiting for it

    def test_a_stop_on_a_session_that_is_already_done_changes_nothing(self):
        self.event("UserPromptSubmit", now=T0)
        self.event("Stop", now=T0 + 9)
        before = self.session_path().read_bytes()
        s = self.event("Stop", now=T0 + 500)
        self.assertEqual(self.session_path().read_bytes(), before)
        self.assertEqual((s["state"], s["detail"], s["since"], s["turn_started"]), ("done", "Finished · 0 m 09 s", T0 + 9, T0))

    def test_the_leads_own_stop_after_the_last_subagent_stop_changes_nothing(self):
        self.two_running()
        self.event("Stop", now=T0 + 100)
        self.agent("SubagentStop", "a", now=T0 + 110)
        self.agent("SubagentStop", "b", now=T0 + 130)
        before = self.session_path().read_bytes()
        for now in (T0 + 131, T0 + 300):
            s = self.event("Stop", now=now)
            self.assertEqual(self.session_path().read_bytes(), before)
        self.assertEqual((s["state"], s["detail"], s["since"]), ("done", "Finished · 2 m 10 s", T0 + 130))

    def test_a_stop_after_an_idle_prompt_changes_nothing_either(self):
        self.event("UserPromptSubmit", now=T0)
        self.event("Stop", now=T0 + 9)
        self.event("Notification_idle_prompt", now=T0 + 70)
        before = self.session_path().read_bytes()
        self.event("Stop", now=T0 + 80)
        self.assertEqual(self.session_path().read_bytes(), before)

    def test_a_done_stop_still_refreshes_what_belongs_to_the_process(self):
        self.event("UserPromptSubmit", now=T0)
        self.event("Stop", now=T0 + 9)
        s = self.event(
            "Stop", now=T0 + 10, cwd="/tmp/elsewhere/proj",
            extra={"KONSOLE_DBUS_SERVICE": ":1.9", "KONSOLE_DBUS_WINDOW": "/Windows/2", "KONSOLE_DBUS_SESSION": "/Sessions/5"},
        )
        self.assertEqual((s["state"], s["detail"], s["since"]), ("done", "Finished · 0 m 09 s", T0 + 9))
        self.assertEqual((s["cwd"], s["project"], s["host"]), ("/tmp/elsewhere/proj", "proj", "konsole"))

    def test_the_next_turn_ends_with_a_stop_as_usual(self):
        self.event("UserPromptSubmit", now=T0)
        self.event("Stop", now=T0 + 9)
        self.event("Stop", now=T0 + 10)
        self.event("UserPromptSubmit", now=T0 + 100)
        s = self.event("Stop", now=T0 + 160)
        self.assertEqual((s["state"], s["detail"], s["since"]), ("done", "Finished · 1 m 00 s", T0 + 160))
        # and a turn that went on with tools after a Stop ends with a Stop too
        self.event("PostToolUse", now=T0 + 170)
        s = self.event("Stop", now=T0 + 190)
        self.assertEqual((s["state"], s["detail"], s["since"]), ("done", "Finished · 1 m 30 s", T0 + 190))

    def test_a_stop_from_other_states_is_a_stop(self):
        for name in ("StopFailure", "PermissionRequest", "SessionStart"):
            with self.subTest(before=name):
                self.event(name, now=T0)
                s = self.event("Stop", now=T0 + 5)
                self.assertEqual((s["state"], s["since"]), ("done", T0 + 5))

    def test_a_stop_on_a_done_session_with_live_subagents_waits_for_them(self):
        self.event("UserPromptSubmit", now=T0)
        self.event("Stop", now=T0 + 9)
        self.agent("SubagentStart", "a", now=T0 + 20)  # work started without a prompt
        s = self.event("Stop", now=T0 + 30)
        self.assertEqual((s["state"], s["detail"], s["stop_pending"]), ("working", "waiting on 1 subagent", True))

    def test_an_idle_prompt_during_the_wait_keeps_the_session_working(self):
        # Claude Code sends idle_prompt after 60 s without input: the lead has stopped, but its subagents have not
        self.event("UserPromptSubmit", now=T0)
        self.agent("SubagentStart", "a", now=T0 + 1)
        before = self.event("Stop", now=T0 + 10)
        self.assertEqual((before["state"], before["stop_pending"]), ("working", True))
        s = self.event("Notification_idle_prompt", now=T0 + 80)
        for key in ("state", "activity", "detail", "since", "subagents", "subagent_ids", "stop_pending"):
            self.assertEqual(s[key], before[key], key)
        self.assertEqual((s["state"], s["detail"], s["since"]), ("working", "waiting on 1 subagent", T0))
        # the last subagent then ends the turn, once, as it does without the idle prompt
        s = self.agent("SubagentStop", "a", now=T0 + 130)
        self.assertEqual((s["state"], s["detail"], s["since"], s["stop_pending"]), ("done", "Finished · 2 m 10 s", T0 + 130, False))
        self.assertEqual(self.event("Stop", now=T0 + 140)["since"], T0 + 130)  # the lead's own Stop changes nothing

    def test_every_idle_prompt_during_the_wait_is_ignored(self):
        self.two_running()
        before = self.event("Stop", now=T0 + 10)
        for now in (T0 + 70, T0 + 130, T0 + 190):
            self.assertEqual(self.event("Notification_idle_prompt", now=now), before)

    def test_an_idle_prompt_is_still_done_when_nothing_waits_for_subagents(self):
        self.event("UserPromptSubmit", now=T0)
        self.agent("SubagentStart", "a", now=T0 + 1)
        s = self.event("Notification_idle_prompt", now=T0 + 80)  # subagent live, but no Stop is pending
        self.assertEqual((s["state"], s["detail"], s["since"], s["stop_pending"]), ("done", "Waiting for your reply", T0 + 80, False))
        self.event("UserPromptSubmit", now=T0 + 100)
        self.event("Stop", now=T0 + 110)
        self.agent("SubagentStop", "a", now=T0 + 120)
        s = self.event("Notification_idle_prompt", now=T0 + 190)  # nothing running at all
        self.assertEqual((s["state"], s["detail"]), ("done", "Waiting for your reply"))

    def test_an_idle_prompt_after_the_expiry_is_done_again(self):
        self.leaked()
        s = self.event("Notification_idle_prompt", now=T0 + 7500)  # the leaked id is gone: nothing is waited for
        self.assertEqual((s["state"], s["detail"], s["subagents"], s["stop_pending"]), ("done", "Waiting for your reply", 0, False))

    def test_the_waiting_text_follows_the_count(self):
        self.two_running()
        self.assertEqual(self.event("Stop", now=T0 + 10)["detail"], "waiting on 2 subagents")
        s = self.agent("SubagentStart", "c", now=T0 + 11)
        self.assertEqual((s["detail"], s["subagents"], s["since"]), ("waiting on 3 subagents", 3, T0))
        self.assertEqual(self.agent("SubagentStop", "a", now=T0 + 12)["detail"], "waiting on 2 subagents")
        self.assertEqual(self.agent("SubagentStop", "unknown", now=T0 + 13)["detail"], "waiting on 2 subagents")
        self.assertEqual(self.agent("SubagentStop", "b", now=T0 + 14)["detail"], "waiting on 1 subagent")
        s = self.agent("SubagentStop", "c", now=T0 + 15)
        self.assertEqual((s["state"], s["detail"]), ("done", "Finished · 0 m 15 s"))  # not the waiting text

    def test_the_waiting_text_follows_the_count_without_agent_ids(self):
        def anon(name, now):
            self.run_hook({k: v for k, v in fixture(name).items() if k != "agent_id"}, now)
            return self.read()

        self.event("UserPromptSubmit", now=T0)
        anon("SubagentStart", T0 + 1)
        anon("SubagentStart", T0 + 2)
        self.event("Stop", now=T0 + 3)
        self.assertEqual(anon("SubagentStart", T0 + 4)["detail"], "waiting on 3 subagents")
        self.assertEqual(anon("SubagentStop", T0 + 5)["detail"], "waiting on 2 subagents")

    def test_subagent_events_do_not_rewrite_what_the_lead_is_doing(self):
        # after the Stop the lead went on (a tool call): the detail is that tool's, not the waiting text
        self.two_running()
        self.event("Stop", now=T0 + 10)
        self.event("PreToolUse_Edit", now=T0 + 11)
        for name, agent in (("SubagentStart", "c"), ("SubagentStop", "a")):
            s = self.agent(name, agent, now=T0 + 12)
            self.assertEqual((s["state"], s["activity"], s["detail"], s["stop_pending"]), ("working", "write", "Edit · sampler.py", True))

    def test_the_waiting_text_is_not_left_behind_when_the_wait_ends(self):
        # the stale wait is cleared by an event that sets no detail of its own
        for name in ("SubagentStart", "SessionStart_compact"):
            with self.subTest(event=name):
                self.session_path().unlink(missing_ok=True)
                self.leaked()
                s = self.agent(name, "fresh", now=T0 + 7500) if name == "SubagentStart" else self.event(name, now=T0 + 7500)
                self.assertEqual((s["state"], s["detail"], s["stop_pending"]), ("working", "Thinking", False))

    def test_an_error_message_that_starts_like_the_waiting_text_is_left_alone(self):
        self.event("StopFailure", now=T0, last_assistant_message="waiting on the server to answer")
        self.agent("SubagentStart", "a", now=T0 + 1)
        s = self.agent("SubagentStop", "a", now=T0 + 2)
        self.assertEqual((s["state"], s["detail"]), ("error", "waiting on the server to answer"))

    def test_the_status_script_passes_the_new_keys_through(self):
        self.two_running()
        written = self.event("Stop", now=T0 + 100)
        done = subprocess.run([str(ROOT / "bin" / "clawd-status"), "sessions"], capture_output=True, env=self.env(T0 + 101))
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        got = json.loads(done.stdout)["sessions"][0]
        for key in ("state", "detail", "subagents", "subagent_ids", "stop_pending"):
            self.assertEqual(got[key], written[key], key)
        # both subagents are still being briefed, so the lead is in the meeting room; their records are passed on, cleaned
        self.assertEqual((got["state"], got["station"]), ("working", "meeting"))
        self.assertEqual([(a["id"], a["activity"], a["detail"], a["waiting"]) for a in got["agents"]],
                         [("a", "brief", "Briefing", False), ("b", "brief", "Briefing", False)])


class WaitingAgent(HookCase):
    """A prompt that is open belongs to the agent that asked (waiting_agent: its agent_id, "" for the lead). Subagents run
    in the lead's session and their tool events carry its session_id, but also their own agent_id (in captured
    payloads: PreToolUse, PostToolUse and PermissionRequest of a subagent have it, the lead's events do not)."""

    ASK = "Wants to use Write: out.txt"

    def start(self, *ids):
        self.event("UserPromptSubmit", now=T0)
        for i, name in enumerate(ids):
            self.agent("SubagentStart", name, now=T0 + 1 + i)

    def ask(self, agent=None, now=T0 + 10):
        """A PermissionRequest from a subagent (a real captured payload) or, with no agent, from the lead."""
        if agent is None:
            return self.event("PermissionRequest", now=now)
        return self.event("PermissionRequest_Write_subagent", now=now, agent_id=agent)

    def sibling(self, name, agent, now):
        """A tool event of one subagent (the real payloads of PreToolUse and PostToolUse of a subagent's Read)."""
        fixture_name = {"PreToolUse": "PreToolUse_Read_subagent", "PostToolUse": "PostToolUse_Read_subagent"}.get(name, name)
        return self.event(fixture_name, now=now, agent_id=agent) if agent else self.event(fixture_name, now=now)

    def test_the_captured_payloads_of_a_subagent_carry_its_agent_id(self):
        for name in ("PreToolUse_Read_subagent", "PostToolUse_Read_subagent", "PermissionRequest_Write_subagent"):
            data = fixture(name)
            self.assertEqual((data["agent_id"], data["agent_type"]), ("agentfixture0000001", "general-purpose"), name)
        for name in ("PreToolUse_Read", "PostToolUse", "PermissionRequest", "Stop"):
            self.assertNotIn("agent_id", fixture(name), name)  # the lead's own events have none

    def test_the_file_remembers_who_asked(self):
        self.start("a", "b")
        s = self.ask("a")
        self.assertEqual((s["state"], s["detail"], s["waiting_agent"]), ("waiting", self.ASK, "a"))
        s = self.ask(None, now=T0 + 20)
        self.assertEqual((s["state"], s["waiting_agent"]), ("waiting", ""))           # the lead
        s = self.event("Notification_elicitation_dialog", now=T0 + 30)
        self.assertEqual((s["state"], s["waiting_agent"]), ("waiting", ""))
        s = self.event("UserPromptSubmit", now=T0 + 40)
        self.assertEqual((s["state"], s["waiting_agent"]), ("working", None))          # null unless waiting

    def test_waiting_agent_is_null_in_every_other_state(self):
        for name in ("SessionStart", "UserPromptSubmit", "PreToolUse_Edit", "PostToolUse", "Notification_idle_prompt", "Stop", "StopFailure"):
            with self.subTest(event=name):
                self.session_path().unlink(missing_ok=True)
                self.assertIsNone(self.event(name)["waiting_agent"])

    def test_a_siblings_tool_events_do_not_clear_a_subagents_prompt(self):
        self.start("a", "b")
        asked = self.ask("a", now=T0 + 10)
        for i, (name, agent) in enumerate([("PreToolUse", "b"), ("PostToolUse", "b"), ("PostToolUseFailure", "b"),
                                           ("PermissionDenied", "b"), ("PreToolUse", "b"), ("PostToolUse", None),
                                           ("PreToolUse_Edit", None), ("PostToolUseFailure", None), ("PermissionDenied", None)]):
            with self.subTest(event=name, agent=agent):
                s = self.sibling(name, agent, T0 + 11 + i)
                self.assertEqual((s["state"], s["activity"], s["detail"], s["since"], s["waiting_agent"]),
                                 ("waiting", "none", self.ASK, T0 + 10, "a"))
                self.assertEqual((s["subagents"], s["subagent_ids"]), (2, ["a", "b"]))
        self.assertEqual(asked["waiting_agent"], "a")

    def test_the_asker_own_next_event_clears_it(self):
        for name in ("PreToolUse", "PostToolUse", "PostToolUseFailure", "PermissionDenied"):
            with self.subTest(event=name):
                self.session_path().unlink(missing_ok=True)
                self.start("a", "b")
                self.ask("a", now=T0 + 10)
                self.sibling("PostToolUse", "b", T0 + 11)       # a sibling meanwhile: still waiting
                s = self.sibling(name, "a", T0 + 12)
                self.assertEqual((s["state"], s["since"], s["waiting_agent"]), ("working", T0 + 12, None))
                # the lead is simply working: what the subagent runs is in its record, not in the lead's detail
                self.assertEqual(s["detail"], "Thinking")

    def test_a_subagents_tool_events_do_not_clear_the_leads_prompt(self):
        self.start("a")
        self.ask(None, now=T0 + 10)
        for i, name in enumerate(("PreToolUse", "PostToolUse", "PostToolUseFailure", "PermissionDenied")):
            with self.subTest(event=name):
                s = self.sibling(name, "a", T0 + 11 + i)
                self.assertEqual((s["state"], s["detail"], s["waiting_agent"]), ("waiting", "Wants to run Bash: touch /tmp/claude_denied_probe_file", ""))
        s = self.event("PostToolUse", now=T0 + 20)             # the lead's own
        self.assertEqual((s["state"], s["waiting_agent"]), ("working", None))

    def test_a_prompt_ends_at_a_new_prompt_a_failure_or_a_new_session(self):
        for name, state in (("UserPromptSubmit", "working"), ("StopFailure", "error"), ("SessionStart", "ready")):
            with self.subTest(event=name):
                self.session_path().unlink(missing_ok=True)
                self.start("a", "b")
                self.ask("a", now=T0 + 10)
                s = self.event(name, now=T0 + 20)
                self.assertEqual((s["state"], s["waiting_agent"]), (state, None))

    def test_the_leads_stop_ends_the_leads_own_prompt(self):
        self.event("UserPromptSubmit", now=T0)
        self.ask(None, now=T0 + 10)
        s = self.event("Stop", now=T0 + 20)
        self.assertEqual((s["state"], s["detail"], s["waiting_agent"]), ("done", "Finished · 0 m 20 s", None))

    def test_the_leads_stop_leaves_a_listed_subagents_prompt_open(self):
        self.start("a", "b")
        self.ask("a", now=T0 + 10)
        s = self.event("Stop", now=T0 + 20)
        self.assertEqual((s["state"], s["detail"], s["since"], s["waiting_agent"]), ("waiting", self.ASK, T0 + 10, "a"))
        self.assertEqual((s["stop_pending"], s["subagents"]), (True, 2))
        s = self.event("Stop", now=T0 + 21)                      # the lead fires Stop twice in real runs
        self.assertEqual((s["state"], s["stop_pending"], s["waiting_agent"]), ("waiting", True, "a"))
        # b ends: a's prompt is still the thing to look at
        s = self.agent("SubagentStop", "b", now=T0 + 30)
        self.assertEqual((s["state"], s["subagents"], s["stop_pending"], s["waiting_agent"]), ("waiting", 1, True, "a"))
        # a answered and ended: the turn is over
        s = self.agent("SubagentStop", "a", now=T0 + 40)
        self.assertEqual((s["state"], s["detail"], s["subagents"], s["stop_pending"], s["waiting_agent"]),
                         ("done", "Finished · 0 m 40 s", 0, False, None))

    def test_the_askers_subagent_stop_ends_its_prompt(self):
        self.start("a", "b")
        self.ask("a", now=T0 + 10)
        self.agent("SubagentStop", "b", now=T0 + 11)              # a sibling's stop: nothing changes
        self.assertEqual(self.read()["state"], "waiting")
        s = self.agent("SubagentStop", "a", now=T0 + 12)           # the asker is gone and so is its prompt
        self.assertEqual((s["state"], s["detail"], s["since"], s["waiting_agent"], s["subagents"]), ("working", "Thinking", T0 + 12, None, 0))

    def test_a_second_stop_for_the_asker_changes_nothing(self):
        self.start("a", "b")
        self.ask("a", now=T0 + 10)
        self.agent("SubagentStop", "a", now=T0 + 12)
        s = self.agent("SubagentStop", "a", now=T0 + 13, stop_hook_active=True)
        self.assertEqual((s["state"], s["since"]), ("working", T0 + 12))

    def test_an_asker_that_is_not_listed_is_cleared_by_any_event(self):
        # a subagent the hook never saw start (or one that expired) cannot be waited for
        self.start("b")
        s = self.ask("ghost", now=T0 + 10)
        self.assertEqual((s["state"], s["waiting_agent"]), ("waiting", "ghost"))
        s = self.sibling("PostToolUse", "b", T0 + 11)
        self.assertEqual((s["state"], s["waiting_agent"]), ("working", None))

    def test_an_asker_that_expired_no_longer_holds_the_prompt(self):
        self.start("a")
        self.ask("a", now=T0 + 10)
        s = self.event("PostToolUse", now=T0 + 7300)               # the asker was silent for over two hours: gone
        self.assertEqual((s["state"], s["subagents"], s["waiting_agent"]), ("working", 0, None))

    def test_a_file_from_the_old_hook_is_cleared_by_any_event_as_before(self):
        # files written before this field: no waiting_agent, so nobody is known to be the asker
        self.start("a")
        self.ask(None, now=T0 + 10)
        doc = self.read()
        del doc["waiting_agent"]
        doc["something_new_in_the_future"] = {"x": 1}
        self.session_path().write_text(json.dumps(doc))
        s = self.sibling("PostToolUse", "a", T0 + 11)
        self.assertEqual((s["state"], s["waiting_agent"]), ("working", None))
        self.assertNotIn("something_new_in_the_future", s)
        # and a prompt kept by a notification stays "unknown" rather than becoming somebody's
        self.session_path().write_text(json.dumps({k: v for k, v in doc.items() if k != "waiting_agent"}))
        s = self.event("Notification_permission_prompt", now=T0 + 12)
        self.assertEqual((s["state"], s["waiting_agent"]), ("waiting", ""))
        for bad in (7, ["a"], {"a": 1}, True):
            with self.subTest(waiting_agent=bad):
                self.session_path().write_text(json.dumps({**doc, "waiting_agent": bad}))
                s = self.sibling("PostToolUse", "a", T0 + 13)
                self.assertEqual((s["state"], s["waiting_agent"]), ("working", None))

    def test_the_permission_prompt_notification_keeps_the_asker(self):
        self.start("a")
        self.ask("a", now=T0 + 10)
        s = self.event("Notification_permission_prompt", now=T0 + 16)   # about six seconds later, from no agent
        self.assertEqual((s["state"], s["detail"], s["since"], s["waiting_agent"]), ("waiting", self.ASK, T0 + 10, "a"))
        self.session_path().unlink()
        s = self.event("Notification_permission_prompt", now=T0 + 20)   # with no request before it: the lead's
        self.assertEqual((s["state"], s["waiting_agent"]), ("waiting", ""))

    def test_a_newer_prompt_belongs_to_its_own_asker(self):
        self.start("a", "b")
        self.ask("a", now=T0 + 10)
        s = self.ask("b", now=T0 + 11)
        self.assertEqual((s["state"], s["waiting_agent"], s["since"]), ("waiting", "b", T0 + 10))
        self.assertEqual(self.sibling("PostToolUse", "a", T0 + 12)["state"], "waiting")   # a is a sibling now
        self.assertEqual(self.sibling("PostToolUse", "b", T0 + 13)["state"], "working")

    def test_other_events_leave_the_prompt_and_its_asker_alone(self):
        self.start("a", "b")
        before = self.ask("a", now=T0 + 10)
        for name, kwargs in (("SubagentStart", {"agent_id": "c"}), ("SubagentStop", {"agent_id": "b"}),
                             ("SessionStart_compact", {}), ("Notification_idle_prompt", {})):
            with self.subTest(event=name):
                s = self.event(name, now=T0 + 11, **kwargs)
                self.assertEqual((s["state"], s["detail"], s["since"], s["waiting_agent"]), ("waiting", self.ASK, T0 + 10, "a"))
        self.assertEqual(before["waiting_agent"], "a")

    def test_subagent_events_during_a_prompt_are_one_jq_run_each_and_leave_no_temp_files(self):
        self.start("a", "b")
        self.ask("a", now=T0 + 10)
        self.sibling("PostToolUse", "b", T0 + 11)
        self.assertEqual(sorted(p.name for p in self.sessions.iterdir()), [f".{SID}.lock", f"{SID}.json"])

    def test_overlapping_sibling_events_do_not_lose_the_prompt(self):
        for _ in range(5):
            self.session_path().unlink(missing_ok=True)
            self.start("a", "b")
            self.ask("a", now=T0 + 10)
            self.run_together([fixture("PreToolUse_Read_subagent", agent_id="b"), fixture("PostToolUse_Read_subagent", agent_id="b"),
                               fixture("PreToolUse_Read_subagent", agent_id="b"), fixture("PostToolUse_Read_subagent", agent_id="b")])
            s = self.read()
            self.assertEqual((s["state"], s["waiting_agent"], s["detail"]), ("waiting", "a", self.ASK))


class IdlePrompt(HookCase):
    """idle_prompt (Claude Code: 60 s without input) never downgrades a prompt that is open and never ends a Stop that is
    waiting for subagents that still run."""

    def test_a_prompt_that_is_open_stays_open(self):
        for opener in ("PermissionRequest", "Notification_permission_prompt", "Notification_elicitation_dialog"):
            with self.subTest(opener=opener):
                self.session_path().unlink(missing_ok=True)
                self.event("UserPromptSubmit", now=T0)
                before = self.event(opener, now=T0 + 5)
                for now in (T0 + 65, T0 + 125):
                    s = self.event("Notification_idle_prompt", now=now)
                    self.assertEqual(s, before)

    def test_a_pending_stop_with_a_prompt_from_a_subagent_is_not_ended(self):
        # the sequence: Stop with a live subagent, that subagent's PermissionRequest, then idle_prompt
        self.event("UserPromptSubmit", now=T0)
        self.agent("SubagentStart", "a", now=T0 + 1)
        self.event("Stop", now=T0 + 5)
        asked = self.event("PermissionRequest_Write_subagent", now=T0 + 10, agent_id="a")
        self.assertEqual((asked["state"], asked["stop_pending"]), ("waiting", True))
        for now in (T0 + 70, T0 + 130):
            self.assertEqual(self.event("Notification_idle_prompt", now=now), asked)
        # the asker finishes: the pending Stop is over, once
        s = self.agent("SubagentStop", "a", now=T0 + 140)
        self.assertEqual((s["state"], s["detail"], s["stop_pending"], s["waiting_agent"]), ("done", "Finished · 2 m 20 s", False, None))

    def test_a_pending_stop_with_a_prompt_from_the_lead_is_not_ended(self):
        self.event("UserPromptSubmit", now=T0)
        self.agent("SubagentStart", "a", now=T0 + 1)
        self.event("Stop", now=T0 + 5)
        asked = self.event("PermissionRequest", now=T0 + 10)
        self.assertEqual(self.event("Notification_idle_prompt", now=T0 + 70), asked)
        s = self.agent("SubagentStop", "a", now=T0 + 80)
        self.assertEqual((s["state"], s["stop_pending"], s["subagents"]), ("waiting", False, 0))   # the question is still there

    def test_an_idle_prompt_after_an_error_is_unchanged(self):
        self.event("StopFailure", now=T0)
        s = self.event("Notification_idle_prompt", now=T0 + 60)
        self.assertEqual((s["state"], s["detail"]), ("done", "Waiting for your reply"))


class Since(HookCase):
    def test_since_only_changes_with_state(self):
        self.assertEqual(self.event("PreToolUse_Edit", now=T0)["since"], T0)
        self.assertEqual(self.event("PreToolUse_Edit", now=T0 + 2)["since"], T0)
        self.assertEqual(self.event("PostToolUse", now=T0 + 3)["since"], T0)
        s = self.event("Stop", now=T0 + 10)
        self.assertEqual((s["state"], s["since"]), ("done", T0 + 10))
        s = self.event("Notification_idle_prompt", now=T0 + 20)  # done stays done
        self.assertEqual((s["state"], s["since"]), ("done", T0 + 10))
        s = self.event("UserPromptSubmit", now=T0 + 30)
        self.assertEqual((s["state"], s["since"], s["turn_started"]), ("working", T0 + 30, T0 + 30))

    def test_since_uses_the_real_clock(self):
        self.run_hook(fixture("SessionStart"), now=None)
        self.assertLess(abs(self.read()["since"] - time.time()), 5)

    def test_turn_started_is_kept_until_the_next_prompt(self):
        self.event("UserPromptSubmit", now=T0)
        self.assertEqual(self.event("PreToolUse_Edit", now=T0 + 5)["turn_started"], T0)
        self.assertEqual(self.event("Stop", now=T0 + 9)["turn_started"], T0)
        self.assertEqual(self.event("UserPromptSubmit", now=T0 + 50)["turn_started"], T0 + 50)


class Account(HookCase):
    def write_accounts(self, data):
        (self.config / "accounts.json").write_text(json.dumps(data))

    def account(self, **extra):
        return self.event("SessionStart", extra=extra)["account"]

    def test_account_from_config_dir(self):
        work = {"label": "Work", "color": "#5aa9e6"}
        personal = {"label": "Personal", "color": "#ffe08a"}
        work_dir = self.tmp / "work-config"
        self.write_accounts({str(work_dir): work, "~/.claude": personal})
        self.assertEqual(self.account(CLAUDE_CONFIG_DIR=str(work_dir)), work)
        self.assertEqual(self.account(), personal)  # unset: the ~/.claude entry
        self.assertEqual(self.account(CLAUDE_CONFIG_DIR=str(self.tmp / "elsewhere")), OTHER)

    def test_tilde_and_trailing_slash(self):
        work = {"label": "Work", "color": "#5aa9e6"}
        self.write_accounts({"~/.claude-work": work})
        self.assertEqual(self.account(CLAUDE_CONFIG_DIR=f"{self.home}/.claude-work"), work)
        self.assertEqual(self.account(CLAUDE_CONFIG_DIR=f"{self.home}/.claude-work/"), work)
        self.assertEqual(self.account(), OTHER)

    def test_missing_or_broken_accounts_file(self):
        self.assertEqual(self.account(), OTHER)
        (self.config / "accounts.json").write_text("{not json")
        self.assertEqual(self.account(), OTHER)
        (self.config / "accounts.json").write_text("[]")
        self.assertEqual(self.account(), OTHER)


class Host(HookCase):
    def host(self, **extra):
        s = self.event("SessionStart", extra=extra)
        return s["host"], s["konsole"]

    def test_host(self):
        konsole = {"service": ":1.67", "window": "/Windows/1", "session": "/Sessions/3"}
        self.assertEqual(
            self.host(KONSOLE_DBUS_SERVICE=":1.67", KONSOLE_DBUS_WINDOW="/Windows/1", KONSOLE_DBUS_SESSION="/Sessions/3"),
            ("konsole", konsole),
        )
        self.assertEqual(self.host(TERM_PROGRAM="vscode"), ("code", None))
        self.assertEqual(self.host(CLAUDE_CODE_ENTRYPOINT="claude-vscode"), ("code", None))
        self.assertEqual(self.host(CLAUDE_CODE_ENTRYPOINT="claude-desktop"), ("desktop", None))
        self.assertEqual(self.host(CLAUDE_CODE_ENTRYPOINT="cli"), ("other", None))
        self.assertEqual(self.host(), ("other", None))

    def test_the_hosting_app_wins_over_inherited_konsole_variables(self):
        # a VS Code or desktop app started from a Konsole tab inherits that tab's variables
        konsole = {"KONSOLE_DBUS_SERVICE": ":1.67", "KONSOLE_DBUS_WINDOW": "/Windows/1", "KONSOLE_DBUS_SESSION": "/Sessions/3"}
        self.assertEqual(self.host(TERM_PROGRAM="vscode", **konsole), ("code", None))
        self.assertEqual(self.host(CLAUDE_CODE_ENTRYPOINT="claude-desktop", **konsole), ("desktop", None))


class Robustness(HookCase):
    def test_bad_stdin(self):
        self.event("PreToolUse_Edit")
        before = self.session_path().read_bytes()
        cut_off = json.dumps(fixture("Stop"))[:-25]  # killed mid-write: this session's id, no closing brace
        for bad in ("", "{", "[]", "null", '"text"', "{}", '{"session_id": "x"', cut_off, b"\xff\xfe\x00"):
            with self.subTest(stdin=bad[:30]):
                done = self.run_raw(bad)
                self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""))
                self.assertEqual(self.session_path().read_bytes(), before)
        # a broken payload that still names a session (`{"session_id": "x"`) may leave an empty lock file, nothing else
        self.assertEqual(sorted(p.name for p in self.sessions.iterdir() if not p.name.endswith(".lock")), [f"{SID}.json"])

    def test_a_damaged_session_file_is_replaced(self):
        self.sessions.mkdir()
        self.session_path().write_text("{broken")
        s = self.event("PreToolUse_Edit")
        self.assertEqual((s["state"], s["since"], s["subagents"]), ("working", T0, 0))

    def test_hostile_session_ids_write_nothing(self):
        for sid in ("../../evil", "a/b", "", ".hidden name", "x" * 300):
            with self.subTest(sid=sid[:20]):
                self.run_hook({**fixture("SessionStart"), "session_id": sid})
        found = [p for p in self.tmp.rglob("*") if p.is_file()]
        self.assertEqual(found, [])

    def test_awkward_strings(self):
        cwd = '/tmp/a "b"\n c/é'
        command = "echo \"quoted\" 'single'\n" + "x" * 500
        for name, tool_input in (("PreToolUse_Bash", {"command": command}), ("PermissionRequest", {"command": command})):
            with self.subTest(event=name):
                self.run_hook({**fixture(name), "cwd": cwd, "tool_input": tool_input})
                s = json.loads(self.session_path().read_text(encoding="utf-8"))
                self.assertEqual(s["cwd"], cwd)
                self.assertEqual(s["project"], "é")
                self.assertNotRegex(s["detail"], r"[\x00-\x1f\x7f\u2028\u2029]")
                self.assertLessEqual(len(s["detail"]), 80)
                self.assertEqual(len(s["detail"]), 80)  # the 500-char command was cut, not dropped
        error = "boom \"x\"\nsecond line\t" + "é" * 200
        self.run_hook({**fixture("StopFailure"), "last_assistant_message": error})
        s = self.read()
        self.assertNotRegex(s["detail"], r"[\x00-\x1f\x7f]")
        self.assertLessEqual(len(s["detail"]), 80)

    def test_stdin_may_be_a_socket(self):
        # Claude Code is Node, and Node gives a child's stdio as socketpairs, which /dev/stdin cannot reopen
        for payload in (fixture("PreToolUse_Edit"), {**fixture("PostToolUse"), "tool_response": "x" * 100_000}):
            a, b = socket.socketpair()
            with a, b:
                a.sendall(json.dumps(payload).encode())
                a.shutdown(socket.SHUT_WR)
                done = subprocess.run([str(HOOK)], stdin=b, capture_output=True, env=self.env())
            self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""))
            self.assertEqual(self.read()["state"], "working")
            self.session_path().unlink()

    def test_big_payload_leaves_tmp_alone(self):
        # A here-string over ~64 KB is backed by a file in $TMPDIR: outside the state folder, and a lost
        # update if that disk is full. bash unlinks the file as soon as it opens it, so looking in the folder
        # afterwards proves nothing; a jq wrapper records what its stdin is instead (a pipe, or a file).
        tmpdir = self.tmp / "tmpdir"
        tmpdir.mkdir()
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        probe = self.tmp / "jq-stdin"
        wrapper = bin_dir / "jq"
        wrapper.write_text(f'#!/bin/bash\nreadlink /proc/$$/fd/0 >> "{probe}"\nexec "{shutil.which("jq")}" "$@"\n')
        wrapper.chmod(0o755)
        path = f"{bin_dir}:{os.environ['PATH']}"
        big = {**fixture("PostToolUse"), "tool_response": "x" * 150_000}
        self.assertGreater(len(json.dumps(big)), 100_000)
        for payload in (fixture("PreToolUse_Edit"), big):
            self.run_hook(payload, TMPDIR=str(tmpdir), PATH=path)
            self.assertEqual(self.read()["state"], "working")
            self.session_path().unlink()
        self.assertEqual(list(tmpdir.iterdir()), [])
        stdin_kinds = probe.read_text().splitlines()
        self.assertEqual(len(stdin_kinds), 2)
        for kind in stdin_kinds:
            self.assertTrue(kind.startswith("pipe:"), kind)

    def test_big_payload(self):
        # tool_response can be megabytes: the payload must not travel as a command-line argument
        big = {"type": "text", "file": {"content": "line\n" * 400_000}}
        self.run_hook({**fixture("PostToolUse"), "tool_response": big})
        self.assertEqual(self.read()["state"], "working")

    def test_silent_and_zero(self):
        for path in sorted(FIXTURES.glob("*.json")):
            payload = json.loads(path.read_text())
            with self.subTest(fixture=path.name, state_dir="ok"):
                self.run_hook(payload)
            with self.subTest(fixture=path.name, state_dir="unwritable"):
                self.run_hook(payload, CLAWD_STATE_DIR="/dev/null/state")

    def test_unwritable_state_dir_writes_nothing_elsewhere(self):
        # a regular file where the state folder's parent should be: mkdir cannot succeed, even as root
        blocker = self.tmp / "blocker"
        blocker.write_text("not a folder")
        for name in ("SessionStart", "PreToolUse_Edit", "SubagentStart", "Stop", "SessionEnd"):
            self.run_hook(fixture(name), CLAWD_STATE_DIR=str(blocker / "state"))
        self.assertEqual(blocker.read_text(), "not a folder")
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["blocker", "config", "home", "state"])
        self.assertEqual([list(d.iterdir()) for d in (self.state, self.config, self.home)], [[], [], []])

    def test_file_is_private(self):
        self.event("SessionStart")
        self.assertEqual(self.session_path().stat().st_mode & 0o077, 0)


if __name__ == "__main__":
    unittest.main()
