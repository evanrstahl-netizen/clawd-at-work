"""Tests for `bin/clawd-status usage`: the token and context numbers of the live sessions, read from their transcripts.

The transcripts here are invented (see usage_helpers). What is checked: the numbers (context, totals, the split, subagents),
the incremental read (each look parses only what was appended since the last), compaction, resume, model changes, every way a
transcript can be missing, damaged or in the middle of being written, the cache, the switch that turns it all off, and that no
text of a transcript is ever kept.
"""
import json
import os
import stat
import subprocess
import threading
import unittest

from tests.usage_helpers import (MARKER, MODEL, NOW, PERSONAL, SID, SID2, SID3, SMALL, STATUS, WORK, UsageCase, boundary, dumps,
                                 other_lines, prompt, reply, split_tokens, tool_result, usage_of)


class Numbers(UsageCase):
    def test_context_is_the_last_request_and_the_total_is_every_response_once(self):
        self.write(prompt() + other_lines()
                   + reply("m1", i=3, o=50, r=1000, w=200, blocks=3)       # one response, written as three lines
                   + tool_result()
                   + reply("m2", i=2, o=10, r=1500, w=0))
        self.session()
        s = self.one(self.look())
        self.assertEqual(s["context_tokens"], 2 + 1500 + 0)                 # what the last request sent, cached tokens too
        self.assertEqual(s["total_tokens"], split_tokens(i=5, o=60, r=2500, w=200))
        self.assertEqual(s["tokens"], 5 + 60 + 200)                         # input + output + cache writes: cache reads are not new
        self.assertEqual(s["model"], MODEL)
        self.assertEqual(s["context_limit"], 1000000)
        self.assertEqual(s["agent_tokens"], 0)
        self.assertTrue(s["complete"])
        self.assertEqual(s["account"], PERSONAL)

    def test_the_document_has_these_keys_and_no_others(self):
        self.write(reply("m1", i=1, o=2, r=3, w=4))
        self.session()
        doc = self.look()
        self.assertEqual(set(doc), {"enabled", "now", "priced", "sessions", "accounts"})
        self.assertIs(doc["enabled"], True)
        self.assertIs(doc["priced"], False)
        self.assertEqual(doc["now"], NOW)
        self.assertEqual(set(self.one(doc)), {"session_id", "account", "model", "context_tokens", "context_limit", "tokens",
                                              "total_tokens", "agent_tokens", "complete"})
        self.assertEqual(set(doc["accounts"][0]), {"label", "color", "sessions", "tokens", "total_tokens"})

    def test_a_response_that_the_transcript_repeats_is_counted_once_however_many_lines_it_has(self):
        for blocks in (1, 2, 5, 14):
            with self.subTest(blocks=blocks):
                self.write(reply("m1", i=7, o=9, r=11, w=13, blocks=blocks))
                self.session()
                self.assertEqual(self.one(self.look())["total_tokens"], split_tokens(i=7, o=9, r=11, w=13))
                for p in self.cache.glob("*"):
                    p.unlink()

    def test_the_same_id_in_two_places_is_two_responses_only_when_something_else_lies_between(self):
        # adjacent lines with one id are one response; a response is never merged with another id's lines
        self.write(reply("m1", i=1, o=1, blocks=2) + reply("m2", i=2, o=2) + reply("m1", i=4, o=4))
        self.session()
        self.assertEqual(self.one(self.look())["total_tokens"], split_tokens(i=7, o=7))

    def test_nothing_that_is_not_an_assistant_response_counts(self):
        self.write(prompt() + tool_result() + other_lines() + boundary())
        self.session()
        s = self.one(self.look())
        self.assertEqual(s["total_tokens"], split_tokens())
        self.assertEqual(s["tokens"], 0)
        self.assertNotIn("context_tokens", s)       # no response yet: unknown
        self.assertEqual(s["model"], MODEL)         # the hook's, the only one there is
        self.assertEqual(s["context_limit"], 1000000)

    def test_a_synthetic_response_and_a_response_of_no_size_do_not_change_the_context(self):
        self.write(reply("m1", i=5, r=900, o=3)
                   + reply("m2", model="<synthetic>", i=0, o=0)           # what an interrupted request leaves
                   + reply("m3", i=0, o=0))
        self.session()
        s = self.one(self.look())
        self.assertEqual(s["context_tokens"], 905)
        self.assertEqual(s["model"], MODEL)
        self.assertEqual(s["total_tokens"], split_tokens(i=5, o=3, r=900))

    def test_a_subagents_lines_in_the_lead_transcript_are_skipped(self):
        # in the lead's file `isSidechain` is false; a line that says otherwise belongs to a subagent, whose own file is read
        self.write(reply("m1", i=1, o=1, r=1) + reply("m2", i=100, o=100, r=100, side=True))
        self.session()
        s = self.one(self.look())
        self.assertEqual(s["total_tokens"], split_tokens(i=1, o=1, r=1))
        self.assertEqual(s["context_tokens"], 2)

    def test_numbers_that_are_not_numbers_count_as_nothing(self):
        bad = dumps({"type": "assistant", "isSidechain": False, "message": {
            "id": "m9", "model": MODEL, "usage": {"input_tokens": "12", "cache_creation_input_tokens": -5, "cache_read_input_tokens": None,
                                                  "output_tokens": 1e30}}})
        self.write(reply("m1", i=1, o=1) + bad)
        self.session()
        s = self.one(self.look())
        self.assertEqual(s["total_tokens"], split_tokens(i=1, o=1))

    def test_a_response_with_a_part_missing(self):
        lines = [
            {"type": "assistant", "message": {"id": "a", "model": MODEL}},                       # no usage: nothing to count
            {"type": "assistant", "message": {"id": "b", "usage": usage_of(1, 1)}},               # no model: counted, as an unknown one
            {"type": "assistant", "message": {"model": MODEL, "usage": usage_of(2, 2)}},          # no id: counted, and never merged
            {"type": "assistant", "message": {"model": MODEL, "usage": usage_of(4, 4)}},
            {"type": "assistant", "message": "text"}, {"type": "assistant"}, {"type": "assistant", "message": None},
            {"type": "assistant", "message": {"id": "c", "model": MODEL, "usage": "x"}},
        ]
        self.write("".join(dumps(l) for l in lines) + reply("m1", i=8, o=8))
        self.session()
        s = self.one(self.look())
        self.assertEqual(s["total_tokens"], split_tokens(i=1 + 2 + 4 + 8, o=1 + 2 + 4 + 8))
        self.assertEqual(s["context_tokens"], 8)

    def test_nothing_is_added_up_for_a_session_with_no_transcript_yet(self):
        self.session()
        doc = self.look()
        self.assertEqual(doc["sessions"], [])
        self.assertEqual(doc["accounts"], [])


