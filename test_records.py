"""核对各资料源约定的基础引用和编码。"""
import hashlib
import json
import unittest

from peer import ROOT, load_fixture


class SourceContractTest(unittest.TestCase):
    def setUp(self):
        self.events = load_fixture(ROOT / "data" / "exchange.json")["events"]

    def stream(self, name):
        return [record["body"] for record in self.events if record["stream"] == name]

    def test_physical_and_digital_references(self):
        papers = {(r["job"], r["rev"]):{p["page"] for p in r["pages"]} for r in self.stream("paper")}
        bins = {b["cell"] for b in self.stream("bins")}
        for record in self.stream("printer"):
            self.assertIn(record["cell"], bins)
            self.assertTrue(set(record["pages"]) <= papers[record["job"],record["rev"]])
        for record in self.stream("cache"):
            self.assertIn((record["job"], record["rev"]), papers)
