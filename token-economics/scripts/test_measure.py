#!/usr/bin/env python3
# Copyright (C) 2026 7sumcreations LLC
# SPDX-License-Identifier: GPL-3.0-only
"""Tests for measure.py, on made-up transcripts. Run: python3 test_measure.py"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
START = int(time.time()) - 5 * 86400


def stamp(minutes):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(START + minutes * 60))


def reply(mid, minutes, read=0, w1=0, w5=0, out=0, model="claude-opus-5-6", content=()):
    return {"type": "assistant", "timestamp": stamp(minutes), "message": {
        "id": mid, "model": model, "content": list(content), "usage": {
            "input_tokens": 0, "output_tokens": out, "cache_read_input_tokens": read,
            "cache_creation_input_tokens": w1 + w5,
            "cache_creation": {"ephemeral_1h_input_tokens": w1, "ephemeral_5m_input_tokens": w5}}}}


class Measure(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = os.path.join(self.tmp.name, "config")
        self.folder = os.path.join(self.config, "projects", "p")
        os.makedirs(self.folder)

    def write(self, name, rows, agent=None):
        path = os.path.join(self.folder, name + ".jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("not json\n" + "".join(json.dumps(r) + "\n" for r in rows))
        if agent:
            with open(path[:-6] + ".meta.json", "w", encoding="utf-8") as fh:
                json.dump({"agentType": agent}, fh)
        return path

    def run_it(self, *args):
        env = dict(os.environ, CLAUDE_CONFIG_DIR=self.config)
        return subprocess.run([sys.executable, "-I", "-B", os.path.join(HERE, "measure.py"), *args],
                              capture_output=True, text=True, env=env, cwd=self.tmp.name)

    def numbers(self):
        got = self.run_it("--all", "--json")
        self.assertEqual(got.returncode, 0, got.stderr)
        return json.loads(got.stdout)

    def test_cost_of_one_reply_counted_once(self):
        # The same reply is written on several lines; the last has the final output count.
        self.write("a", [reply("m1", 0, w1=1_000_000, out=1), reply("m1", 0, w1=1_000_000, out=100_000)])
        self.assertEqual(self.numbers()["total_usd"], 10.0)          # 8 + 0.1 x 20

    def test_forked_chat_history_is_not_counted_twice(self):
        old = [reply("m1", 0, w1=1_000_000)]
        self.write("a", old)
        path = self.write("b", old + [reply("m2", 1, read=1_000_000)])
        os.utime(path, (time.time() + 5,) * 2)
        out = self.numbers()
        self.assertEqual((out["total_usd"], out["sessions"]), (8.2, 2))

    def test_cold_return_and_keepwarm_saving(self):
        self.write("a", [reply("m1", 0, w1=1_000_000), reply("m2", 180, w1=1_000_000)])
        out = self.numbers()
        cold = out["returns_after_cache_expired"]
        self.assertEqual((cold["count"], cold["usd"], cold["back_within_hours"]["2"], cold["back_within_hours"]["4"]),
                         (1, 8.0, 0, 1))
        rows = {r["hours"]: r for r in out["keepwarm"]}
        # 2 h = 2 messages: warm until minute 160, so both were wasted.
        self.assertEqual(rows[2]["net_if_finished_chats_are_closed"], -0.4)
        # 4 h: 3 messages spent, the 8.00 write becomes a 0.20 read.
        self.assertEqual(rows[4]["net_if_finished_chats_are_closed"], 7.2)
        self.assertEqual(rows[4]["net_if_every_chat_is_left_open"], 6.4)

    def test_compaction_is_not_a_cold_return(self):
        self.write("a", [reply("m1", 0, w1=300_000),
                         {"type": "system", "subtype": "compact_boundary", "timestamp": stamp(100),
                          "compactMetadata": {"preTokens": 300_000}},
                         reply("m2", 101, w1=120_000)])
        out = self.numbers()
        self.assertEqual(out["returns_after_cache_expired"]["count"], 0)
        self.assertEqual(out["compactions"], {"count": 1, "before_median": 300_000, "after_median": 120_000})

    def test_five_minute_cache_gets_no_keepwarm_table(self):
        self.write("a", [reply("m1", 0, w5=200_000), reply("m2", 10, w5=200_000)])
        out = self.numbers()
        self.assertEqual((out["cache_lifetime_minutes"], out["keepwarm"]), (5, []))
        self.assertEqual(out["returns_after_cache_expired"]["count"], 1)

    def test_sub_agent_is_named_and_its_slow_waits_counted(self):
        self.write("a", [reply("m1", 0, w1=1000)])
        self.write(os.path.join("a", "subagents", "agent-1"),
                   [reply("s1", 0, w5=1_000_000, model="claude-sonnet-5-6"),
                    reply("s2", 9, w5=1_000_000, model="claude-sonnet-5-6")], agent="builder")
        out = self.numbers()
        self.assertEqual(out["by_agent"][0]["who"], "sub-agent: builder")
        self.assertEqual(out["sub_agent_gaps"], {"count": 1, "usd": 2.5, "most_savable_usd": 2.4})
        self.assertEqual(out["by_agent"][0]["median_per_run"], {"start": 1_000_000, "peak": 1_000_000, "steps": 2})
        # 5 + 0 now; on the 1-hour cache 4 to write once and 0.10 to read: 0.90 less.
        self.assertEqual(out["sub_agents_on_1h_cache_net_usd"], 0.9)

    def test_one_hour_cache_costs_more_without_pauses(self):
        self.write("a", [reply("m1", 0, w1=1000)])
        self.write(os.path.join("a", "subagents", "agent-1"),
                   [reply("s1", 0, w5=1_000_000), reply("s2", 1, read=1_000_000)], agent="builder")
        self.assertEqual(self.numbers()["sub_agents_on_1h_cache_net_usd"], -3.0)

    def test_part_above_the_hand_over_size(self):
        # 400k read at 0.20: half of it is above 200k. Output is not counted.
        self.write("a", [reply("m1", 0, read=400_000, w1=0, out=1000)])
        self.assertEqual(self.numbers()["totals"]["main_chats"]["above_big"], 0.04)

    def test_old_part_of_a_chat_is_left_out(self):
        self.write("a", [reply("m1", -40 * 1440, w1=1_000_000), reply("m2", 0, read=1_000_000)])
        self.assertEqual(self.numbers()["total_usd"], 0.2)

    def test_small_chat_is_not_kept_warm(self):
        self.write("a", [reply("m1", 0, w1=50_000), reply("m2", 180, w1=50_000)])
        self.assertEqual({r["net_if_every_chat_is_left_open"] for r in self.numbers()["keepwarm"]}, {0.0})

    def test_nothing_is_dropped_from_the_tables(self):
        self.write("a", [dict(reply("m1", 0, w1=1_000_000), cwd="/work/app")])
        for n in range(20):
            self.write(os.path.join("a", "subagents", f"agent-{n}"), [reply(f"s{n}", 0, w5=1_000_000)], agent=f"kind{n}")
        out = self.numbers()
        self.assertEqual(round(sum(a["usd"] for a in out["by_agent"]) + out["other_agents_usd"], 2), out["total_usd"])
        self.assertEqual([(p["folder"], p["chats"], p["usd"]) for p in out["by_project"]], [("/work/app", 1, 108.0)])

    def test_question_wait(self):
        ask = {"type": "tool_use", "name": "AskUserQuestion", "id": "q1"}
        self.write("a", [reply("m1", 0, w1=1000, content=[ask]),
                         {"type": "user", "timestamp": stamp(70),
                          "message": {"content": [{"type": "tool_result", "tool_use_id": "q1"}]}}])
        self.assertEqual(self.numbers()["questions"], {"answered": 1, "waited_over_50_min": 1})

    def test_long_prompt_price_and_unknown_model(self):
        self.write("a", [reply("m1", 0, w1=100_000, model="claude-haiku-5-5"),
                         reply("m2", 1, w1=1_000_000, model="claude-haiku-5-5"),
                         reply("m3", 2, w1=1000, model="someone-elses-model")])
        out = self.numbers()
        self.assertEqual(out["total_usd"], 1.02)
        self.assertEqual(out["unpriced_requests"], {"someone-elses-model": 1})

    def test_never_prints_chat_text(self):
        self.write("a", [reply("m1", 0, w1=1000, content=[{"type": "text", "text": "PRIVATE-WORDS"}])])
        for args in (["--all"], ["--all", "--json"]):
            got = self.run_it(*args)
            self.assertEqual(got.returncode, 0, got.stderr)
            self.assertNotIn("PRIVATE", got.stdout)

    def test_no_sessions_says_so(self):
        got = self.run_it("--all")
        self.assertEqual(got.returncode, 1)
        self.assertIn("No sessions", got.stderr)

    def test_always_loaded_follows_imports(self):
        for name, text in (("CLAUDE.md", "@AGENTS.md\nhello\n"), ("AGENTS.md", "x" * 8000)):
            with open(os.path.join(self.tmp.name, name), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
        spec = importlib.util.spec_from_file_location("measure", os.path.join(HERE, "measure.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        found = {os.path.basename(p): n for p, n in mod.always_loaded(self.tmp.name).items()
                 if p.startswith(self.tmp.name)}
        self.assertEqual(found, {"CLAUDE.md": 17, "AGENTS.md": 8000})


if __name__ == "__main__":
    unittest.main()
