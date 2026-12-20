"""Tests for the history side of bin/clawd-status: `clawd-status history` (the timelines of the live sessions, the sessions
that ended in the last 24 h, and the housekeeping it does) and the end marker `clawd-status sessions` writes for a session
whose process died without a SessionEnd.

Every run uses temp state, config and home folders; the history files are written by the tests, in the format the hook
writes (see tests/test_hook_history.py).
"""
import fcntl
import json
import os
import stat
import subprocess
import threading
import time
import unittest

from tests.test_status import SID, STATUS, StatusCase, T0, sid

DAY = 86400
OTHER = {"label": "Other", "color": "#c8ced4"}
WORK = {"label": "Work", "color": "#5aa9e6"}
PERSONAL = {"label": "Personal", "color": "#ffe08a"}
EMPTY_DOC = {"enabled": True, "now": T0, "since": T0 - DAY, "live": [], "ended": [], "ended_count": 0}
ZERO = {"ready": 0, "working": 0, "waiting": 0, "done": 0, "error": 0}


def line(t, state, detail=None, project="work", account=OTHER, activity="none", **extra):
    """One history line, as the hook writes it."""
    doc = {"t": t, "state": state, "activity": activity, "detail": detail if detail is not None else state.capitalize(),
           "project": project, "account": account}
    doc.update(extra)
    return doc


def totals(**seconds):
    return {**ZERO, **seconds}


class HistoryCase(StatusCase):
    @property
    def history(self):
        return self.state / "history"

    def history_path(self, sid_=SID):
        return self.history / f"{sid_}.jsonl"

    def write_history(self, lines, sid_=SID, raw=None):
        """Writes the file of a session: `lines` are dicts (or ready-made strings), `raw` replaces the whole text."""
        self.history.mkdir(exist_ok=True)
        text = raw if raw is not None else "".join((l if isinstance(l, str) else json.dumps(l)) + "\n" for l in lines)
        self.history_path(sid_).write_text(text, encoding="utf-8", errors="surrogateescape")

    def lines_of(self, sid_=SID):
        return [json.loads(l) for l in self.history_path(sid_).read_text().splitlines() if l.strip()]

    def live_entry(self, doc, sid_=SID):
        found = [e for e in doc["live"] if e["session_id"] == sid_]
        self.assertEqual(len(found), 1, f"{sid_} in {[e['session_id'] for e in doc['live']]}")
        return found[0]

    def ended_ids(self, doc):
        return [e["session_id"] for e in doc["ended"]]

    def exited_pid(self):
        child = subprocess.Popen(["true"])
        child.wait()
        return child.pid


class Shape(HistoryCase):
    def test_nothing_recorded_is_an_empty_document(self):
        self.assertEqual(self.doc("history"), EMPTY_DOC)
        self.history.mkdir()
        self.assertEqual(self.doc("history"), EMPTY_DOC)
        self.assertEqual(list(self.doc("history")), ["enabled", "now", "since", "live", "ended", "ended_count"])

    def test_the_status_of_a_live_session_with_its_timeline(self):
        self.write_session(SID, state="done", since=T0 - 100)
        self.write_history([
            line(T0 - 1000, "ready", "New session"),
            line(T0 - 900, "working", "Thinking", prev_detail="New session"),
            line(T0 - 600, "waiting", "Wants to run Bash: git push", prev_detail="Edit · index.md"),
            line(T0 - 500, "working", "Thinking", prev_detail="Wants to run Bash: git push"),
            line(T0 - 100, "done", "Finished · 6 m 40 s", prev_detail="Read · README.md"),
        ])
        doc = self.doc("history")
        self.assertEqual(doc["ended"], [])
        entry = self.live_entry(doc)
        self.assertEqual(set(entry), {"session_id", "project", "account", "started_at", "clipped", "segments", "totals"})
        self.assertEqual((entry["project"], entry["account"], entry["started_at"], entry["clipped"]), ("work", OTHER, T0 - 1000, False))
        self.assertEqual(entry["segments"], [
            {"state": "ready", "from": T0 - 1000, "to": T0 - 900, "detail": "New session"},
            {"state": "working", "from": T0 - 900, "to": T0 - 600, "detail": "Edit · index.md"},   # how it ended, not how it began
            {"state": "waiting", "from": T0 - 600, "to": T0 - 500, "detail": "Wants to run Bash: git push"},
            {"state": "working", "from": T0 - 500, "to": T0 - 100, "detail": "Read · README.md"},
            {"state": "done", "from": T0 - 100, "to": None, "detail": "Finished · 6 m 40 s"},   # the open one runs to now
        ])
        self.assertEqual(entry["totals"], totals(ready=100, working=700, waiting=100, done=100))

    def test_the_open_segment_counts_up_to_now(self):
        self.write_session(SID, state="working")
        self.write_history([line(T0 - 70, "working", "Thinking")])
        entry = self.live_entry(self.doc("history"))
        self.assertEqual(entry["segments"], [{"state": "working", "from": T0 - 70, "to": None, "detail": "Thinking"}])
        self.assertEqual(entry["totals"], totals(working=70))
        self.assertEqual(self.live_entry(self.doc("history", now=T0 + 30))["totals"], totals(working=100))

    def test_a_working_segment_shows_what_it_ended_with_and_the_others_what_they_began_with(self):
        self.write_session(SID, state="done")
        self.write_history([
            line(T0 - 50, "done", "Finished · 1 m 00 s"),
            line(T0 - 40, "working", "Thinking", prev_detail="Waiting for your reply"),   # the idle prompt changed the done detail
            line(T0 - 30, "done", "Finished · 0 m 10 s", prev_detail="Edit · a.py"),
        ])
        details = [(s["state"], s["detail"]) for s in self.live_entry(self.doc("history"))["segments"]]
        self.assertEqual(details, [("done", "Finished · 1 m 00 s"), ("working", "Edit · a.py"), ("done", "Finished · 0 m 10 s")])

    def test_a_working_segment_without_prev_detail_keeps_its_own(self):
        self.write_session(SID, state="done")
        self.write_history([line(T0 - 50, "working", "Thinking"), line(T0 - 10, "done", "Finished")])
        self.assertEqual(self.live_entry(self.doc("history"))["segments"][0]["detail"], "Thinking")

    def test_the_account_and_project_come_from_the_newest_line(self):
        self.write_session(SID, state="working")
        self.write_history([line(T0 - 50, "ready", project="old", account=WORK), line(T0 - 40, "working", project="new", account=PERSONAL)])
        entry = self.live_entry(self.doc("history"))
        self.assertEqual((entry["project"], entry["account"]), ("new", PERSONAL))

    def test_live_sessions_are_listed_by_their_start(self):
        for n, started in ((1, 300), (2, 900), (3, 100)):
            self.write_session(sid(n), state="working")
            self.write_history([line(T0 - started, "working", "Thinking")], sid(n))
        self.assertEqual([e["session_id"] for e in self.doc("history")["live"]], [sid(2), sid(1), sid(3)])

    def test_a_live_session_without_a_history_file_is_simply_not_there(self):
        self.write_session(SID, state="working")
        self.assertEqual(self.doc("history"), EMPTY_DOC)

    def test_the_document_is_one_line_with_nothing_on_stderr(self):
        self.write_session(SID, state="working")
        self.write_history([line(T0 - 50, "working", "Thinking \u2028 and \x1b[31m escapes\ttoo")])
        done = self.run_status("history")
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        self.assertEqual(done.stdout.count(b"\n"), 1)
        self.assertEqual(json.loads(done.stdout)["live"][0]["segments"][0]["detail"], "Thinking and [31m escapes too")

    def test_details_are_cut_to_80_characters_whatever_the_file_says(self):
        self.write_session(SID, state="working")
        self.write_history([line(T0 - 50, "working", "x" * 500)])
        detail = self.live_entry(self.doc("history"))["segments"][0]["detail"]
        self.assertEqual(len(detail), 80)
        self.assertTrue(detail.endswith("…"))

    def test_an_account_that_is_not_a_label_and_a_colour_is_other(self):
        self.write_session(SID, state="working")
        for account in ("Work", {"label": "Work"}, {"label": "Work", "color": "red"}, {"label": 5, "color": "#112233"}, None):
            with self.subTest(account=account):
                self.write_history([line(T0 - 50, "working", account=account)])
                self.assertEqual(self.live_entry(self.doc("history"))["account"], OTHER)


