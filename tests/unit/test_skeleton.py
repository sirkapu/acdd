import json
import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load(rel):
    with open(ROOT / rel, encoding="utf-8") as f:
        return json.load(f)


class Skeleton(unittest.TestCase):
    def test_manifest(self):
        m = load(".claude-plugin/plugin.json")
        self.assertEqual(m["name"], "acdd")

    def test_marketplace_points_at_root(self):
        m = load(".claude-plugin/marketplace.json")
        self.assertEqual(m["plugins"][0]["name"], "acdd")
        self.assertEqual(m["plugins"][0]["source"], "./")

    def test_guards_block_on_failure(self):
        h = load("hooks/hooks.json")["hooks"]
        pre = [x for e in h["PreToolUse"] for x in e["hooks"]]
        self.assertEqual(len(pre), 2)
        for x in pre:
            self.assertEqual(x["onFailure"], "block")
            self.assertLessEqual(x["timeout"], 60)
        start = h["SessionStart"][0]["hooks"][0]
        self.assertNotIn("onFailure", start)

    def test_bins_executable(self):
        for b in ("acdd-status", "acdd-outward-guard", "acdd-guard-the-check"):
            self.assertTrue(os.access(ROOT / "bin" / b, os.X_OK), b)


if __name__ == "__main__":
    unittest.main()
