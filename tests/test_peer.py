import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from peer import ROOT, Peer, ThreadingHTTPServer, handler_for, load_fixture


class ExchangeTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.fixture = load_fixture(ROOT / "data" / "exchange.json")
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(
            Peer(Path(temporary.name) / "peer.db", self.fixture)))
        self.addCleanup(server.server_close)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 5)
        self.addCleanup(server.shutdown)
        self.address = f"http://127.0.0.1:{server.server_port}"

    def call(self, path, body=None, fault=None):
        headers = {"Content-Type": "application/json"}
        if fault:
            headers["X-Exercise-Fault"] = fault
        request = Request(self.address + path, data=None if body is None else json.dumps(body).encode(), headers=headers)
        try:
            response = urlopen(request, timeout=4)
        except HTTPError as exc:
            response = exc
        with response:
            return response.status, json.load(response)

    def test_reopen_delivery_cursor(self):
        code, listing = self.call("/events")
        self.assertEqual(code, 200)
        records = listing["events"]
        self.assertEqual([r["id"] for r in records],
                         [r["id"] for r in self.fixture["events"][:self.fixture["initial_count"]]])
        self.assertEqual(self.call("/exercise/advance", {"count": 1})[0], 200)
        cursor = records[-1]["cursor"]
        changed = self.call(f"/events?after={cursor}")[1]["events"]
        self.assertEqual([r["id"] for r in changed],
                         [self.fixture["events"][self.fixture["initial_count"]]["id"]])

    def test_request_ambiguous_result(self):
        operation = next(iter(self.fixture["operations"]))
        body = {"id": "link-check", "note": "联调请求"}
        self.assertEqual(self.call(f"/requests/{operation}", body, "before")[0], 503)
        self.assertEqual(self.call("/receipts/link-check")[0], 404)
        self.assertEqual(self.call(f"/requests/{operation}", body, "after")[0], 503)
        self.assertEqual(self.call("/receipts/link-check")[1]["operation"], operation)
        self.assertEqual(self.call(f"/requests/{operation}", body)[0], 200)
        self.assertEqual(self.call(f"/requests/{operation}", {**body, "note": "另一份"})[0], 409)