class Segments(HistoryCase):
    def test_neighbouring_lines_of_one_state_are_one_segment(self):
        self.write_session(SID, state="working")
        self.write_history([line(T0 - 90, "working", "Thinking"), line(T0 - 60, "working", "Thinking", prev_detail="Edit · a.py"),
                            line(T0 - 30, "waiting", "Wants to run Bash: ls", prev_detail="Read · b.py")])
        segments = self.live_entry(self.doc("history"))["segments"]
        self.assertEqual([(s["state"], s["from"], s["to"]) for s in segments], [("working", T0 - 90, T0 - 30), ("waiting", T0 - 30, None)])
        self.assertEqual(segments[0]["detail"], "Read · b.py")

    def test_the_oldest_segments_are_merged_when_there_are_too_many(self):
        self.write_session(SID, state="working")
        states = ["working", "waiting"]
        lines = [line(T0 - 1000 + 10 * i, states[i % 2], "Thinking" if i % 2 == 0 else "Wants to run Bash: ls") for i in range(100)]
        self.write_history(lines)
        entry = self.live_entry(self.doc("history", CLAWD_HISTORY_MAX_SEGMENTS="10"))
        segments = entry["segments"]
        self.assertEqual(len(segments), 10)
        first, rest = segments[0], segments[1:]
        self.assertEqual((first["state"], first["n"], first["from"], first["to"], first["detail"]), ("mixed", 91, T0 - 1000, T0 - 1000 + 910, "91 earlier changes"))
        self.assertEqual([s["from"] for s in rest], [T0 - 1000 + 10 * i for i in range(91, 100)])
        self.assertEqual(rest[-1]["to"], None)
        self.assertTrue(all("n" not in s for s in rest))
        # what the merged part held is not lost from the totals
        self.assertEqual(sum(entry["totals"].values()), 1000)
        self.assertEqual((entry["totals"]["working"], entry["totals"]["waiting"]), (500, 500))

    def test_the_default_cap_is_48_segments(self):
        self.write_session(SID, state="working")
        self.write_history([line(T0 - 1000 + 5 * i, ("working", "waiting")[i % 2]) for i in range(120)])
        self.assertEqual(len(self.live_entry(self.doc("history"))["segments"]), 48)

    def test_up_to_the_cap_nothing_is_merged(self):
        self.write_session(SID, state="working")
        self.write_history([line(T0 - 1000 + 5 * i, ("working", "waiting")[i % 2]) for i in range(48)])
        segments = self.live_entry(self.doc("history"))["segments"]
        self.assertEqual((len(segments), segments[0]["state"]), (48, "working"))

    def test_a_cap_below_two_is_two(self):
        self.write_session(SID, state="working")
        self.write_history([line(T0 - 100 + 5 * i, ("working", "waiting")[i % 2]) for i in range(10)])
        segments = self.live_entry(self.doc("history", CLAWD_HISTORY_MAX_SEGMENTS="0"))["segments"]
        self.assertEqual([s["state"] for s in segments], ["mixed", "waiting"])

    def test_a_clock_that_went_backwards_does_not_make_a_negative_segment(self):
        self.write_session(SID, state="done")
        self.write_history([line(T0 - 100, "working"), line(T0 - 300, "waiting"), line(T0 - 50, "done")])
        for s in self.live_entry(self.doc("history"))["segments"]:
            self.assertTrue(s["to"] is None or s["to"] >= s["from"], s)

    def test_a_session_that_ended_and_was_resumed_shows_only_the_new_life(self):
        self.write_session(SID, state="working")
        self.write_history([
            line(T0 - 5000, "ready"), line(T0 - 4900, "working"), line(T0 - 4000, "ended", "Session ended", prev_detail="Thinking"),
            line(T0 - 200, "ready", "New session"), line(T0 - 100, "working", "Thinking"),
        ])
        doc = self.doc("history")
        entry = self.live_entry(doc)
        self.assertEqual([s["state"] for s in entry["segments"]], ["ready", "working"])
        self.assertEqual(entry["started_at"], T0 - 200)
        self.assertEqual(doc["ended"], [])


class Window(HistoryCase):
    def test_since_cuts_the_timeline_there(self):
        self.write_session(SID, state="done")
        self.write_history([line(T0 - 1000, "ready"), line(T0 - 800, "working"), line(T0 - 300, "waiting"), line(T0 - 100, "done")])
        entry = self.live_entry(self.doc("history", "--since", str(T0 - 400)))
        self.assertEqual([(s["state"], s["from"], s["to"]) for s in entry["segments"]],
                         [("working", T0 - 400, T0 - 300), ("waiting", T0 - 300, T0 - 100), ("done", T0 - 100, None)])
        self.assertEqual(entry["totals"], totals(working=100, waiting=200, done=100))
        self.assertTrue(entry["clipped"])
        self.assertEqual(entry["started_at"], T0 - 1000)

    def test_the_default_window_is_the_last_24_hours(self):
        self.write_session(SID, state="working")
        self.write_history([line(T0 - 3 * DAY, "ready"), line(T0 - DAY - 600, "working"), line(T0 - 600, "waiting")])
        doc = self.doc("history")
        self.assertEqual(doc["since"], T0 - DAY)
        entry = self.live_entry(doc)
        self.assertEqual([(s["state"], s["from"]) for s in entry["segments"]], [("working", T0 - DAY), ("waiting", T0 - 600)])
        self.assertTrue(entry["clipped"])

    def test_a_live_session_with_nothing_since_still_shows_how_it_is_now(self):
        self.write_session(SID, state="done")
        self.write_history([line(T0 - 500, "working"), line(T0 - 300, "done", "Finished")])
        entry = self.live_entry(self.doc("history", "--since", str(T0 - 100)))
        self.assertEqual([(s["state"], s["from"], s["to"]) for s in entry["segments"]], [("done", T0 - 100, None)])

    def test_since_leaves_out_the_sessions_that_ended_before_it(self):
        self.write_history([line(T0 - 900, "working"), line(T0 - 800, "ended", "Session ended")], sid(1))
        self.write_history([line(T0 - 300, "working"), line(T0 - 200, "ended", "Session ended")], sid(2))
        self.assertEqual(self.ended_ids(self.doc("history", "--since", str(T0 - 500))), [sid(2)])
        self.assertEqual(self.ended_ids(self.doc("history")), [sid(2), sid(1)])
        self.assertEqual(self.ended_ids(self.doc("history", "--since", str(T0 + 1))), [])

    def test_the_arguments_in_either_order(self):
        self.write_session(SID, state="working")
        self.write_history([line(T0 - 100, "working")])
        self.assertEqual(self.doc("history", "--since", str(T0 - 50), SID), self.doc("history", SID, "--since", str(T0 - 50)))

    def test_bad_arguments_are_a_usage_error(self):
        for args in (("--since",), ("--since", "soon"), ("--since", "-5"), ("--since", "1.5"), ("--bogus",), ("../x",), ("a/b",),
                     ("a", "b"), ("--since", "5", "--since", "6", "a", "b"), ("",), ("x" * 200,)):
            with self.subTest(args=args):
                done = self.run_status("history", *args)
                self.assertEqual((done.returncode, done.stdout), (2, b""))
                self.assertIn(b"usage", done.stderr.lower())


