"""ASO notifications must never carry a secret the operator did not configure."""

import importlib
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest


@pytest.fixture
def bridge():
    """A stand-in for the Kronos bridge that records the auth header it receives."""
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            received.append(self.headers.get("X-Webhook-Secret"))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/webhook", received
    server.shutdown()
    thread.join()
    server.server_close()


@pytest.fixture(params=["notify", "review"])
def send(request, bridge, monkeypatch):
    """Send a message from a node imported under the given environment."""
    url, received = bridge
    module = importlib.import_module(f"aso.nodes.{request.param}")

    def _send(secret):
        with monkeypatch.context() as env:
            env.setenv("WEBHOOK_URL", url)
            if secret is None:
                env.delenv("WEBHOOK_SECRET", raising=False)
            else:
                env.setenv("WEBHOOK_SECRET", secret)
            importlib.reload(module)._send_telegram("hello")
        return received

    yield _send
    importlib.reload(module)


def test_unset_secret_sends_no_built_in_value(send):
    assert send(None) == [""]


def test_configured_secret_is_sent(send):
    assert send("operator-value") == ["operator-value"]
