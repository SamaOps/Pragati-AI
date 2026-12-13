"""Pragati's answers: every student-style question in qa_cases.json gets the right answer, and the
browser matcher (ui/js/qa.js) agrees with the Python one (pragya/qa.py) on every question."""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from pragya.qa import Matcher

ROOT = Path(__file__).resolve().parent.parent
KB = json.loads((ROOT / "ui" / "content" / "faq.json").read_text(encoding="utf-8"))
CASES = json.loads((Path(__file__).parent / "qa_cases.json").read_text(encoding="utf-8"))["cases"]


class QATests(unittest.TestCase):
    def setUp(self):
        self.m = Matcher(KB)

    def test_cases(self):
        wrong = []
        for q, want in CASES:
            got = (self.m.match(q)["item"] or {}).get("id")
            if got != want:
                wrong.append(f"{q!r}: got {got}, want {want}")
        self.assertEqual(wrong, [], "\n".join(wrong))

    def test_knowledge_base_is_complete(self):
        lessons = {l["id"] for lv in json.loads((ROOT / "ui/content/curriculum.json").read_text("utf-8"))["levels"] for l in lv["lessons"]}
        guides = {g["id"] for g in json.loads((ROOT / "ui/content/agent.json").read_text("utf-8"))["guides"]}
        for it in KB["items"]:
            self.assertTrue(it["a"]["en"] and it["a"]["hi"] and it["t"]["en"] and it["t"]["hi"], it["id"])
            for c in it["k"] + it.get("need", []):
                self.assertIn(c, KB["syn"], it["id"])
            show = it.get("show") or {}
            if "lesson" in show:
                self.assertIn(show["lesson"], lessons, it["id"])
            if "guide" in show:
                self.assertIn(show["guide"], guides, it["id"])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_browser_matcher_agrees(self):
        js = (
            "const QA=require(process.argv[1]);const fs=require('fs');"
            "const kb=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));const m=QA.build(kb);"
            "const qs=JSON.parse(fs.readFileSync(0,'utf8'));"
            "console.log(JSON.stringify(qs.map(q=>{const r=QA.match(m,q);return [r.item?r.item.id:null,r.alts.map(a=>a.id),r.found]})))"
        )
        qs = [q for q, _ in CASES]
        out = subprocess.run(["node", "-e", js, str(ROOT / "ui/js/qa.js"), str(ROOT / "ui/content/faq.json")],
                             input=json.dumps(qs), capture_output=True, text=True, encoding="utf-8", check=True).stdout
        for q, (jid, jalts, jfound) in zip(qs, json.loads(out)):
            r = self.m.match(q)
            self.assertEqual(((r["item"] or {}).get("id"), [a["id"] for a in r["alts"]], r["found"]), (jid, jalts, jfound), q)


if __name__ == "__main__":
    unittest.main()