class OneSession(HistoryCase):
    def test_a_session_id_limits_the_answer_to_that_session(self):
        for n in (1, 2):
            self.write_session(sid(n), state="working")
            self.write_history([line(T0 - 50, "working")], sid(n))
        self.write_history([line(T0 - 90, "working"), line(T0 - 80, "ended", "Session ended")], sid(3))
        both = self.doc("history")
        one = self.doc("history", sid(2))
        self.assertEqual([e["session_id"] for e in one["live"]], [sid(2)])
        self.assertEqual(one["ended"], [])
        self.assertEqual(self.ended_ids(self.doc("history", sid(3))), [sid(3)])
        self.assertEqual(self.doc("history", sid(3))["live"], [])
        self.assertEqual(one["live"][0], [e for e in both["live"] if e["session_id"] == sid(2)][0])
        self.assertEqual(self.doc("history", sid(9)), EMPTY_DOC)

    def test_asking_for_one_session_changes_no_file(self):
        self.write_history([line(T0 - 90, "working")] * 700, sid(1))      # over the cap: the full call would trim it
        self.write_history([line(T0 - 90, "working")], sid(2))            # no session file, no end: the full call would end it
        self.write_history([line(T0 - 90 - 2 * DAY, "ended")], sid(3))    # old: the full call would delete it
        before = {p.name: p.read_bytes() for p in self.history.iterdir()}
        for n in (1, 2, 3):
            self.doc("history", sid(n))
        self.assertEqual({p.name: p.read_bytes() for p in self.history.iterdir()}, before)

    def test_the_one_session_that_died_without_an_end_is_reported_as_ended_but_not_written(self):
        self.write_history([line(T0 - 90, "working", "Thinking")], sid(1))
        doc = self.doc("history", sid(1))
        self.assertEqual(self.ended_ids(doc), [sid(1)])
        self.assertEqual(len(self.lines_of(sid(1))), 1)


class Ended(HistoryCase):
    def test_an_ended_session_with_its_numbers(self):
        self.write_history([
            line(T0 - 2000, "ready", "New session", project="blog", account=PERSONAL),
            line(T0 - 1900, "working", "Thinking", project="blog", account=PERSONAL),
            line(T0 - 1500, "waiting", "Wants to run Bash: npm publish", project="blog", account=PERSONAL, prev_detail="Edit · index.md"),
            line(T0 - 1400, "working", "Thinking", project="blog", account=PERSONAL),
            line(T0 - 1000, "done", "Finished · 8 m 20 s", project="blog", account=PERSONAL, prev_detail="Bash · npm test"),
            line(T0 - 600, "ended", "Session ended", project="blog", account=PERSONAL, prev_detail="Waiting for your reply"),
        ], sid(5))
        doc = self.doc("history")
        self.assertEqual(doc["live"], [])
        self.assertEqual(doc["ended_count"], 1)
        self.assertEqual(doc["ended"], [{
            "session_id": sid(5), "project": "blog", "account": PERSONAL, "final_state": "done", "detail": "Finished · 8 m 20 s",
            "ended_at": T0 - 600, "started_at": T0 - 2000, "duration_s": 1400, "working_s": 400 + 400, "waiting_s": 100, "lost": False,
        }])

    def test_newest_first_and_only_the_last_24_hours(self):
        for n, ended in ((1, 3000), (2, 100), (3, 9000), (4, DAY - 10), (5, DAY + 10)):
            self.write_history([line(T0 - ended - 50, "working"), line(T0 - ended, "ended", "Session ended")], sid(n))
        doc = self.doc("history")
        self.assertEqual(self.ended_ids(doc), [sid(2), sid(1), sid(3), sid(4)])
        self.assertEqual(doc["ended_count"], 4)

    def test_the_last_state_is_the_final_state(self):
        rows = {1: "working", 2: "waiting", 3: "done", 4: "error", 5: "ready"}
        for n, state in rows.items():
            self.write_history([line(T0 - 500, state), line(T0 - 100, "ended", "Session ended")], sid(n))
        got = {e["session_id"]: e["final_state"] for e in self.doc("history")["ended"]}
        self.assertEqual(got, {sid(n): state for n, state in rows.items()})

    def test_a_session_that_ended_and_was_resumed_and_ended_again_is_one_entry_with_the_last_life(self):
        self.write_history([
            line(T0 - 9000, "working"), line(T0 - 8000, "ended"), line(T0 - 500, "working", "Thinking"), line(T0 - 100, "ended", "Session ended"),
        ])
        entry = self.doc("history")["ended"][0]
        self.assertEqual((entry["started_at"], entry["ended_at"], entry["duration_s"]), (T0 - 500, T0 - 100, 400))

    def test_two_ends_in_a_row_are_one_end(self):
        # what a race between the hook's own end and the one `sessions` writes for a dead process leaves behind: the session
        # must not vanish (it once did: the newest life was taken to start after the last end and to be empty, and the file was deleted)
        self.write_history([line(T0 - 900, "ready"), line(T0 - 800, "working", "Thinking"), line(T0 - 700, "done", "Finished · 1 m 40 s"),
                            line(T0 - 600, "ended", "Session ended"), line(T0 - 599, "ended", "Session closed without ending", lost=True)])
        doc = self.doc("history")
        self.assertTrue(self.history_path().exists())
        self.assertEqual(self.ended_ids(doc), [SID])
        entry = doc["ended"][0]
        self.assertEqual((entry["final_state"], entry["ended_at"], entry["started_at"], entry["lost"]), ("done", T0 - 600, T0 - 900, False))
        self.assertEqual(self.doc("history"), doc)    # and the next look is the same

    def test_three_ends_and_an_end_after_a_resume_are_read_as_they_should(self):
        self.write_history([line(T0 - 900, "working"), line(T0 - 800, "ended"), line(T0 - 799, "ended"), line(T0 - 798, "ended"),
                            line(T0 - 500, "ready"), line(T0 - 400, "working"), line(T0 - 300, "ended"), line(T0 - 299, "ended")])
        entry = self.doc("history")["ended"][0]
        self.assertEqual((entry["started_at"], entry["ended_at"], entry["final_state"]), (T0 - 500, T0 - 300, "working"))

    def test_two_ends_in_a_row_with_a_session_that_started_again_after_them_show_the_new_life(self):
        self.write_session(SID, state="working")
        self.write_history([line(T0 - 900, "working"), line(T0 - 800, "ended"), line(T0 - 799, "ended"), line(T0 - 100, "ready"),
                            line(T0 - 50, "working", "Thinking")])
        entry = self.live_entry(self.doc("history"))
        self.assertEqual([s["state"] for s in entry["segments"]], ["ready", "working"])

    def test_a_file_with_only_an_end_has_nothing_to_show(self):
        self.write_history([line(T0 - 100, "ended", "Session ended")])
        self.assertEqual(self.doc("history"), EMPTY_DOC)

    def test_at_most_50_are_listed_and_the_count_says_how_many_there_are(self):
        for n in range(60):
            self.write_history([line(T0 - 500 - n, "working"), line(T0 - 100 - n, "ended")], sid(n))
        doc = self.doc("history")
        self.assertEqual((len(doc["ended"]), doc["ended_count"]), (50, 60))
        self.assertEqual(doc["ended"][0]["session_id"], sid(0))

    def test_the_window_can_be_changed_for_tests(self):
        self.write_history([line(T0 - 900, "working"), line(T0 - 800, "ended")], sid(1))
        self.write_history([line(T0 - 300, "working"), line(T0 - 200, "ended")], sid(2))
        doc = self.doc("history", CLAWD_HISTORY_TTL="500")
        self.assertEqual((doc["since"], self.ended_ids(doc)), (T0 - 500, [sid(2)]))
        self.assertFalse(self.history_path(sid(1)).exists())