class Where(UsageCase):
    def test_a_transcript_in_a_folder_with_odd_characters_in_its_name(self):
        for name in ("my folder", "a[1]", "a]b[c", "star*", "dollar$HOME", "quote'single", 'quote"double', "back`tick`", "tilde~", "semi;colon", "é ü"):
            with self.subTest(folder=name):
                folder = self.tmp / "odd" / name
                folder.mkdir(parents=True)
                path = folder / f"{SID}.jsonl"
                path.write_text(reply("m1", i=3, o=4, r=5, w=6))
                sub = folder / SID / "subagents"
                sub.mkdir(parents=True)
                (sub / "agent-x1.jsonl").write_text(reply("a1", i=100, side=True))
                self.session(transcript=str(path))
                s = self.one(self.look())
                self.assertEqual(s["total_tokens"], split_tokens(i=103, o=4, r=5, w=6), name)
                self.assertEqual(s["context_tokens"], 3 + 5 + 6)
                for p in self.cache.glob("*"):
                    p.unlink()


class Compaction(UsageCase):
    def test_after_a_compaction_the_context_is_unknown_until_the_next_response_and_the_total_goes_on(self):
        self.write(reply("m1", i=1, r=400000, o=10) + reply("m2", i=1, r=500000, o=20))
        self.session()
        s = self.one(self.look())
        self.assertEqual(s["context_tokens"], 500001)
        self.append(boundary())
        s = self.one(self.look())
        self.assertNotIn("context_tokens", s)            # the last response's size is the old context's
        self.assertEqual(s["total_tokens"], split_tokens(i=2, o=30, r=900000))
        self.append(reply("m3", i=2, r=30000, o=5))
        s = self.one(self.look())
        self.assertEqual(s["context_tokens"], 30002)     # the context dropped
        self.assertEqual(s["total_tokens"], split_tokens(i=4, o=35, r=930000))

    def test_a_compaction_and_the_response_after_it_in_one_look(self):
        self.write(reply("m1", r=800000) + boundary() + reply("m2", r=20000))
        self.session()
        self.assertEqual(self.one(self.look())["context_tokens"], 20000)

    def test_two_compactions_in_a_row(self):
        self.write(reply("m1", r=800000) + boundary() + boundary())
        self.session()
        self.assertNotIn("context_tokens", self.one(self.look()))


class ModelAndLimit(UsageCase):
    def test_the_model_is_the_one_of_the_last_response_and_each_models_tokens_are_kept_apart_for_the_price(self):
        self.write(reply("m1", model=MODEL, i=1, o=10) + reply("m2", model=SMALL, i=2, o=20))
        self.session(model=SMALL, limit=200000)
        self.prices({MODEL: {"input": 1, "output": 2, "cache_read": 3, "cache_write": 4},
                     SMALL: {"input": 10, "output": 20, "cache_read": 30, "cache_write": 40}})
        s = self.one(self.look())
        self.assertEqual(s["model"], SMALL)
        self.assertEqual(s["context_limit"], 200000)
        # the price of each response is its own model's: 1*1 + 10*2 + 2*10 + 20*20 per million
        self.assertAlmostEqual(s["cost_estimate"], (1 * 1 + 10 * 2 + 2 * 10 + 20 * 20) / 1e6, places=9)

    def test_the_hooks_window_is_used_when_it_is_for_the_model_that_answered(self):
        self.write(reply("m1", model=MODEL, i=5))
        self.session(model=MODEL, limit=123456)
        self.assertEqual(self.one(self.look())["context_limit"], 123456)

    def test_a_window_that_belongs_to_another_model_is_not_used(self):
        # the user changed the model: the last response is the new model's, the hook's last event still the old one's
        self.write(reply("m1", model=SMALL, i=5))
        self.session(model=MODEL, limit=1000000)
        self.assertNotIn("context_limit", self.one(self.look()))

    def test_a_suffix_in_brackets_does_not_make_it_another_model(self):
        self.write(reply("m1", model=MODEL, i=5))
        self.session(model=MODEL + "[1m]", limit=1000000)
        self.assertEqual(self.one(self.look())["context_limit"], 1000000)

    def test_without_any_window_there_is_no_limit_and_no_percentage_to_make(self):
        self.write(reply("m1", i=5))
        self.session(limit=None)
        self.assertNotIn("context_limit", self.one(self.look()))

    def test_the_users_own_limit_fills_in_where_the_payload_has_none(self):
        self.write(reply("m1", model=SMALL, i=5))
        self.session(model=None, limit=None)
        self.prices({SMALL: {"context_limit": 64000}})
        s = self.one(self.look())
        self.assertEqual(s["context_limit"], 64000)
        self.assertNotIn("cost_estimate", s)              # no prices: a limit is not a price

    def test_the_payloads_window_wins_over_the_users(self):
        self.write(reply("m1", model=MODEL, i=5))
        self.session(model=MODEL, limit=900000)
        self.prices({MODEL: {"context_limit": 64000}})
        self.assertEqual(self.one(self.look())["context_limit"], 900000)

    def test_a_window_that_is_not_a_sensible_number_is_not_used(self):
        for bad in (0, -1, "1000000", 1e12, True, [], {}, 12.5e300):
            with self.subTest(limit=bad):
                self.write(reply("m1", i=5))
                self.session(limit=bad)
                self.assertNotIn("context_limit", self.one(self.look()))

    def test_the_model_name_is_plain_capped_text(self):
        self.write(reply("m1", model="x" * 300 + "\x1b[31m<b>&" + "y", i=1))
        self.session(model=None, limit=None)
        s = self.one(self.look())
        self.assertLessEqual(len(s["model"]), 64)
        for ch in s["model"]:
            self.assertTrue(ch.isalnum() or ch in "._:/@+[]-", repr(s["model"]))

    def test_a_model_name_with_nothing_usable_in_it_is_unknown(self):
        self.write(reply("m1", model="<>&\x1b", i=1))
        self.session(model=None, limit=None)
        self.assertEqual(self.one(self.look())["model"], "unknown")


