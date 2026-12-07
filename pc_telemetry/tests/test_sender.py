import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from agent.sender import Sender, SendError


class Server:
    """Tiny local HTTP server; responses are set per test."""

    def __init__(self):
        self.response = (200, {"ok": True})
        self.requests = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append((self.path, dict(self.headers), body))
                status, payload = outer.response
                data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"


@pytest.fixture
def server():
    s = Server()
    yield s
    s.httpd.shutdown()


@pytest.fixture
def sender(config, server):
    config.server_url = server.url
    return Sender(config)


def test_sends_bearer_key_and_json(sender, server):
    server.response = (201, {"received": 2, "stored": 2})
    assert sender.send_samples([{"a": 1}, {"a": 2}]) == 2
    path, headers, body = server.requests[0]
    assert path == "/api/telemetry"
    assert headers["Authorization"] == "Bearer ldt_test"
    assert body == {"samples": [{"a": 1}, {"a": 2}]}


def test_unconfirmed_batch_is_retried(sender, server):
    server.response = (201, {"received": 1})
    with pytest.raises(SendError) as e:
        sender.send_samples([{}, {}])
    assert e.value.retry


@pytest.mark.parametrize("status, retry, auth", [
    (500, True, False), (503, True, False), (429, True, False),
    (401, False, True), (403, False, True),
    (422, False, False), (413, False, False),
])
def test_error_classes(sender, server, status, retry, auth):
    server.response = (status, {"error": {"message": "nope"}})
    with pytest.raises(SendError) as e:
        sender.heartbeat({})
    assert (e.value.retry, e.value.auth, e.value.status) == (retry, auth, status)


def test_unreachable_server_is_retryable(config):
    config.server_url = "http://127.0.0.1:9"  # nothing listens on the discard port
    with pytest.raises(SendError) as e:
        Sender(config).heartbeat({})
    assert e.value.retry and not e.value.auth


def test_non_json_response_is_retryable(sender, server):
    server.response = (200, b"<html>proxy error</html>")
    with pytest.raises(SendError) as e:
        sender.status_event({})
    assert e.value.retry