class Pruning(HistoryCase):
    def test_the_files_of_sessions_that_ended_more_than_24_hours_ago_are_deleted(self):
        self.write_history([line(T0 - DAY - 500, "working"), line(T0 - DAY - 1, "ended")], sid(1))
        self.write_history([line(T0 - DAY + 500, "working"), line(T0 - DAY + 1, "ended")], sid(2))
        self.doc("history")
        self.assertEqual(sorted(p.name for p in self.history.iterdir()), [f"{sid(2)}.jsonl"])

    def test_a_live_session_keeps_its_file_however_old(self):
        self.write_session(SID, state="done")
        self.write_history([line(T0 - 9 * DAY, "working"), line(T0 - 8 * DAY, "done")])
        self.doc("history")
        self.assertTrue(self.history_path().exists())

    def test_a_file_with_no_session_and_no_end_ends_now(self):
        self.write_history([line(T0 - 600, "working", "Thinking", project="blog", account=WORK), line(T0 - 300, "waiting", "Wants to run Bash: ls", project="blog", account=WORK)])
        doc = self.doc("history")
        entry = doc["ended"][0]
        self.assertEqual((entry["final_state"], entry["ended_at"], entry["lost"], entry["project"], entry["account"]), ("waiting", T0, True, "blog", WORK))
        self.assertEqual((entry["started_at"], entry["duration_s"], entry["working_s"], entry["waiting_s"]), (T0 - 600, 600, 300, 300))
        last = self.lines_of()[-1]
        self.assertEqual((last["t"], last["state"], last["lost"], last["prev_detail"]), (T0, "ended", True, "Wants to run Bash: ls"))
        # and the second look finds it ended, and adds nothing
        before = self.history_path().read_bytes()
        self.assertEqual(self.doc("history")["ended"], doc["ended"])
        self.assertEqual(self.history_path().read_bytes(), before)

    def test_such_a_file_that_is_older_than_24_hours_is_just_deleted(self):
        self.write_history([line(T0 - DAY - 600, "working")])
        self.assertEqual(self.doc("history"), EMPTY_DOC)
        self.assertFalse(self.history_path().exists())

    def test_a_file_with_nothing_in_it_that_a_session_owns_is_kept_and_one_that_nobody_owns_is_deleted(self):
        self.write_history([], sid(1))
        self.write_history([], sid(2), raw="garbage\n\x00\xff\n{\n")
        self.write_session(sid(1), state="working")
        self.assertEqual(self.doc("history"), EMPTY_DOC)
        self.assertEqual(sorted(p.name for p in self.history.iterdir()), [f"{sid(1)}.jsonl"])

    def test_files_that_are_not_histories_are_left_alone(self):
        self.history.mkdir()
        keep = [
            self.history / "notes.txt", self.history / "a b.jsonl", self.history / ".hidden.jsonl", self.history / f"{sid(1)}.jsonl.bak",
            self.history / "sub", self.history / f"{sid(2)}.json",
        ]
        for path in keep:
            if path.name == "sub":
                path.mkdir()
            else:
                path.write_text(json.dumps(line(T0 - 5 * DAY, "ended")) + "\n")
                os.utime(path, (T0 - 5 * DAY, T0 - 5 * DAY))
        (self.history / f"{sid(3)}.jsonl").mkdir()   # named like one, but a folder
        self.assertEqual(self.doc("history"), EMPTY_DOC)
        self.assertTrue(all(p.exists() for p in keep + [self.history / f"{sid(3)}.jsonl"]))

    def test_a_link_is_never_followed_or_removed(self):
        target = self.tmp / "elsewhere.txt"
        target.write_text(json.dumps(line(T0 - 5 * DAY, "ended")) + "\n")
        self.history.mkdir()
        link = self.history / f"{sid(1)}.jsonl"
        link.symlink_to(target)
        self.assertEqual(self.doc("history"), EMPTY_DOC)
        self.assertTrue(link.is_symlink())
        self.assertTrue(target.exists())

    def test_the_state_folder_without_a_history_folder_or_with_a_file_in_its_place(self):
        self.assertEqual(self.doc("history"), EMPTY_DOC)
        self.history.write_text("in the way")
        self.assertEqual(self.doc("history"), EMPTY_DOC)
        self.assertEqual(self.history.read_text(), "in the way")


