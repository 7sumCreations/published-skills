#!/usr/bin/env python3
# Copyright (C) 2026 7sumcreations LLC
# SPDX-License-Identifier: GPL-3.0-only
"""Tests for embed.py. Run: python3 scripts/test_embed.py   (works in a temporary folder, a few seconds)"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).with_name("embed.py")


class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.r = Path(self.t.name)
        self.skill("small", [])
        self.skill("middle", ["small"])
        self.skill("big", ["middle"])
        self.skill("other", ["small"])

    def tearDown(self):
        self.t.cleanup()

    def skill(self, n, kids):
        d = self.r / n
        (d / "lessons").mkdir(parents=True, exist_ok=True)
        (d / "SKILL.md").write_text(f"# {n}\n")
        (d / "lessons/LESSONS.md").write_text("private notes\n")
        (d / "MANIFEST.json").write_text(json.dumps({"name": n, "version": "1.0.0", "embeds": [{"name": k} for k in kids]}))

    def run_(self, *a):
        p = subprocess.run([sys.executable, str(TOOL), *a, "--root", str(self.r)], capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr

    def test_sync_then_fresh(self):
        self.assertEqual(self.run_("check")[0], 1)
        self.assertEqual(self.run_("sync")[0], 0)
        self.assertEqual(self.run_("check")[0], 0)
        self.assertTrue((self.r / "big/embedded/middle/embedded/small/CHILD.md").is_file())
        self.assertEqual(len(list((self.r / "big").rglob("SKILL.md"))), 1)
        self.assertFalse((self.r / "big/embedded/middle/lessons").exists())

    def test_child_change_reaches_every_parent(self):
        self.run_("sync")
        (self.r / "small/SKILL.md").write_text("# small, better\n")
        self.assertIn("stale", self.run_("check")[1])
        self.run_("sync")
        for p in ("middle/embedded/small", "other/embedded/small", "big/embedded/middle/embedded/small"):
            self.assertIn("better", (self.r / p / "CHILD.md").read_text())

    def test_edit_in_copy_is_kept(self):
        self.run_("sync")
        deep = self.r / "big/embedded/middle/embedded/small/CHILD.md"
        deep.write_text("# small, fixed in the copy\n")
        code, out = self.run_("sync")
        self.assertEqual(code, 1)
        self.assertIn("edited", out)
        self.assertIn("fixed", deep.read_text())
        self.assertEqual(self.run_("sync", "--pull")[0], 0)
        self.assertIn("fixed", (self.r / "small/SKILL.md").read_text())
        self.assertIn("fixed", (self.r / "other/embedded/small/CHILD.md").read_text())
        self.assertEqual(self.run_("check")[0], 0)

    def test_child_change_after_a_pull_is_no_conflict(self):
        self.run_("sync")
        (self.r / "other/embedded/small/CHILD.md").write_text("fixed in the copy\n")
        self.assertRegex(self.run_("sync", "--pull")[1], r"new version: .*other")
        (self.r / "small/SKILL.md").write_text("changed later\n")
        self.assertNotIn("conflict", self.run_("check")[1])
        self.assertEqual(self.run_("sync")[0], 0)
        self.assertEqual((self.r / "other/embedded/small/CHILD.md").read_text(), "changed later\n")

    def test_conflict_stops(self):
        self.run_("sync")
        (self.r / "other/embedded/small/CHILD.md").write_text("A\n")
        (self.r / "small/SKILL.md").write_text("B\n")
        code, out = self.run_("sync", "--pull")
        self.assertEqual(code, 1)
        self.assertIn("both changed", out)
        self.assertEqual((self.r / "other/embedded/small/CHILD.md").read_text(), "A\n")
        self.assertEqual((self.r / "small/SKILL.md").read_text(), "B\n")

    def test_two_copies_edited_differently(self):
        self.run_("sync")
        (self.r / "other/embedded/small/CHILD.md").write_text("A\n")
        (self.r / "middle/embedded/small/CHILD.md").write_text("B\n")
        code, out = self.run_("sync", "--pull")
        self.assertEqual(code, 1)
        self.assertNotIn("nothing written", out)
        self.assertEqual({(self.r / f"{p}/embedded/small/CHILD.md").read_text() for p in ("other", "middle")}, {"A\n", "B\n"})

    def test_circle_and_missing_child_and_bad_name(self):
        self.skill("small", ["big"])
        self.assertIn("circle", self.run_("sync")[1])
        self.skill("small", ["nobody"])
        self.assertIn("not a skill", self.run_("sync")[1])
        self.skill("small", ["../big"])
        self.assertIn("bad child name", self.run_("sync")[1])
        self.assertFalse((self.r / "middle/embedded").exists())

    def test_list_is_kept_by_sync_and_watched_by_check(self):
        self.run_("sync")
        f = self.r / "EMBEDS.md"
        self.assertIn("| `big` | `middle` |", f.read_text())
        self.skill("lonely", [])
        code, out = self.run_("check")
        self.assertEqual(code, 1)
        self.assertIn("EMBEDS.md is missing or out of date", out)
        self.run_("sync")
        self.assertIn("carrying nothing: `lonely`", f.read_text())
        self.assertEqual(self.run_("check")[0], 0)

    def test_map(self):
        self.run_("map")
        self.assertIn("| `small` | `middle`, `other` |", (self.r / "EMBEDS.md").read_text())


if __name__ == "__main__":
    unittest.main()
