"""在本机重放对端资料并记录演练请求。"""
from __future__ import annotations

import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
MAX_BODY = 1024 * 1024


def load_fixture(path):
    data = json.loads(Path(path).read_bytes())
    if (not isinstance(data["initial_count"], int)
            or not 0 <= data["initial_count"] <= len(data["events"])):
        raise ValueError("无效的初始投递范围")
    ids = [record["id"] for record in data["events"]]
    if len(set(ids)) != len(ids) or any(not record["stream"] for record in data["events"]):
        raise ValueError("事件标识重用或来源为空")
    for record in data["events"]:
        for key in ("id", "stream", "at", "body"):
            record[key]
        if not isinstance(record["body"], dict):
            raise ValueError("事件正文必须为对象")
    return data


class Peer:
    """保存对端口已投递观察与接收记录。"""

    def __init__(self, database, fixture):
        self.database = database
        self.fixture = fixture
        with closing(self.connection()) as connection, connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS events(
                    n INTEGER PRIMARY KEY, id TEXT UNIQUE, record TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS receipts(
                    id TEXT PRIMARY KEY, operation TEXT NOT NULL, request TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS position(
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1), n INTEGER NOT NULL);
            """)
            connection.execute("BEGIN IMMEDIATE")
            if not connection.execute("SELECT 1 FROM position").fetchone():
                connection.execute("INSERT INTO position VALUES(1,0)")
                self.deliver(connection, fixture["initial_count"])

    def connection(self):
        return sqlite3.connect(self.database, timeout=8)

    def deliver(self, connection, count):
        start = connection.execute("SELECT n FROM position").fetchone()[0]
        records = self.fixture["events"][start:start + count]
        for record in records:
            connection.execute("INSERT INTO events(id,record) VALUES(?,?)",
                               (record["id"], json.dumps(record, ensure_ascii=False)))
        connection.execute("UPDATE position SET n=? WHERE singleton=1", (start + len(records),))
        return {"delivered": len(records), "remaining": len(self.fixture["events"]) - start - len(records)}

    def read(self, path, query):
        with closing(self.connection()) as connection:
            if path == "/sources":
                return 200, {"streams": sorted({r["stream"] for r in self.fixture["events"]}),
                             "operations": sorted(self.fixture["operations"])}
            if path == "/events":
                after = int(query.get("after", ["0"])[0])
                stream = query.get("stream", [None])[0]
                result = []
                for position, record in connection.execute("SELECT n, record FROM events WHERE n > ? ORDER BY n", (after,)):
                    record = json.loads(record)
                    if stream is None or stream == record["stream"]:
                        result.append({"cursor": position, **record})
                return 200, {"events": result}
            if path.startswith("/receipts/"):
                request_id = path.removeprefix("/receipts/")
                row = connection.execute("SELECT operation FROM receipts WHERE id=?", (request_id,)).fetchone()
                return (200, {"id": request_id, "operation": row[0], "received": True}) if row else (404, {"received": False})
        return 404, {"error": "未知路径"}

    def write(self, path, body, fault):
        if path == "/exercise/advance":
            count = body.get("count", 1)
            if type(count) is not int or count <= 0:
                return 400, {"error": "投递条数应是正整数"}
            with closing(self.connection()) as connection, connection:
                connection.execute("BEGIN IMMEDIATE")
                return 200, self.deliver(connection, count)
        operation = path.removeprefix("/requests/")
        if not path.startswith("/requests/") or operation not in self.fixture["operations"]:
            return 404, {"error": "未知操作"}
        request_id = body.get("id")
        if not isinstance(request_id, str) or not request_id or any(not (c.isascii() and (c.isalnum() or c in "-_")) for c in request_id):
            return 400, {"error": "请提供单一请求标识"}
        if fault not in (None, "before", "after"):
            return 400, {"error": "未知联调故障"}
        if fault == "before":
            return 503, {"error": "接收端暂不可用"}
        encoded = json.dumps(body, ensure_ascii=False, sort_keys=True)
        with closing(self.connection()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT operation,request FROM receipts WHERE id=?", (request_id,)).fetchone()
            if row and row != (operation, encoded):
                return 409, {"error": "请求标识已用于另一份内容"}
            if row is None:
                connection.execute("INSERT INTO receipts VALUES(?,?,?)", (request_id, operation, encoded))
        if fault == "after":
            return 503, {"error": "接收端暂不可用"}
        return (200 if row else 202), {"id": request_id, "operation": operation, "received": True}


def handler_for(peer):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, value):
            raw = json.dumps(value, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            url = urlsplit(self.path)
            try:
                status, value = peer.read(url.path, parse_qs(url.query))
            except ValueError:
                status, value = 400, {"error": "无效查询参数"}
            self.reply(status, value)

        def do_POST(self):
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= MAX_BODY:
                    raise ValueError
                body = json.loads(self.rfile.read(size))
                if not isinstance(body, dict):
                    raise ValueError
            except (ValueError, UnicodeError):
                self.reply(400, {"error": "需要 JSON 对象"})
                return
            self.reply(*peer.write(urlsplit(self.path).path, body, self.headers.get("X-Exercise-Fault")))

        def log_message(self, format, *args):
            pass

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--fixture", type=Path, default=ROOT / "data" / "exchange.json")
    args = parser.parse_args()
    peer = Peer(args.db, load_fixture(args.fixture))
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(peer)) as server:
        print(f"本地资料交换端监听 {server.server_port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
