"""A real server on a free local port and a real website to audit. No LLM, no internet."""
import os
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import uvicorn
from fastmcp import Client

from a11y_server.config import Config
from a11y_server.server import http_app

BAD_PAGE = b"""<!doctype html><html><head><title>Bad page</title>
<meta name="viewport" content="width=device-width, user-scalable=no"></head><body>
<h1>Scholarship</h1><h3>Skipped</h3><img src="a.png"><input type="text" name="q"><button></button>
<a href="/x">click here</a><a href="/y"></a></body></html>"""
ROUTES = {
    "/bad": (200, {"Content-Type": "text/html; charset=utf-8"}, BAD_PAGE),
    "/pdf": (200, {"Content-Type": "application/pdf"}, b"%PDF-1.7"),
    "/binary": (200, {"Content-Type": "text/html"}, b"\x00\x01\x02" * 100),
    "/empty": (200, {"Content-Type": "text/html"}, b"   "),
    "/missing": (404, {"Content-Type": "text/html"}, b"no"),
    "/loop": (302, {"Location": "/loop"}, b""),
    "/to-metadata": (302, {"Location": "http://169.254.169.254/latest"}, b""),
    "/to-file": (302, {"Location": "file:///etc/passwd"}, b""),
    "/huge": (200, {"Content-Type": "text/html"}, b"<html lang=en><title>big</title><p>" + b"word " * 500_000),
    "/latin1": (200, {"Content-Type": "text/html; charset=iso-8859-1"}, "<html lang=fr><title>Café</title>".encode("latin-1")),
    "/bad-charset": (200, {"Content-Type": "text/html; charset=not-a-charset"}, b"<title>ok</title>"),
}


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/slow":
            time.sleep(2)
        status, headers, body = ROUTES.get(self.path, (200, {"Content-Type": "text/html"}, b"<title>t</title>"))
        self.send_response(status)
        for key, value in headers.items():
            self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except OSError:
            pass  # the client stops reading once it has enough

    def log_message(self, *args):
        pass


@pytest.fixture(scope="session")
def site():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"127.0.0.1:{server.server_address[1]}"
    os.environ["A11Y_ALLOW_PRIVATE"] = address  # only this exact test address
    os.environ.pop("A11Y_USE_PROXY", None)
    yield f"http://{address}"
    server.shutdown()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def config(tmp_path):
    return Config("r" * 20 + "-reader", "w" * 20 + "-writer", "o" * 20 + "-owner", tmp_path / "reports.json", port=free_port())


@pytest.fixture
def live(config, site):
    server = uvicorn.Server(uvicorn.Config(http_app(config), host="127.0.0.1", port=config.port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started:
        assert time.time() < deadline, "server did not start"
        time.sleep(0.02)
    yield config
    server.should_exit = True
    thread.join(5)


@pytest.fixture
def writer(live):
    return lambda: Client(live.base_url + "/mcp", auth=live.writer)


@pytest.fixture
def reader(live):
    return lambda: Client(live.base_url + "/mcp", auth=live.reader)
