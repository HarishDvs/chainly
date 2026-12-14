"""ChainlyClient against a real local HTTP server (stdlib), so headers, URLs and JSON are real."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from order_bridge.client import ChainlyClient, ChainlyUnavailable, Rejected


class _Handler(BaseHTTPRequestHandler):
    seen = []
    reply = {}

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802
        self.seen.append(("GET", self.path, self.headers.get("X-Bridge-Token"), None))
        self._send(*self.reply.get(("GET", self.path), (200, {"tasks": []})))

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.seen.append(("POST", self.path, self.headers.get("X-Bridge-Token"), body))
        self._send(*self.reply.get(("POST", self.path), (200, {"ok": True})))

    def log_message(self, *args):
        pass


@pytest.fixture
def server():
    _Handler.seen, _Handler.reply = [], {}
    httpd = HTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd
    httpd.shutdown()


def _client(server, token="t0k"):
    return ChainlyClient(f"http://127.0.0.1:{server.server_port}", token, timeout_s=2.0)


def test_pending_tasks(server):
    _Handler.reply[("GET", "/api/warehouse/tasks?status=pending")] = (200, {"tasks": [{"id": 4}]})
    assert _client(server).pending_tasks() == [{"id": 4}]


def test_post_event_sends_token_and_body(server):
    _client(server).post_event(7, "assigned", "robot2", "8 steps")
    assert _Handler.seen == [("POST", "/api/warehouse/tasks/7/events", "t0k",
                              {"status": "assigned", "robot": "robot2", "detail": "8 steps"})]


def test_empty_robot_is_sent_as_null(server):
    _client(server).post_event(7, "queued", "", "")
    assert _Handler.seen[0][3] == {"status": "queued", "robot": None, "detail": None}


@pytest.mark.parametrize("code", [404, 409, 422])
def test_client_errors_are_rejections(server, code):
    _Handler.reply[("POST", "/api/warehouse/tasks/7/events")] = (code, {"detail": "nope"})
    with pytest.raises(Rejected) as e:
        _client(server).post_event(7, "completed", "robot1", "")
    assert e.value.code == code


@pytest.mark.parametrize("code", [401, 500, 503])
def test_auth_and_server_errors_are_retryable(server, code):
    _Handler.reply[("POST", "/api/warehouse/tasks/7/events")] = (code, {"detail": "later"})
    with pytest.raises(ChainlyUnavailable):
        _client(server).post_event(7, "completed", "robot1", "")


def test_connection_refused_is_retryable():
    with pytest.raises(ChainlyUnavailable):
        ChainlyClient("http://127.0.0.1:1", "t", timeout_s=0.5).pending_tasks()


def test_plain_http_only_for_localhost():
    ChainlyClient("http://localhost:8000", "t")
    ChainlyClient("https://chainly.example.com", "t")
    with pytest.raises(ValueError):
        ChainlyClient("http://chainly.example.com", "t")


def test_token_required():
    with pytest.raises(ValueError):
        ChainlyClient("http://127.0.0.1:8000", "")