class Trimming(HistoryCase):
    def numbered(self, count):
        return [line(T0 - 5000 + i, ("working", "waiting")[i % 2], f"step {i}") for i in range(count)]

    def test_a_file_over_500_lines_is_cut_to_the_last_500(self):
        self.write_session(SID, state="waiting")
        lines = self.numbered(740)
        self.write_history(lines)
        self.doc("history")
        kept = self.lines_of()
        self.assertEqual(kept, lines[-500:])
        self.assertEqual(stat.S_IMODE(self.history_path().stat().st_mode), 0o600)
        self.assertEqual([p.name for p in self.history.iterdir()], [f"{SID}.jsonl"])  # no temp file left

    def test_a_file_of_500_lines_or_fewer_is_not_touched(self):
        self.write_session(SID, state="waiting")
        self.write_history(self.numbered(500))
        before = self.history_path().stat()
        text = self.history_path().read_bytes()
        self.doc("history")
        self.assertEqual(self.history_path().read_bytes(), text)
        self.assertEqual(self.history_path().stat().st_ino, before.st_ino)

    def test_the_limit_can_be_changed_for_tests(self):
        self.write_session(SID, state="waiting")
        lines = self.numbered(30)
        self.write_history(lines)
        self.doc("history", CLAWD_HISTORY_MAX_LINES="12")
        self.assertEqual(self.lines_of(), lines[-12:])

    def test_a_file_of_ended_sessions_is_trimmed_too(self):
        lines = self.numbered(90) + [line(T0 - 100, "ended")]
        self.write_history(lines)
        self.doc("history", CLAWD_HISTORY_MAX_LINES="20")
        self.assertEqual(self.lines_of(), lines[-20:])

    def test_the_blank_and_the_damaged_lines_count_as_lines_but_never_as_states(self):
        self.write_session(SID, state="waiting")
        self.write_history(["not json"] * 30 + self.numbered(10))
        doc = self.doc("history", CLAWD_HISTORY_MAX_LINES="25")
        self.assertEqual(len(self.history_path().read_text().splitlines()), 25)
        self.assertEqual(len(self.live_entry(doc)["segments"]), 10)

    def test_a_history_file_that_is_being_written_is_trimmed_under_the_sessions_lock(self):
        # the hook holds <sid>'s lock while it appends: with the lock held elsewhere the trim waits, then gives up
        self.write_session(SID, state="waiting")
        self.write_history(self.numbered(40))
        with open(self.sessions / f".{SID}.lock", "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            done = self.run_status("history", CLAWD_HISTORY_MAX_LINES="10")
            self.assertEqual(done.returncode, 0)
            self.assertEqual(len(self.lines_of()), 40)   # not trimmed: the file was in use
        self.doc("history", CLAWD_HISTORY_MAX_LINES="10")
        self.assertEqual(len(self.lines_of()), 10)

    def test_trimming_needs_only_jq_tail_mv_and_rm_and_a_lock(self):
        self.write_session(SID, state="waiting")
        self.write_history(self.numbered(40))
        path = self.bare_path(["jq", "tail", "mv", "rm", "flock"])
        self.doc("history", path=path, CLAWD_HISTORY_MAX_LINES="10")
        self.assertEqual(len(self.lines_of()), 10)


class FutureLines(HistoryCase):
    """A clock that was set back, or a line that is simply wrong, puts a time after `now` in a file. It must not pin the file
    (or the lines after it) to that time for ever."""

    def test_a_closed_file_with_a_future_end_ages_out_when_the_time_comes(self):
        self.write_history([line(T0 - 100, "working"), line(T0 + 1000, "ended", "Session ended")])
        doc = self.doc("history")
        self.assertEqual([(e["session_id"], e["ended_at"]) for e in doc["ended"]], [(SID, T0)])   # it ended no later than now
        self.assertTrue(self.history_path().exists())
        later = T0 + 1000 + DAY + 1
        self.assertEqual(self.doc("history", now=later), {**EMPTY_DOC, "now": later, "since": later - DAY})
        self.assertFalse(self.history_path().exists())

    def test_a_closed_file_with_a_far_future_end_is_not_older_than_now_either(self):
        self.write_history([line(T0 - 100, "working"), line(T0 + 99 * DAY, "ended", "Session ended")])
        self.assertEqual(self.ended_ids(self.doc("history")), [SID])
        self.assertEqual(self.ended_ids(self.doc("history", now=T0 + DAY + 5)), [SID])    # clamped to each look's own now

    def test_a_future_line_does_not_pin_the_lines_after_it_to_its_time(self):
        self.write_session(SID, state="done")
        self.write_history([line(T0 - 300, "working"), line(T0 + 5000, "waiting", "Wants to run Bash: ls"), line(T0 - 100, "done", "Finished")])
        entry = self.live_entry(self.doc("history"))
        for seg in entry["segments"]:
            self.assertLessEqual(seg["from"], T0, seg)
            self.assertTrue(seg["to"] is None or seg["to"] <= T0, seg)
        self.assertEqual(sum(entry["totals"].values()), 300)     # nothing is counted that has not happened yet
        # when the clock has caught up, the times are the file's own
        later = self.live_entry(self.doc("history", now=T0 + 6000))
        self.assertEqual([(s["state"], s["from"]) for s in later["segments"]][:2], [("working", T0 - 300), ("waiting", T0 + 5000)])

    def test_a_future_line_cannot_make_a_live_session_start_in_the_future(self):
        self.write_session(SID, state="working")
        self.write_history([line(T0 + 700, "working", "Thinking")])
        entry = self.live_entry(self.doc("history"))
        self.assertEqual((entry["started_at"], entry["totals"]), (T0, totals()))


class Malformed(HistoryCase):
    def test_bad_lines_are_skipped(self):
        self.write_session(SID, state="working")
        good = [line(T0 - 300, "working", "Thinking"), line(T0 - 100, "waiting", "Wants to run Bash: ls")]
        junk = [
            "", "   ", "not json", "{", "[]", "null", '"text"', "5", '{"t": 5}', '{"state": "working"}',
            json.dumps(line("soon", "working")), json.dumps(line(-5, "working")), json.dumps(line(T0 - 200, "sleeping")),
            json.dumps(line(T0 - 200, 7, detail="x")), json.dumps({**line(T0 - 200, "working"), "t": None}), "\x00\x01 \xff",
            json.dumps(line(1e30, "working")),
        ]
        self.write_history([good[0]] + junk + [good[1]])
        entry = self.live_entry(self.doc("history"))
        self.assertEqual([(s["state"], s["from"]) for s in entry["segments"]], [("working", T0 - 300), ("waiting", T0 - 100)])

    def test_odd_fields_in_a_good_line_are_tolerated(self):
        self.write_session(SID, state="working")
        self.write_history([{"t": T0 - 50, "state": "working"}, {"t": T0 - 40, "state": "waiting", "detail": 5, "project": ["x"], "account": 3, "prev_detail": {}}])
        entry = self.live_entry(self.doc("history"))
        self.assertEqual([(s["state"], s["detail"]) for s in entry["segments"]], [("working", ""), ("waiting", "")])
        self.assertEqual((entry["project"], entry["account"]), ("", OTHER))

    def test_a_big_pile_of_garbage_does_not_make_it_fail(self):
        self.write_session(SID, state="working")
        self.write_history([], raw=("x" * 5000 + "\n") * 300 + json.dumps(line(T0 - 10, "working")) + "\n")
        done = self.run_status("history")
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        self.assertEqual(len(self.live_entry(json.loads(done.stdout))["segments"]), 1)

    @unittest.skipIf(os.geteuid() == 0, "root can read anything")
    def test_a_file_that_cannot_be_read_does_not_stop_the_others(self):
        for n in (1, 2):
            self.write_session(sid(n), state="working")
            self.write_history([line(T0 - 10, "working")], sid(n))
        self.history_path(sid(1)).chmod(0)
        done = self.run_status("history")
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        self.assertIn(sid(2), [e["session_id"] for e in json.loads(done.stdout)["live"]])

    def test_a_missing_jq_still_exits_zero_with_an_empty_document(self):
        self.write_session(SID, state="working")
        self.write_history([line(T0 - 10, "working")])
        done = self.run_status("history", path=self.bare_path([]))
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        self.assertEqual(json.loads(done.stdout), EMPTY_DOC)

    def test_a_history_that_is_older_than_the_clock_is_still_fine(self):
        self.write_session(SID, state="working")
        self.write_history([line(T0 + 500, "working")])
        entry = self.live_entry(self.doc("history"))
        self.assertEqual(entry["totals"], totals())


class EmptyFiles(HistoryCase):
    def test_an_empty_file_that_no_session_owns_is_deleted(self):
        self.write_history([], sid(1), raw="")
        self.write_history([], sid(2), raw="")
        self.write_session(sid(2), state="working")           # this one's session may be about to write its first line
        self.write_history([line(T0 - 50, "working")], sid(3))
        self.write_session(sid(3), state="working")
        doc = self.doc("history")
        self.assertEqual(sorted(p.name for p in self.history.iterdir()), [f"{sid(2)}.jsonl", f"{sid(3)}.jsonl"])
        self.assertEqual([e["session_id"] for e in doc["live"]], [sid(3)])

    def test_an_empty_file_is_left_alone_while_its_sessions_lock_is_held(self):
        # the lock is the hook's: held, someone may be about to write into the file; the look waits 2 s for it and goes on without
        self.write_history([], sid(1), raw="")
        (self.sessions).mkdir(exist_ok=True)
        lock = self.sessions / f".{sid(1)}.lock"
        with open(lock, "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            done = self.run_status("history")
            self.assertEqual((done.returncode, done.stderr), (0, b""))
            self.assertTrue(self.history_path(sid(1)).exists())
        self.assertEqual(self.doc("history"), EMPTY_DOC)           # the next look, with nobody holding it
        self.assertFalse(self.history_path(sid(1)).exists())

    def test_an_empty_file_that_got_its_line_while_the_look_waited_is_kept(self):
        self.write_history([], sid(1), raw="")
        (self.sessions).mkdir(exist_ok=True)
        lock = self.sessions / f".{sid(1)}.lock"
        with open(lock, "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            proc = subprocess.Popen([str(STATUS), "history"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env(T0))
            time.sleep(0.5)
            self.write_session(sid(1), state="working")         # a session starts, writes its file ...
            with open(self.history_path(sid(1)), "a") as f:     # ... and its first line, then lets go
                f.write(json.dumps(line(T0 - 1, "working")) + "\n")
        out, err = proc.communicate(timeout=30)
        self.assertEqual((proc.returncode, err), (0, b""))
        self.assertEqual(len(self.lines_of(sid(1))), 1)
        self.assertEqual([e["session_id"] for e in json.loads(out)["live"]] + [e["session_id"] for e in json.loads(out)["ended"]], [])

    def test_one_session_id_is_read_only_and_leaves_an_empty_file_alone(self):
        self.write_history([], sid(1), raw="")
        self.assertEqual(self.doc("history", sid(1)), EMPTY_DOC)
        self.assertTrue(self.history_path(sid(1)).exists())

    def test_an_empty_file_is_deleted_with_only_jq_and_rm_and_when_it_is_the_only_file(self):
        self.write_history([], sid(1), raw="")
        self.assertEqual(self.doc("history", path=self.bare_path(["jq", "rm"])), EMPTY_DOC)
        self.assertFalse(self.history_path(sid(1)).exists())


class StaleTemporaries(HistoryCase):
    """An interrupted trim leaves `.<session id>.<pid>.tmp` behind."""

    def temp(self, name, age):
        self.history.mkdir(exist_ok=True)
        path = self.history / name
        path.write_text(json.dumps(line(T0 - 5, "working")) + "\n")
        os.utime(path, (T0 - age, T0 - age))
        return path

    def test_old_ones_go_young_ones_stay(self):
        old = self.temp(f".{sid(1)}.12345.tmp", 61)
        young = self.temp(f".{sid(2)}.12345.tmp", 59)
        border = self.temp(f".{sid(3)}.777.tmp", 60)          # "older than a minute" means more than 60
        self.assertEqual(self.doc("history"), EMPTY_DOC)
        self.assertFalse(old.exists())
        self.assertTrue(young.exists())
        self.assertTrue(border.exists())

    def test_only_names_of_the_trims_shape_are_candidates(self):
        keep = [
            self.temp(f"{sid(1)}.12345.tmp", 5000),            # no leading dot
            self.temp(".a b.12345.tmp", 5000),                 # not a session id
            self.temp(f".{sid(2)}.pid.tmp", 5000),             # not a pid
            self.temp(f".{sid(3)}.tmp", 5000),                 # no pid
            self.temp(f".{sid(4)}.12345.tmp.bak", 5000),
            self.temp(f".{sid(5)}.12345.jsonl", 5000),
            self.temp(".hidden", 5000),
        ]
        (self.history / f".{sid(6)}.222.tmp").mkdir()          # a folder
        (self.history / f".{sid(7)}.333.tmp").symlink_to(keep[0])   # a link
        os.utime(self.history / f".{sid(6)}.222.tmp", (T0 - 5000, T0 - 5000))
        self.doc("history")
        self.assertTrue(all(p.exists() for p in keep))
        self.assertTrue((self.history / f".{sid(6)}.222.tmp").is_dir())
        self.assertTrue((self.history / f".{sid(7)}.333.tmp").is_symlink())

    def test_one_session_id_looks_only(self):
        old = self.temp(f".{sid(1)}.12345.tmp", 5000)
        self.write_session(sid(2), state="working")
        self.write_history([line(T0 - 5, "working")], sid(2))
        self.doc("history", sid(2))
        self.assertTrue(old.exists())

    def test_they_need_only_jq_rm_and_stat(self):
        old = self.temp(f".{sid(1)}.12345.tmp", 500)
        self.assertEqual(self.doc("history", path=self.bare_path(["jq", "rm", "stat"])), EMPTY_DOC)
        self.assertFalse(old.exists())

    def test_an_interrupted_trim_is_cleaned_up_after_the_trim_that_follows_it(self):
        self.write_session(SID, state="waiting")
        self.write_history([line(T0 - 500 + i, ("working", "waiting")[i % 2]) for i in range(40)])
        stale = self.temp(f".{SID}.99999.tmp", 3000)
        self.doc("history", CLAWD_HISTORY_MAX_LINES="10")
        self.assertEqual(len(self.lines_of()), 10)
        self.assertFalse(stale.exists())
        self.assertEqual(sorted(p.name for p in self.history.iterdir()), [f"{SID}.jsonl"])


class TurnedOff(HistoryCase):
    """no-history stops the recording and hides the history; it must not make what was recorded permanent."""

    def off(self):
        (self.state / "no-history").write_text("")

    def test_no_history_is_reported_with_nothing_in_it(self):
        self.off()
        self.write_session(SID, state="working")
        self.write_history([line(T0 - 90, "working"), line(T0 - 10, "waiting")])
        before = self.history_path().read_bytes()
        self.assertEqual(self.doc("history"), {**EMPTY_DOC, "enabled": False})
        self.assertEqual(self.history_path().read_bytes(), before)       # nothing is written to it

    def test_expired_files_are_still_deleted_and_young_ones_stay(self):
        self.off()
        self.write_history([line(T0 - DAY - 900, "working"), line(T0 - DAY - 800, "ended")], sid(1))      # ended too long ago
        self.write_history([line(T0 - 900, "working"), line(T0 - 800, "ended")], sid(2))                  # ended recently
        self.write_history([line(T0 - DAY - 900, "working")], sid(3))                                      # no session, no end, old
        self.write_history([], sid(4), raw="")                                                              # empty
        self.write_history(["garbage"], sid(5))                                                             # nothing readable
        self.write_session(sid(6), state="done")
        self.write_history([line(T0 - 9 * DAY, "working"), line(T0 - 8 * DAY, "done")], sid(6))           # a live session's, however old
        stale = self.history / f".{sid(2)}.4242.tmp"
        stale.write_text("")
        os.utime(stale, (T0 - 500, T0 - 500))
        self.assertEqual(self.doc("history"), {**EMPTY_DOC, "enabled": False})
        self.assertEqual(sorted(p.name for p in self.history.iterdir()), sorted([f"{sid(2)}.jsonl", f"{sid(6)}.jsonl"]))

    def test_nothing_is_added_while_it_is_off(self):
        self.off()
        self.write_history([line(T0 - 90, "working")], sid(1))            # no session, no end, young: on it would be ended now
        self.write_session(sid(2), pid=self.exited_pid(), pid_start="1")
        self.write_history([line(T0 - 90, "working")], sid(2))
        self.doc("history")
        self.doc("sessions")
        self.assertEqual([l["state"] for l in self.lines_of(sid(1))], ["working"])
        self.assertEqual([l["state"] for l in self.lines_of(sid(2))], ["working"])

    def test_an_over_long_file_is_still_cut(self):
        self.off()
        self.write_session(SID, state="waiting")
        lines = [line(T0 - 5000 + i, ("working", "waiting")[i % 2], f"step {i}") for i in range(40)]
        self.write_history(lines)
        self.doc("history", CLAWD_HISTORY_MAX_LINES="12")
        self.assertEqual(self.lines_of(), lines[-12:])

    def test_one_session_id_changes_nothing_even_when_it_is_off(self):
        self.off()
        self.write_history([line(T0 - DAY - 900, "working"), line(T0 - DAY - 800, "ended")])
        self.assertEqual(self.doc("history", SID), {**EMPTY_DOC, "enabled": False})
        self.assertTrue(self.history_path().exists())

    def test_the_clean_up_needs_only_jq_rm_and_stat(self):
        self.off()
        self.write_history([line(T0 - DAY - 900, "working"), line(T0 - DAY - 800, "ended")])
        self.doc("history", path=self.bare_path(["jq", "rm", "stat"]))
        self.assertFalse(self.history_path().exists())

    def test_with_no_files_it_starts_nothing(self):
        self.off()
        self.assertEqual(self.doc("history", path=self.bare_path([])), {**EMPTY_DOC, "enabled": False})

    def test_it_comes_back_when_the_file_goes(self):
        self.off()
        self.write_session(SID, state="working")
        self.write_history([line(T0 - 10, "working")])
        self.assertIs(self.doc("history")["enabled"], False)
        (self.state / "no-history").unlink()
        doc = self.doc("history")
        self.assertIs(doc["enabled"], True)
        self.assertEqual(len(doc["live"]), 1)


class TheStartsAreCheap(HistoryCase):
    def test_a_look_needs_only_jq(self):
        self.write_session(SID, state="working")
        self.write_history([line(T0 - 90, "working"), line(T0 - 50, "waiting")])
        doc = self.doc("history", path=self.bare_path(["jq"]))
        self.assertEqual(len(self.live_entry(doc)["segments"]), 2)

    def test_with_no_files_nothing_at_all_is_started(self):
        self.assertEqual(self.doc("history", path=self.bare_path([])), EMPTY_DOC)
        self.history.mkdir()
        self.assertEqual(self.doc("history", path=self.bare_path([])), EMPTY_DOC)

    def test_a_marker_and_a_prune_need_only_jq_and_rm(self):
        self.write_history([line(T0 - 90, "working")], sid(1))                  # gets an end
        self.write_history([line(T0 - 9 * DAY, "ended")], sid(2))               # is removed
        doc = self.doc("history", path=self.bare_path(["jq", "rm"]))
        self.assertEqual(self.ended_ids(doc), [sid(1)])
        self.assertFalse(self.history_path(sid(2)).exists())
        self.assertEqual(self.lines_of(sid(1))[-1]["state"], "ended")


class DiedWithoutAnEnd(HistoryCase):
    """`clawd-status sessions` removes a session whose process is gone; with a history it also writes the end it never got."""

    def test_the_pruned_session_gets_an_end_marker(self):
        self.write_session(sid(1), pid=self.exited_pid(), pid_start="1", state="working", detail="Edit · a.py", project="blog",
                           account=WORK)
        self.write_history([line(T0 - 300, "ready", project="blog", account=WORK), line(T0 - 200, "working", "Edit · a.py", project="blog", account=WORK)], sid(1))
        self.write_session(sid(2))
        self.write_history([line(T0 - 100, "working")], sid(2))
        doc = self.doc("sessions")
        self.assertEqual(self.listed(doc), [sid(2)])
        marker = self.lines_of(sid(1))[-1]
        self.assertEqual(marker, {"t": T0, "state": "ended", "activity": "none", "detail": "Session closed without ending",
                                  "project": "blog", "account": WORK, "prev_detail": "Edit · a.py", "lost": True})
        self.assertEqual(len(self.lines_of(sid(1))), 3)
        self.assertEqual(len(self.lines_of(sid(2))), 1)   # the live one is untouched
        self.assertFalse((self.sessions / f"{sid(1)}.json").exists())
        # the history now lists it as ended, not as running for ever
        hist = self.doc("history")
        self.assertEqual(self.ended_ids(hist), [sid(1)])
        self.assertEqual((hist["ended"][0]["final_state"], hist["ended"][0]["lost"], hist["ended"][0]["ended_at"]), ("working", True, T0))
        self.assertEqual([e["session_id"] for e in hist["live"]], [sid(2)])

    def test_a_session_file_that_is_a_link_is_not_read_for_the_end(self):
        # under the lock the file is read again, to see that it is still the dead process's; a link is not read (it could lead
        # anywhere, or to a pipe that never ends): the session is then left alone, as one that has been resumed is
        elsewhere = self.tmp / "elsewhere.json"
        doc = self.write_session(sid(1), pid=self.exited_pid(), pid_start="1")
        (self.sessions / f"{sid(1)}.json").rename(elsewhere)
        (self.sessions / f"{sid(1)}.json").symlink_to(elsewhere)
        self.write_history([line(T0 - 200, "working")], sid(1))
        self.assertEqual(self.listed(self.doc("sessions")), [])
        self.assertEqual([l["state"] for l in self.lines_of(sid(1))], ["working"])      # no end written
        self.assertTrue((self.sessions / f"{sid(1)}.json").is_symlink())               # and nothing deleted
        self.assertEqual(json.loads(elsewhere.read_text()), doc)

    def test_it_is_written_once(self):
        self.write_session(sid(1), pid=self.exited_pid(), pid_start="1")
        self.write_history([line(T0 - 200, "working")], sid(1))
        self.doc("sessions")
        self.write_session(sid(1), pid=self.exited_pid(), pid_start="1")   # a stale file again
        self.doc("sessions", now=T0 + 5)
        self.assertEqual([l["state"] for l in self.lines_of(sid(1))], ["working", "ended"])

    def test_a_session_the_hook_already_ended_gets_no_second_end(self):
        self.write_session(sid(1), pid=self.exited_pid(), pid_start="1")
        self.write_history([line(T0 - 200, "working"), line(T0 - 100, "ended", "Session ended")], sid(1))
        self.doc("sessions")
        self.assertEqual([l["state"] for l in self.lines_of(sid(1))], ["working", "ended"])

    def test_no_history_file_means_no_marker_and_no_new_file(self):
        self.write_session(sid(1), pid=self.exited_pid(), pid_start="1")
        self.doc("sessions")
        self.assertFalse(self.history.exists())

    def test_no_marker_when_the_history_is_off(self):
        (self.state / "no-history").write_text("")
        self.write_session(sid(1), pid=self.exited_pid(), pid_start="1")
        self.write_history([line(T0 - 200, "working")], sid(1))
        self.doc("sessions")
        self.assertEqual([l["state"] for l in self.lines_of(sid(1))], ["working"])

    def test_an_idle_session_is_closed_with_the_state_it_had_when_it_finished(self):
        self.write_session(sid(1), pid=self.exited_pid(), pid_start="1", state="done", since=T0 - 5000, detail="Finished · 2 m 00 s")
        self.write_history([line(T0 - 5200, "working"), line(T0 - 5000, "done", "Finished · 2 m 00 s")], sid(1))
        self.doc("sessions")
        marker = self.lines_of(sid(1))[-1]
        self.assertEqual((marker["state"], marker["prev_detail"]), ("ended", "Finished · 2 m 00 s"))
        self.assertEqual(self.doc("history")["ended"][0]["final_state"], "done")

    def test_the_steady_state_is_unchanged(self):
        # a live session with a history costs `sessions` nothing more: only jq
        self.write_session(sid(1))
        self.write_history([line(T0 - 200, "working")], sid(1))
        doc = self.doc("sessions", path=self.bare_path(["jq"]))
        self.assertEqual(self.listed(doc), [sid(1)])
        self.assertEqual(len(self.lines_of(sid(1))), 1)

    def test_a_marker_for_a_dead_session_needs_only_jq_and_rm_and_stat(self):
        self.write_session(sid(1), pid=self.exited_pid(), pid_start="1")
        self.write_history([line(T0 - 200, "working")], sid(1))
        self.doc("sessions", path=self.bare_path(["jq", "rm", "stat"]))
        self.assertEqual([l["state"] for l in self.lines_of(sid(1))], ["working", "ended"])

    def test_the_marker_keeps_the_files_private(self):
        self.write_session(sid(1), pid=self.exited_pid(), pid_start="1")
        self.write_history([line(T0 - 200, "working")], sid(1))
        self.history_path(sid(1)).chmod(0o600)
        self.doc("sessions")
        self.assertEqual(stat.S_IMODE(self.history_path(sid(1)).stat().st_mode), 0o600)


class TheEndIsWrittenOnce(HistoryCase):
    """The hook's SessionEnd and the end that `sessions` (or a full `history`) writes can meet: whoever gets the session's lock
    second must look again before it appends."""

    def hold_the_lock_while(self, run, between):
        """Holds <sid>'s lock, starts `run()` (a Popen), calls `between()` once it has had time to reach the lock, lets go and
        waits for it."""
        (self.sessions).mkdir(exist_ok=True)
        lock = self.sessions / f".{SID}.lock"
        with open(lock, "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            proc = run()
            time.sleep(0.6)       # the script has read the file, found no end, and waits for the lock
            between()
        out, err = proc.communicate(timeout=30)
        self.assertEqual((proc.returncode, err), (0, b""))
        return out

    def popen(self, *args):
        return subprocess.Popen([str(self.status_path()), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env(T0))

    def status_path(self):
        return STATUS

    def append_end(self):
        with open(self.history_path(), "a") as f:
            f.write(json.dumps(line(T0 - 1, "ended", "Session ended")) + "\n")

    def test_sessions_looks_again_after_it_gets_the_lock(self):
        self.write_session(SID, pid=self.exited_pid(), pid_start="1", state="working")
        self.write_history([line(T0 - 200, "working", "Thinking")])
        self.hold_the_lock_while(lambda: self.popen("sessions"), self.append_end)
        self.assertEqual([l["state"] for l in self.lines_of()], ["working", "ended"])    # the hook's end only: not a second one
        self.assertEqual(self.lines_of()[-1]["detail"], "Session ended")

    def test_sessions_still_writes_its_end_when_nobody_else_did(self):
        self.write_session(SID, pid=self.exited_pid(), pid_start="1", state="working")
        self.write_history([line(T0 - 200, "working", "Thinking")])
        self.hold_the_lock_while(lambda: self.popen("sessions"), lambda: None)
        self.assertEqual([l["state"] for l in self.lines_of()], ["working", "ended"])
        self.assertIs(self.lines_of()[-1]["lost"], True)

    def test_a_session_that_was_resumed_meanwhile_is_left_alone(self):
        # `sessions` found the process dead and goes for the session's lock; before it gets it, the same session id starts again
        # (a resume: a new process, a new session file, the hook's own `ready` line). It must neither get an end nor lose its files.
        self.write_session(SID, pid=self.exited_pid(), pid_start="1", state="working")
        self.write_rate()
        self.write_history([line(T0 - 200, "working", "Thinking")])

        def resume():
            self.write_session(SID, state="ready", detail="New session", since=T0)      # this process: alive
            with open(self.history_path(), "a") as f:
                f.write(json.dumps(line(T0, "ready", "New session")) + "\n")

        self.hold_the_lock_while(lambda: self.popen("sessions"), resume)
        self.assertEqual([l["state"] for l in self.lines_of()], ["working", "ready"])         # no end in between
        self.assertTrue((self.sessions / f"{SID}.json").exists())
        self.assertEqual(json.loads((self.sessions / f"{SID}.json").read_text())["pid"], os.getpid())
        self.assertTrue((self.sessions / f".{SID}.lock").exists())
        self.assertTrue((self.notified / SID).exists())
        self.assertEqual(self.listed(self.doc("sessions")), [SID])                           # and the next poll lists it

    def test_the_same_dead_process_is_still_ended_when_only_its_file_was_rewritten(self):
        # the hook rewrote the session file (an event) while `sessions` waited for the lock: the process is the same one
        dead = self.exited_pid()
        self.write_session(SID, pid=dead, pid_start="1", state="working")
        self.write_history([line(T0 - 200, "working", "Thinking")])
        self.hold_the_lock_while(lambda: self.popen("sessions"),
                                 lambda: self.write_session(SID, pid=dead, pid_start="1", state="waiting", detail="Wants to run Bash: ls"))
        self.assertEqual([l["state"] for l in self.lines_of()], ["working", "ended"])
        self.assertFalse((self.sessions / f"{SID}.json").exists())

    def test_a_full_look_looks_again_after_it_gets_the_lock(self):
        # no session file, but the lock file the hook left behind
        self.write_history([line(T0 - 200, "working", "Thinking")])
        out = self.hold_the_lock_while(lambda: self.popen("history"), self.append_end)
        self.assertEqual([l["state"] for l in self.lines_of()], ["working", "ended"])
        self.assertEqual(self.ended_ids(json.loads(out)), [SID])      # and it is told as ended

    def test_a_full_look_still_ends_a_file_nobody_ended(self):
        self.write_history([line(T0 - 200, "working", "Thinking")])
        self.hold_the_lock_while(lambda: self.popen("history"), lambda: None)
        self.assertEqual([l["state"] for l in self.lines_of()], ["working", "ended"])


class WithTheHook(HistoryCase):
    """The two scripts together: what the hook writes is what `history` reads."""

    def hook(self, name, now, wrapper=None, **top):
        from tests.test_hook import FIXTURES, HOOK
        payload = json.loads((FIXTURES / f"{name}.json").read_text())
        payload.update(top)
        argv = [str(HOOK)] if wrapper is None else ["bash", "-c", f'"{HOOK}"; exit 0']   # a parent that is gone at once
        done = subprocess.run(argv, input=json.dumps(payload).encode(), capture_output=True, env=self.env(now))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""))

    def test_a_session_from_its_start_to_its_end(self):
        for name, at in (("SessionStart", 0), ("UserPromptSubmit", 10), ("PreToolUse_Edit", 20), ("PermissionRequest", 100),
                         ("PostToolUse", 130), ("Stop", 400)):
            self.hook(name, T0 - 1000 + at)
        doc = self.doc("history", now=T0 - 500)
        self.assertEqual(self.doc("sessions", now=T0 - 500)["sessions"][0]["state"], "done")
        entry = self.live_entry(doc)
        self.assertEqual([(s["state"], s["from"], s["to"], s["detail"]) for s in entry["segments"]], [
            ("ready", T0 - 1000, T0 - 990, "New session"),
            ("working", T0 - 990, T0 - 900, "Edit · sampler.py"),
            ("waiting", T0 - 900, T0 - 870, "Wants to run Bash: touch /tmp/claude_denied_probe_file"),
            ("working", T0 - 870, T0 - 600, "Thinking"),
            ("done", T0 - 600, None, "Finished · 6 m 30 s"),
        ])
        self.assertEqual(entry["totals"], totals(ready=10, working=90 + 270, waiting=30, done=100))
        self.hook("SessionEnd", T0 - 400)
        doc = self.doc("history", now=T0 - 300)
        self.assertEqual(doc["live"], [])
        ended = doc["ended"][0]
        self.assertEqual((ended["final_state"], ended["ended_at"], ended["duration_s"], ended["working_s"], ended["waiting_s"], ended["lost"]),
                         ("done", T0 - 400, 600, 360, 30, False))
        self.assertEqual(ended["project"], "work")

    def test_a_session_whose_process_is_gone_is_ended_by_the_status_script(self):
        # the hook records its parent's pid: here a shell that has exited by the time `sessions` looks
        self.hook("SessionStart", T0 - 100, wrapper=True)
        self.hook("UserPromptSubmit", T0 - 90, wrapper=True)
        self.assertEqual(len(list(self.sessions.glob("*.json"))), 1)
        self.assertEqual(self.doc("sessions")["sessions"], [])
        entry = self.doc("history")["ended"][0]
        self.assertEqual((entry["final_state"], entry["lost"], entry["ended_at"]), ("working", True, T0))


if __name__ == "__main__":
    unittest.main()
