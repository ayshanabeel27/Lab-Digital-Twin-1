import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from collector.config import CollectorConfig
from collector.sender import Sender, SendError


@pytest.fixture
def server():
    state = {"status": 201, "body": {"ok": True}, "requests": []}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            state["requests"].append((self.path, self.headers["Authorization"],
                                      json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            data = json.dumps(state["body"]).encode()
            self.send_response(state["status"])
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    state["sender"] = Sender(CollectorConfig(server_url=f"http://127.0.0.1:{httpd.server_port}", api_key="ldt_s",
                                             request_timeout_s=2))
    yield state
    httpd.shutdown()


def test_post(server):
    server["sender"].post("energy", {"meter_id": "METER01"})
    assert server["requests"][0] == ("/api/energy", "Bearer ldt_s", {"meter_id": "METER01"})


@pytest.mark.parametrize("status, retry, auth", [(500, True, False), (401, False, True), (404, False, False),
                                                 (422, False, False)])
def test_errors(server, status, retry, auth):
    server["status"], server["body"] = status, {"error": {"message": "x"}}
    with pytest.raises(SendError) as e:
        server["sender"].post("environment", {})
    assert (e.value.retry, e.value.auth) == (retry, auth)


def test_unreachable():
    s = Sender(CollectorConfig(server_url="http://127.0.0.1:9", api_key="k", request_timeout_s=2))
    with pytest.raises(SendError) as e:
        s.post("energy", {})
    assert e.value.retry