class Incremental(UsageCase):
    def test_a_second_look_reads_only_what_was_appended(self):
        first = reply("m1", i=1, o=1, r=100) + prompt() + other_lines()
        path = self.write(first)
        self.session()
        self.look()
        size = path.stat().st_size
        # damage what has been read, in place and with the same size: a look that read it again would count something else
        with open(path, "r+b") as f:
            f.write(b"\xff" * (len(first) - 1))
        self.assertEqual(path.stat().st_size, size)
        self.append(reply("m2", i=2, o=2, r=200))
        s = self.one(self.look())
        self.assertEqual(s["total_tokens"], split_tokens(i=3, o=3, r=300))
        self.assertEqual(s["context_tokens"], 202)

    def test_the_cache_says_how_far_it_read_and_nothing_is_written_when_nothing_changed(self):
        path = self.write(reply("m1", i=1))
        self.session()
        self.look()
        cached = self.cache_doc()
        self.assertEqual(cached["m"]["off"], path.stat().st_size)
        before = (self.cache / f"{SID}.json").stat().st_mtime_ns
        os.utime(self.cache / f"{SID}.json", ns=(before - 10_000_000_000, before - 10_000_000_000))   # a little older
        mark = (self.cache / f"{SID}.json").stat().st_mtime_ns
        self.look()
        self.assertEqual((self.cache / f"{SID}.json").stat().st_mtime_ns, mark)

    def test_a_response_whose_lines_are_split_over_two_looks_is_counted_once(self):
        self.write(reply("m1", i=7, o=9, r=11, w=13, blocks=2)[:-1].rsplit("\n", 1)[0] + "\n")    # its first line only
        self.session()
        self.assertEqual(self.one(self.look())["total_tokens"], split_tokens(i=7, o=9, r=11, w=13))
        self.write(reply("m1", i=7, o=9, r=11, w=13, blocks=3))                                  # the whole response now
        # (the file was rewritten, so this also checks that a file that grew, whatever its first bytes, is read from where it was)
        self.assertEqual(self.one(self.look())["total_tokens"], split_tokens(i=7, o=9, r=11, w=13))

    def test_the_next_line_of_the_same_response_replaces_the_count_it_had(self):
        # the last line of a response that is being written can carry a smaller or a larger usage than the first
        first = reply("m1", i=1, o=5, r=100)
        self.write(first)
        self.session()
        self.look()
        self.append(reply("m1", i=1, o=40, r=100))
        s = self.one(self.look())
        self.assertEqual(s["total_tokens"], split_tokens(i=1, o=40, r=100))

    def test_a_line_that_is_still_being_written_is_not_read_until_it_is_complete(self):
        whole = reply("m2", i=2, o=2, r=200)
        self.write(reply("m1", i=1, o=1, r=100) + whole[:len(whole) // 2])
        self.session()
        s = self.one(self.look())
        self.assertEqual(s["total_tokens"], split_tokens(i=1, o=1, r=100))
        self.assertEqual(self.cache_doc()["m"]["off"], len(reply("m1", i=1, o=1, r=100).encode()))
        self.append(whole[len(whole) // 2:])
        s = self.one(self.look())
        self.assertEqual(s["total_tokens"], split_tokens(i=3, o=3, r=300))
        self.assertEqual(s["context_tokens"], 202)

    def test_a_file_with_no_newline_at_all_gives_nothing_yet_and_does_not_hang(self):
        self.write(reply("m1", i=1).rstrip("\n"))
        self.session()
        doc = self.look()
        self.assertEqual(self.one(doc)["tokens"], 0)
        self.append("\n")
        self.assertEqual(self.one(self.look())["total_tokens"], split_tokens(i=1))

    def test_a_transcript_that_was_replaced_by_another_file_is_read_from_the_start(self):
        self.write(reply("m1", i=1, o=1, r=1000) + reply("m2", i=1, o=1, r=2000))
        self.session()
        self.look()
        os.replace(self.write(reply("n1", i=5, o=5, r=50), sid="other"), self.tpath())     # a new file, a new inode
        s = self.one(self.look())
        self.assertEqual(s["total_tokens"], split_tokens(i=5, o=5, r=50))
        self.assertEqual(s["context_tokens"], 55)

    def test_a_transcript_that_was_emptied_and_written_again_under_the_same_inode_is_read_from_the_start(self):
        old = reply("m1", i=1, o=1, r=1000) + reply("m2", i=1, o=1, r=2000)
        path = self.write(old)
        self.session()
        self.look()
        inode = path.stat().st_ino
        new = reply("n1", i=7, o=7, r=50, text="a longer invented reply than before " * 5) + reply("n2", i=8, o=8, r=60, text="and another " * 30) \
            + reply("n3", i=9, o=9, r=70)
        self.assertGreater(len(new.encode()), len(old.encode()))
        self.assertNotEqual(new.encode()[len(old.encode()) - 1:len(old.encode())], b"\n")      # the case this guard sees
        with open(path, "r+b") as f:
            f.truncate(0)
            f.write(new.encode())
        self.assertEqual(path.stat().st_ino, inode)
        s = self.one(self.look())
        self.assertEqual(s["total_tokens"], split_tokens(i=24, o=24, r=180))
        self.assertEqual(s["context_tokens"], 9 + 70)

    def test_a_transcript_that_shrank_is_read_from_the_start(self):
        path = self.write(reply("m1", i=1, o=1, r=1000) + reply("m2", i=1, o=1, r=2000))
        self.session()
        self.look()
        with open(path, "r+b") as f:
            f.truncate(0)
        self.append(reply("n1", i=5, o=5, r=50))
        self.assertEqual(self.one(self.look())["total_tokens"], split_tokens(i=5, o=5, r=50))

    def test_looks_at_every_stage_add_up_to_one_look_at_the_end(self):
        parts = [reply(f"m{n}", i=n, o=2 * n, r=100 * n, w=n, blocks=1 + n % 3) + (prompt() if n % 2 else boundary() if n % 5 == 0 else "")
                 for n in range(1, 40)]
        self.write("")
        self.session()
        for part in parts:
            self.append(part)
            step = self.one(self.look())
        # a fresh look at the finished file
        for p in self.cache.glob("*"):
            p.unlink()
        whole = self.one(self.look())
        self.assertEqual(step["total_tokens"], whole["total_tokens"])
        self.assertEqual(step.get("context_tokens"), whole.get("context_tokens"))

    def test_a_budget_reads_the_file_in_steps_and_says_so(self):
        text = "".join(reply(f"m{n}", i=1, o=1, r=10) for n in range(1, 61))
        self.write(text)
        self.session()
        size = len(text.encode())
        step = size // 4
        seen = []
        for _ in range(12):
            s = self.one(self.look(CLAWD_USAGE_MAX_SCAN=str(step)))
            seen.append((s["tokens"], s["complete"]))
            if s["complete"]:
                break
        tokens = [t for t, _ in seen]
        self.assertEqual(tokens, sorted(tokens))                 # it only grows
        self.assertFalse(seen[0][1], seen)                       # the first look was not the whole file
        self.assertTrue(seen[-1][1], seen)
        self.assertEqual(seen[-1][0], 60 * 2)
        self.assertEqual(self.one(self.look())["total_tokens"], split_tokens(i=60, o=60, r=600))

    def test_a_single_line_longer_than_the_budget_is_read_whole_and_the_budget_is_not_exceeded_by_more_than_that_line(self):
        first = reply("m1", i=1, o=1, r=10, text="x" * 5000)
        second = reply("m2", i=2, o=2, r=20)
        third = reply("m3", i=4, o=4, r=40)
        self.write(first + second + third)
        self.session()
        s = self.one(self.look(CLAWD_USAGE_MAX_SCAN="1000"))
        # the first look read the long response (counted, whole) and stopped at the end of its line: not at the end of the file
        self.assertEqual(s["total_tokens"], split_tokens(i=1, o=1, r=10))
        self.assertFalse(s["complete"])
        self.assertEqual(self.cache_doc()["m"]["off"], len(first.encode()))
        for _ in range(6):
            s = self.one(self.look(CLAWD_USAGE_MAX_SCAN="1000"))
            if s["complete"]:
                break
        self.assertTrue(s["complete"], s)
        self.assertEqual(s["total_tokens"], split_tokens(i=7, o=7, r=70))        # nothing was given up
        self.append(reply("m4", i=8, o=8, r=80))
        self.assertEqual(self.one(self.look(CLAWD_USAGE_MAX_SCAN="1000"))["total_tokens"]["input"], 15)

    def test_a_line_longer_than_the_budget_that_is_still_being_written_is_waited_for(self):
        first = reply("m1", i=1, o=1, r=10, text="x" * 5000)
        self.write(first[:-1])                                                    # no newline yet
        self.session()
        s = self.one(self.look(CLAWD_USAGE_MAX_SCAN="1000"))
        self.assertEqual(s["tokens"], 0)
        self.assertEqual(self.cache_doc()["m"]["off"], 0)
        self.append("\n")
        self.assertEqual(self.one(self.look(CLAWD_USAGE_MAX_SCAN="1000"))["total_tokens"], split_tokens(i=1, o=1, r=10))


class Damage(UsageCase):
    def test_a_line_that_is_not_json_is_skipped_and_the_ones_after_it_are_read(self):
        self.write(reply("m1", i=1, o=1) + '{"type":"assistant","message":{"id":"x","model":\n' + "\x00\x01\x02 binary \xff\n"
                   + '{"type":"assistant"' + "\n" + reply("m2", i=2, o=2))
        self.session()
        s = self.one(self.look())
        self.assertEqual(s["total_tokens"], split_tokens(i=3, o=3))
        self.assertEqual(s["context_tokens"], 2)

    def test_invalid_utf8_in_a_line_does_not_stop_the_look(self):
        path = self.tpath()
        path.write_bytes(reply("m1", i=1, o=1).encode() + b'{"type":"user","message":"\xff\xfe\xfd"}\n' + reply("m2", i=2, o=2).encode())
        self.session()
        self.assertEqual(self.one(self.look())["total_tokens"], split_tokens(i=3, o=3))

    def test_json_that_is_not_an_object_is_skipped(self):
        self.write('[1,2,3]\n"text"\n42\nnull\ntrue\n' + reply("m1", i=1))
        self.session()
        self.assertEqual(self.one(self.look())["total_tokens"], split_tokens(i=1))

    def test_an_empty_file_and_a_file_of_empty_lines(self):
        for body in ("", "\n\n\n", "   \n"):
            with self.subTest(body=body):
                self.write(body)
                self.session()
                self.assertEqual(self.one(self.look())["tokens"], 0)

    def test_a_cache_that_is_damaged_is_started_again(self):
        self.write(reply("m1", i=1, o=1))
        self.session()
        self.look()
        for text in ("", "not json", "[]", '{"m":5}', '{"m":{"off":"x","ino":null,"st":3}}', '{"v":1,"m":{"off":99999999,"ino":1}}'):
            with self.subTest(cache=text):
                (self.cache / f"{SID}.json").write_text(text)
                self.assertEqual(self.one(self.look())["total_tokens"], split_tokens(i=1, o=1))

    def test_a_session_file_that_is_damaged_costs_only_itself(self):
        self.write(reply("m1", i=1))
        self.session()
        (self.sessions / SID2).with_suffix(".json").write_text('{"session_id":"x"')
        (self.sessions / SID3).with_suffix(".json").write_text(json.dumps({"session_id": SID3, "pid": "x", "usage": 5}))
        doc = self.look()
        self.assertEqual([s["session_id"] for s in doc["sessions"]], [SID])


class Unreadable(UsageCase):
    def check_nothing(self):
        doc = self.look()
        self.assertEqual(doc["sessions"], [])
        self.assertTrue(doc["enabled"])

    def test_a_transcript_that_is_not_there(self):
        self.session()
        self.check_nothing()

    def test_a_transcript_that_cannot_be_read(self):
        if os.geteuid() == 0:
            self.skipTest("root reads everything")
        path = self.write(reply("m1", i=1))
        path.chmod(0)
        self.addCleanup(path.chmod, 0o600)
        self.session()
        self.check_nothing()

    def test_paths_that_are_not_transcripts_are_not_opened(self):
        outside = self.tmp / "outside.txt"
        outside.write_text(reply("m1", i=1))
        self.write(reply("m1", i=1), sid="real")
        link = self.claude / "link.jsonl"
        link.symlink_to(self.tpath("real"))
        folder = self.claude / "folder.jsonl"
        folder.mkdir()
        fifo = self.claude / "fifo.jsonl"
        os.mkfifo(fifo)
        for name, path in [("no extension", str(outside)), ("relative", "claude/projects/x.jsonl"), ("empty", ""), ("a link", str(link)),
                           ("a folder", str(folder)), ("a pipe", str(fifo)), ("dots", str(self.claude) + "/../" + self.claude.name + "/real.jsonl"),
                           ("a line break", str(self.claude) + "/a\nb.jsonl"), ("a tab", str(self.claude) + "/a\tb.jsonl"),
                           ("not a string", 5), ("a list", ["x"]), ("too long", "/" + "a" * 3000 + ".jsonl"), ("null", None)]:
            with self.subTest(path=name):
                self.session(transcript=path)
                self.check_nothing()

    def test_a_session_whose_process_is_gone_is_not_live(self):
        self.write(reply("m1", i=1))
        self.session(pid=2 ** 22 + 12345, pid_start="1")
        self.check_nothing()

    def test_a_pid_that_was_reused_is_not_the_session(self):
        self.write(reply("m1", i=1))
        self.session(pid_start="1")           # this process, but it did not start at tick 1
        self.check_nothing()

    def test_a_session_file_without_the_usage_key_is_one_the_hook_did_not_record_for(self):
        self.write(reply("m1", i=1))
        doc = self.session()
        del doc["usage"]
        (self.sessions / f"{SID}.json").write_text(json.dumps(doc))
        self.check_nothing()

    def test_a_missing_state_folder_is_an_empty_answer(self):
        import shutil
        shutil.rmtree(self.state)
        doc = self.look()
        self.assertEqual((doc["sessions"], doc["accounts"]), ([], []))


class Privacy(UsageCase):
    def planted(self):
        """A transcript with the marker everywhere text can be."""
        m = MARKER
        lines = [
            {"type": "user", "isSidechain": False, "message": {"role": "user", "content": f"please do {m}"}},
            {"type": "assistant", "isSidechain": False, "requestId": f"req_{m}", "uuid": f"u-{m}", "cwd": f"/home/user/{m}",
             "message": {"id": "msg_planted", "model": MODEL, "role": "assistant", "stop_reason": "end_turn",
                         "content": [{"type": "thinking", "thinking": f"hm {m}"}, {"type": "text", "text": f"hi {m}"},
                                     {"type": "tool_use", "id": f"toolu_{m}", "name": f"Tool{m}", "input": {"command": f"echo {m}", "model": m}}],
                         "usage": dict(usage_of(10, 20, 30, 40), service_tier=m, inference_geo=m)}},
            {"type": "user", "isSidechain": False, "toolUseResult": {"stdout": m}, "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "toolu_x", "content": f"output {m}"}]}},
            {"type": "system", "subtype": "compact_boundary", "content": f"summary {m}", "compactMetadata": {"trigger": m}},
            {"type": "last-prompt", "lastPrompt": m}, {"type": "ai-title", "aiTitle": m},
            {"type": "assistant", "isSidechain": False, "message": {"id": "msg_planted2", "model": MODEL, "content": [{"type": "text", "text": m}],
                                                                    "usage": usage_of(1, 2, 3, 4)}},
        ]
        return "".join(dumps(l) for l in lines)

    def test_no_text_of_a_transcript_reaches_the_answer_the_cache_or_stderr(self):
        self.write(self.planted())
        self.write_agent(self.planted())
        self.session()
        for round_ in range(3):                 # a first look, and two more (one reads nothing, the next reads an append)
            done = self.run_usage()
            self.assertEqual(done.returncode, 0)
            self.assertNotIn(MARKER.encode(), done.stdout)
            self.assertNotIn(MARKER.encode(), done.stderr)
            self.assertNotIn(MARKER, self.all_state_text())
            if round_ == 1:
                self.append(self.planted())
        doc = json.loads(done.stdout)
        # and the numbers were read: both responses of the lead and of the subagent, three times over for the lead
        self.assertEqual(self.one(doc)["total_tokens"]["input"], (10 + 1) * 2 + (10 + 1))

    def test_the_cache_holds_numbers_model_names_and_one_id_and_nothing_else(self):
        self.write(self.planted())
        self.session()
        self.look()
        cached = self.cache_doc()

        def check(node, path="$"):
            if isinstance(node, dict):
                for k, v in node.items():
                    self.assertRegex(k, r"^[A-Za-z0-9._:/@+\[\]-]{1,128}$", path)
                    check(v, f"{path}.{k}")
            elif isinstance(node, list):
                for n, v in enumerate(node):
                    check(v, f"{path}[{n}]")
            elif isinstance(node, str):
                self.assertRegex(node, r"^[A-Za-z0-9._:/@+\[\]#-]{1,64}$", path)     # a model, an id, a colour, a label
            else:
                self.assertTrue(node is None or isinstance(node, (int, bool)), (path, node))
        check(cached)

    def hostile_names(self):
        """A transcript whose ids and model names are not what a response has: the marker in `$(...)`, with line breaks, 500 characters
        long, and in a model name after its 64th character (what is cut off is not kept)."""
        hostile_id = "msg_$(echo " + MARKER + ")\n`" + MARKER + "`" + "x" * 500
        hostile_model = "y" * 70 + MARKER + "$(" + MARKER + ")\n" + "z" * 500
        lines = []
        for mid, model in ((hostile_id, MODEL), ("msg_ok", hostile_model), (hostile_id, hostile_model)):
            lines.append(dumps({"type": "assistant", "isSidechain": False, "message": {
                "id": mid, "model": model, "content": [{"type": "text", "text": "an invented reply"}], "usage": usage_of(3, 4, 5, 6)}}))
        return "".join(lines)

    def test_a_marker_in_a_message_id_or_a_model_name_is_not_kept_unless_it_is_a_name_or_an_id(self):
        self.write(self.hostile_names())
        self.write_agent(self.hostile_names())
        self.session()
        for _ in range(2):
            done = self.run_usage()
            self.assertEqual(done.returncode, 0)
            self.assertNotIn(MARKER.encode(), done.stdout)
            self.assertNotIn(MARKER.encode(), done.stderr)
            self.assertNotIn(MARKER, self.all_state_text())
        s = self.one(json.loads(done.stdout))
        self.assertEqual(s["total_tokens"]["input"], 2 * 3 * 3)          # the three responses of each file were counted
        self.assertLessEqual(len(s["model"]), 64)
        for response in self.cache_doc()["m"]["st"]["t"], self.cache_doc()["a"]["agent-a1"]["st"]["t"]:
            for name in response:
                self.assertLessEqual(len(name), 64)
        self.assertEqual(self.cache_doc()["m"]["st"]["last"]["id"], "")        # an id that is not a plain one is no id

    def test_no_text_is_in_the_arguments_or_the_environment_of_the_programs_a_look_starts(self):
        """Samples /proc/<pid>/cmdline and environ of every process below the look while it reads 60 MB of transcript that carries the marker."""
        total = n = 0
        with open(self.tpath(), "w", encoding="utf-8") as f:
            while total < 60 * 1024 * 1024:
                n += 1
                chunk = reply(f"m{n}", i=1, o=1, r=1, w=1, text=MARKER * 30, blocks=3) + prompt(MARKER * 100) + tool_result(MARKER * 100)
                f.write(chunk)
                total += len(chunk.encode())
        self.session()
        proc = subprocess.Popen([str(STATUS), "usage"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env())
        seen_programs = set()
        sampled = 0

        def children(pid, out):
            try:
                with open(f"/proc/{pid}/task/{pid}/children") as fh:
                    kids = fh.read().split()
            except OSError:
                return
            for kid in kids:
                out.append(int(kid))
                children(int(kid), out)

        while proc.poll() is None:
            pids = [proc.pid]
            children(proc.pid, pids)
            for pid in pids:
                for name in ("cmdline", "environ"):
                    try:
                        with open(f"/proc/{pid}/{name}", "rb") as fh:
                            data = fh.read()
                    except OSError:
                        continue
                    sampled += 1
                    self.assertNotIn(MARKER.encode(), data, f"{name} of process {pid}")
                    if name == "cmdline":
                        seen_programs.add(data.split(b"\0")[0].rsplit(b"/", 1)[-1])
        out, err = proc.communicate()
        self.assertEqual(proc.returncode, 0)
        self.assertGreater(sampled, 20)
        self.assertIn(b"jq", seen_programs, "the sampling did not catch jq at work: " + repr(seen_programs))
        self.assertNotIn(MARKER.encode(), out + err)
        self.assertEqual(self.one(json.loads(out))["total_tokens"]["input"], n)

    def test_the_session_file_is_all_that_is_read_besides_the_transcripts(self):
        # the hook's session file holds the detail line (a tool command); it is read for the numbers' sake and none of it is kept
        self.write(reply("m1", i=1))
        self.session(detail=f"Bash · echo {MARKER}", cwd=f"/home/user/{MARKER}", project=MARKER)
        done = self.run_usage()
        self.assertNotIn(MARKER.encode(), done.stdout)
        self.assertNotIn(MARKER, self.all_state_text())


class Switch(UsageCase):
    SHIMS = ("jq", "tail", "head", "grep", "stat", "wc", "cat", "sed", "awk", "sort", "dd", "od", "tr", "cut", "find", "ls", "xargs",
             "python3", "node")

    def shims(self):
        """A folder of stand-ins for every program a look could start to read a file with: each one logs and fails."""
        folder = self.tmp / "shims"
        folder.mkdir()
        log = self.tmp / "shims.log"
        for name in self.SHIMS:
            path = folder / name
            path.write_text(f'#!/bin/bash\necho "{name} $*" >> "{log}"\nexit 99\n')
            path.chmod(0o755)
        return folder, log

    def test_with_usage_turned_off_nothing_is_read_not_even_the_session_files(self):
        self.write(reply("m1", i=1, o=1))
        self.session()
        (self.state / "no-usage").touch()
        # a pipe where a file is read would make the reader hang, and a program started would be logged by its stand-in
        os.mkfifo(self.config / "prices.json")
        shims, log = self.shims()
        done = self.run_usage(timeout=10, PATH=f"{shims}:{os.environ['PATH']}")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr, b"")
        self.assertEqual(json.loads(done.stdout), {"enabled": False, "now": NOW, "priced": False, "sessions": [], "accounts": []})
        self.assertFalse(log.exists(), log.read_text() if log.exists() else "")

    def test_switching_it_off_removes_what_was_cached_and_nothing_else(self):
        self.write(reply("m1", i=1))
        self.session()
        self.look()
        self.assertTrue((self.cache / f"{SID}.json").exists())
        (self.state / "history").mkdir()
        (self.state / "history" / "keep.jsonl").write_text("{}\n")
        (self.state / "no-usage").touch()
        self.look()
        self.assertEqual(sorted(p.name for p in self.cache.glob("*")) if self.cache.exists() else [], [])
        self.assertTrue((self.state / "history" / "keep.jsonl").exists())
        self.assertTrue((self.sessions / f"{SID}.json").exists())
        # and on again: the numbers are back, read from the start
        (self.state / "no-usage").unlink()
        self.assertEqual(self.one(self.look())["total_tokens"], split_tokens(i=1))

    def test_the_sessions_poll_removes_the_cache_too_and_says_usage_is_off(self):
        self.write(reply("m1", i=1))
        self.session()
        self.look()
        self.assertTrue((self.cache / f"{SID}.json").exists())
        sessions = lambda: json.loads(subprocess.run([str(STATUS), "sessions"], capture_output=True, env=self.env()).stdout)
        self.assertIs(sessions()["usage"], True)
        self.assertTrue(self.cache.exists())                            # on: it is left alone
        (self.state / "no-usage").touch()
        doc = sessions()
        self.assertIs(doc["usage"], False)
        self.assertFalse(self.cache.exists())
        self.assertEqual([s["session_id"] for s in doc["sessions"]], [SID])      # the sessions themselves are as ever
        self.assertTrue((self.sessions / f"{SID}.json").exists())

    def test_the_sessions_poll_does_not_follow_a_link_where_the_cache_is(self):
        victim = self.tmp / "victim"
        victim.mkdir()
        (victim / f"{SID}.json").write_text("keep me")
        self.cache.symlink_to(victim)
        (self.state / "no-usage").touch()
        subprocess.run([str(STATUS), "sessions"], capture_output=True, env=self.env())
        self.assertEqual((victim / f"{SID}.json").read_text(), "keep me")

    def test_a_folder_or_a_link_in_the_place_of_the_cache_is_not_followed_when_it_is_cleared(self):
        victim = self.tmp / "victim"
        victim.mkdir()
        (victim / f"{SID}.json").write_text("keep me")
        self.cache.symlink_to(victim)
        (self.state / "no-usage").touch()
        self.look()
        self.assertEqual((victim / f"{SID}.json").read_text(), "keep me")

    def test_no_usage_does_not_turn_off_the_history_or_the_sessions(self):
        (self.state / "no-usage").touch()
        done = subprocess.run([str(STATUS), "sessions"], capture_output=True, env=self.env())
        doc = json.loads(done.stdout)
        self.assertEqual((doc["history"], doc["sessions"]), (True, []))


class Cache(UsageCase):
    def test_the_cache_folder_is_private_and_so_are_its_files(self):
        self.write(reply("m1", i=1))
        self.session()
        self.look()
        self.assertEqual(stat.S_IMODE(self.cache.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((self.cache / f"{SID}.json").stat().st_mode), 0o600)
        self.assertEqual(sorted(p.name for p in self.cache.iterdir()), [f"{SID}.json"])      # no temporary file is left

    def test_a_session_id_that_is_not_a_plain_name_gets_no_file(self):
        self.write(reply("m1", i=1))
        self.session()
        for bad in ("a b", "a;b", "x" * 200, "ab.cd", "é", "a$b", "a`b"):
            with self.subTest(sid=bad):
                doc = self.session()
                doc["session_id"] = bad
                (self.sessions / f"{bad}.json").write_text(json.dumps(doc))
                self.look()
                (self.sessions / f"{bad}.json").unlink()
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["claude", "config", "home", "state"])
        self.assertEqual(sorted(p.name for p in self.cache.glob("*")), [f"{SID}.json"])

    def test_a_session_file_whose_name_and_id_differ_is_not_trusted(self):
        doc = self.session()
        doc["session_id"] = SID2
        (self.sessions / f"{SID}.json").write_text(json.dumps(doc))
        self.write(reply("m1", i=1))
        self.assertEqual(self.look()["sessions"], [])

    def test_a_link_in_the_cache_folder_is_neither_read_nor_written_through(self):
        self.write(reply("m1", i=1))
        self.session()
        self.cache.mkdir()
        victim = self.tmp / "victim.json"
        victim.write_text("keep me")
        (self.cache / f"{SID}.json").symlink_to(victim)
        self.look()
        self.assertEqual(victim.read_text(), "keep me")

    def test_a_link_to_a_folder_in_the_place_of_a_cache_file_is_replaced_and_not_followed(self):
        self.write(reply("m1", i=1))
        self.session()
        self.cache.mkdir()
        victim = self.tmp / "victim-folder"
        victim.mkdir()
        (self.cache / f"{SID}.json").symlink_to(victim, target_is_directory=True)
        self.assertEqual(self.one(self.look())["total_tokens"]["input"], 1)
        self.assertEqual(list(victim.iterdir()), [])
        self.assertTrue((self.cache / f"{SID}.json").is_file() and not (self.cache / f"{SID}.json").is_symlink())

    def test_what_a_session_left_is_kept_for_a_day_and_then_goes(self):
        self.write(reply("m1", i=1))
        self.session()
        self.look()
        (self.sessions / f"{SID}.json").unlink()                        # the session ended
        self.look()
        self.assertTrue((self.cache / f"{SID}.json").exists())
        self.look(CLAWD_NOW=str(NOW + 86400 - 5))
        self.assertTrue((self.cache / f"{SID}.json").exists())
        self.look(CLAWD_NOW=str(NOW + 86400 + 5))
        self.assertFalse((self.cache / f"{SID}.json").exists())

    def test_clean_up_leaves_what_it_does_not_know_alone(self):
        self.look()
        self.cache.mkdir(exist_ok=True)
        (self.cache / "notes.txt").write_text("x")
        (self.cache / "sub").mkdir()
        (self.cache / ".keep").write_text("x")
        self.look(CLAWD_NOW=str(NOW + 10 * 86400))
        self.assertEqual(sorted(p.name for p in self.cache.iterdir()), [".keep", "notes.txt", "sub"])

    def test_an_old_temporary_file_of_the_expected_shape_goes_and_a_young_one_stays(self):
        self.write(reply("m1", i=1))
        self.session()
        self.look()
        old = self.cache / f".{SID}.123.tmp"
        young = self.cache / f".{SID}.456.tmp"
        old.write_text("x")
        young.write_text("x")
        mtime = os.stat(old).st_mtime
        os.utime(old, (mtime - 600, mtime - 600))
        self.look(CLAWD_NOW=str(int(mtime) + 5))
        self.assertFalse(old.exists())
        self.assertTrue(young.exists())

    def test_the_cache_of_a_session_that_ended_is_counted_for_its_account_until_it_expires(self):
        self.write(reply("m1", i=10, o=20, r=5000, w=30))
        self.session()
        self.look()
        (self.sessions / f"{SID}.json").unlink()
        doc = self.look()
        self.assertEqual(doc["sessions"], [])
        self.assertEqual(doc["accounts"], [{"label": "Personal", "color": "#ffe08a", "sessions": 0, "tokens": 0,
                                            "total_tokens": split_tokens(), "ended": {"sessions": 1, "tokens": 60}}])
        doc = self.look(CLAWD_NOW=str(NOW + 90000))
        self.assertEqual(doc["accounts"], [])


class Subagents(UsageCase):
    def test_subagents_are_part_of_the_session_total_and_the_context_is_the_leads(self):
        self.write(reply("m1", i=1, o=10, r=1000, w=5))
        self.write_agent(reply("a1", model=SMALL, i=100, o=200, r=3000, w=7, side=True, blocks=2) + reply("a2", model=SMALL, i=1, o=1, r=1, side=True),
                         name="agent-a1")
        self.write_agent(reply("b1", model=SMALL, i=9, o=9, side=True), name="agent-b2")
        self.session()
        s = self.one(self.look())
        self.assertEqual(s["total_tokens"], split_tokens(i=1 + 100 + 1 + 9, o=10 + 200 + 1 + 9, r=1000 + 3000 + 1, w=5 + 7))
        self.assertEqual(s["agent_tokens"], (100 + 200 + 7) + (1 + 1) + (9 + 9))
        self.assertEqual(s["tokens"], (1 + 10 + 5) + s["agent_tokens"])
        self.assertEqual(s["context_tokens"], 1 + 1000 + 5)            # the lead's last request, whatever the subagents sent
        self.assertEqual(s["model"], MODEL)

    def test_a_subagent_that_goes_on_is_read_from_where_it_was(self):
        self.write(reply("m1", i=1))
        path = self.write_agent(reply("a1", i=10, side=True, text="x" * 400))
        self.session()
        self.look()
        with open(path, "r+b") as f:
            f.write(b"\xff" * 100)                                        # damage what was read
        with open(path, "a") as f:
            f.write(reply("a2", i=5, side=True))
        self.assertEqual(self.one(self.look())["total_tokens"]["input"], 1 + 10 + 5)

    def test_a_new_subagent_file_is_found_and_a_finished_one_is_not_read_again(self):
        self.write(reply("m1", i=1))
        self.write_agent(reply("a1", i=10, side=True), name="agent-first")
        self.session()
        self.look()
        before = self.cache_doc()["a"]["agent-first"]
        self.write_agent(reply("a2", i=100, side=True), name="agent-second")
        s = self.one(self.look())
        self.assertEqual(s["total_tokens"]["input"], 1 + 10 + 100)
        self.assertEqual(self.cache_doc()["a"]["agent-first"], before)

    def test_files_in_the_subagents_folder_that_are_not_agent_transcripts_are_left_alone(self):
        self.write(reply("m1", i=1))
        folder = self.agent_dir()
        (folder / "agent-x.meta.json").write_text(json.dumps({"agentType": "x", "usage": usage_of(500)}))
        (folder / "notes.jsonl").write_text(reply("z", i=500, side=True))
        (folder / "agent-has space.jsonl").write_text(reply("z", i=500, side=True))
        (folder / "agent-link.jsonl").symlink_to(self.tpath())
        (folder / "agent-dir.jsonl").mkdir()
        self.session()
        self.assertEqual(self.one(self.look())["total_tokens"]["input"], 1)

    def test_a_subagent_file_that_is_cut_short_costs_only_itself(self):
        self.write(reply("m1", i=1))
        self.write_agent(reply("a1", i=10, side=True) + '{"type":"assistant","message":{"id":"a2","mod', name="agent-cut")
        self.write_agent("", name="agent-empty")
        self.session()
        self.assertEqual(self.one(self.look())["total_tokens"]["input"], 11)

    def test_more_subagent_files_than_the_cap_make_the_answer_incomplete(self):
        self.write(reply("m1", i=1))
        for n in range(6):
            self.write_agent(reply(f"a{n}", i=1, side=True), name=f"agent-n{n}")
        self.session()
        s = self.one(self.look(CLAWD_USAGE_MAX_AGENTS="4"))
        self.assertFalse(s["complete"])
        self.assertEqual(s["total_tokens"]["input"], 1 + 4)


class Prices(UsageCase):
    def setUp(self):
        super().setUp()
        self.write(reply("m1", model=MODEL, i=1_000_000, o=500_000, r=2_000_000, w=100_000))
        self.session()

    TABLE = {MODEL: {"input": 3.0, "output": 15.0, "cache_read": 0.3, "cache_write": 3.75}}

    def test_without_a_price_table_there_is_no_estimate_at_all(self):
        doc = self.look()
        self.assertIs(doc["priced"], False)
        self.assertNotIn("currency", doc)
        self.assertNotIn("cost_estimate", self.one(doc))
        self.assertNotIn("cost_estimate", doc["accounts"][0])

    def test_with_prices_the_estimate_is_tokens_times_the_price_per_million(self):
        self.prices(self.TABLE)
        doc = self.look()
        self.assertIs(doc["priced"], True)
        self.assertEqual(doc["currency"], "$")
        expect = 1 * 3.0 + 0.5 * 15.0 + 2 * 0.3 + 0.1 * 3.75
        self.assertAlmostEqual(self.one(doc)["cost_estimate"], expect, places=6)
        acct = doc["accounts"][0]
        self.assertAlmostEqual(acct["cost_estimate"], expect, places=6)
        self.assertEqual(acct["cost_sessions"], 1)

    def test_the_currency_symbol_is_the_users(self):
        self.prices(self.TABLE, currency="€")
        self.assertEqual(self.look()["currency"], "€")
        self.prices(self.TABLE, currency="a" * 40 + "\x1b")
        self.assertLessEqual(len(self.look()["currency"]), 3)
        self.prices(self.TABLE, currency=5)
        self.assertEqual(self.look()["currency"], "$")

    def test_a_model_with_no_price_gives_no_estimate_for_the_session(self):
        self.prices({SMALL: self.TABLE[MODEL]})
        doc = self.look()
        self.assertIs(doc["priced"], True)               # a table exists
        self.assertNotIn("cost_estimate", self.one(doc))
        self.assertNotIn("cost_estimate", doc["accounts"][0])

    def test_a_price_that_lacks_one_of_the_four_gives_no_estimate(self):
        for missing in ("input", "output", "cache_read", "cache_write"):
            with self.subTest(missing=missing):
                row = {k: v for k, v in self.TABLE[MODEL].items() if k != missing}
                self.prices({MODEL: row})
                self.assertNotIn("cost_estimate", self.one(self.look()))

    def test_prices_that_are_not_numbers_are_not_prices(self):
        for bad in ("3", None, -1, True, [], {}, 1e30):
            with self.subTest(price=bad):
                row = dict(self.TABLE[MODEL], output=bad)
                self.prices({MODEL: row})
                self.assertNotIn("cost_estimate", self.one(self.look()))

    def test_a_price_table_that_is_damaged_is_no_table(self):
        for text in ("", "not json", "[]", "5", '{"models":5}', '{"models":[1]}', '{"models":{"x":5}}'):
            with self.subTest(text=text):
                (self.config / "prices.json").write_text(text)
                doc = self.look()
                self.assertIs(doc["priced"], False)
                self.assertNotIn("cost_estimate", self.one(doc))

    def test_a_price_table_that_is_not_a_plain_file_is_not_opened(self):
        (self.config / "prices.json").unlink(missing_ok=True)
        os.mkfifo(self.config / "prices.json")                 # opening it would hang
        done = self.run_usage(timeout=20)
        self.assertEqual(done.returncode, 0)
        self.assertIs(json.loads(done.stdout)["priced"], False)

    def test_a_price_table_of_a_megabyte_is_not_read(self):
        (self.config / "prices.json").write_text(json.dumps({"models": {f"m{n}": self.TABLE[MODEL] for n in range(30000)}}))
        self.assertIs(self.look()["priced"], False)

    def test_the_estimate_is_the_sum_over_the_sessions_priced_and_says_how_many_were(self):
        self.write(reply("m1", model=SMALL, i=1_000_000), sid=SID2)
        self.session(sid=SID2, model=SMALL)
        self.prices(self.TABLE)
        acct = self.look()["accounts"][0]
        self.assertEqual(acct["sessions"], 2)
        self.assertEqual(acct["cost_sessions"], 1)               # the second session's model has no price
        self.assertAlmostEqual(acct["cost_estimate"], 1 * 3.0 + 0.5 * 15.0 + 2 * 0.3 + 0.1 * 3.75, places=6)


class ShippedExample(UsageCase):
    def test_the_example_price_table_is_valid_and_carries_no_real_model_or_price(self):
        import shutil
        from tests.usage_helpers import ROOT
        text = (ROOT / "config" / "prices.example.json").read_text(encoding="utf-8")
        table = json.loads(text)
        for name in table["models"]:
            self.assertTrue(name.startswith("example-model-"), name)
        # (the words are written backwards so that this file names no real model either)
        for word in ("edualc", "cipohtna", "supo", "tennos", "ukiah", "tpg", "inimeg"):
            self.assertNotIn(word[::-1], json.dumps(table["models"]).lower())
        self.assertIn("Nothing here is a real price", text)
        shutil.copy(ROOT / "config" / "prices.example.json", self.config / "prices.json")
        self.write(reply("m1", model="example-model-large", i=1_000_000, o=1_000_000, r=1_000_000, w=1_000_000))
        self.session(model="example-model-large", limit=None)
        doc = self.look()
        self.assertIs(doc["priced"], True)
        s = self.one(doc)
        self.assertAlmostEqual(s["cost_estimate"], 1.0 + 2.0 + 3.0 + 4.0)
        self.assertEqual(s["context_limit"], 200000)


class Accounts(UsageCase):
    def test_totals_for_each_account_over_its_live_sessions(self):
        self.write(reply("m1", i=10, o=20, r=1000, w=30), sid=SID)
        self.write(reply("m1", i=1, o=2, r=3, w=4), sid=SID2)
        self.write(reply("m1", i=100, o=200, r=300, w=400), sid=SID3)
        self.session(sid=SID, account=PERSONAL)
        self.session(sid=SID2, account=PERSONAL)
        self.session(sid=SID3, account=WORK)
        doc = self.look()
        by = {a["label"]: a for a in doc["accounts"]}
        self.assertEqual(by["Personal"]["sessions"], 2)
        self.assertEqual(by["Personal"]["tokens"], 60 + 7)
        self.assertEqual(by["Personal"]["total_tokens"], split_tokens(i=11, o=22, r=1003, w=34))
        self.assertEqual(by["Work"]["tokens"], 700)
        self.assertEqual(by["Work"]["color"], "#5aa9e6")
        self.assertEqual([a["label"] for a in doc["accounts"]], ["Work", "Personal"])    # the biggest first

    def test_an_account_that_is_not_in_the_file_is_other_in_grey_and_a_wrong_colour_is_grey(self):
        self.write(reply("m1", i=1))
        self.session(account={"label": "Other", "color": "#c8ced4"})
        self.assertEqual(self.look()["accounts"][0]["color"], "#c8ced4")
        self.session(account={"label": "x" * 100 + "\x1b[0m", "color": "red"})
        acct = self.look()["accounts"][0]
        self.assertEqual(acct["color"], "#c8ced4")
        self.assertLessEqual(len(acct["label"]), 40)
        self.assertNotIn("\x1b", acct["label"])
        self.session(account=None)
        self.assertEqual(self.look()["accounts"][0]["label"], "Other")

    def test_sessions_of_one_account_that_have_no_numbers_are_not_counted_in_it(self):
        self.write(reply("m1", i=5), sid=SID)
        self.session(sid=SID)
        self.session(sid=SID2)                          # no transcript yet
        acct = self.look()["accounts"][0]
        self.assertEqual(acct["sessions"], 1)

    def test_a_dead_session_is_in_ended_and_not_in_live(self):
        self.write(reply("m1", i=5, o=5), sid=SID)
        self.session(sid=SID)
        self.look()
        self.session(sid=SID, pid=2 ** 22 + 999, pid_start="1")          # its process went
        doc = self.look()
        self.assertEqual(doc["sessions"], [])
        acct = doc["accounts"][0]
        self.assertEqual((acct["sessions"], acct["tokens"], acct["ended"]), (0, 0, {"sessions": 1, "tokens": 10}))

    def test_the_live_copy_of_a_session_wins_over_its_cache_in_ended(self):
        self.write(reply("m1", i=5), sid=SID)
        self.session(sid=SID)
        self.look()
        acct = self.look()["accounts"][0]
        self.assertNotIn("ended", acct)


class Together(UsageCase):
    def test_two_looks_at_once_leave_a_cache_that_is_whole(self):
        self.write("".join(reply(f"m{n}", i=1, o=1, r=10) for n in range(1, 400)))
        self.session()
        results = []

        def go():
            results.append(self.run_usage())
        threads = [threading.Thread(target=go) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        for done in results:
            self.assertEqual((done.returncode, done.stderr), (0, b""))
            self.assertEqual(self.one(json.loads(done.stdout))["total_tokens"], split_tokens(i=399, o=399, r=3990))
        self.assertEqual(self.one(self.look())["total_tokens"], split_tokens(i=399, o=399, r=3990))
        self.assertEqual(sorted(p.name for p in self.cache.iterdir()), [f"{SID}.json"])


class Usage(UsageCase):
    def test_a_usage_error(self):
        for args in (["x"], ["--since", "5"], ["a", "b"]):
            with self.subTest(args=args):
                done = self.run_usage(*args)
                self.assertEqual(done.returncode, 2)
                self.assertEqual(done.stdout, b"")

    def test_the_sessions_document_does_not_carry_the_usage_record(self):
        self.session()
        done = subprocess.run([str(STATUS), "sessions"], capture_output=True, env=self.env())
        doc = json.loads(done.stdout)
        self.assertEqual(len(doc["sessions"]), 1)
        self.assertNotIn("usage", doc["sessions"][0])
        self.assertEqual(set(doc), {"sessions", "quiet", "history", "usage", "most_urgent", "waiting"})
        self.assertIs(doc["usage"], True)


if __name__ == "__main__":
    unittest.main()
