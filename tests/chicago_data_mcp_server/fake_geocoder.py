"""A local fake of the US Census Geocoder (#28 Testing Decisions): replays 3 real responses, recorded 2026-12-23."""

import contextlib
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

RESPONSES_DIR = Path(__file__).parent / "census_responses"

IN_CHICAGO_ADDRESS = "2200 N Milwaukee Ave, Chicago, IL"
OUTSIDE_CHICAGO_ADDRESS = "123 Madison St, Oak Park, IL"
# The real geocoder matches no address that lacks a city or a ZIP code.
NO_CITY_ADDRESS = "2200 N Milwaukee Ave"

_RECORDED = {IN_CHICAGO_ADDRESS: "in_chicago.json", OUTSIDE_CHICAGO_ADDRESS: "outside_chicago.json"}

_EXPECTED_PATH = "/geographies/onelineaddress"
_EXPECTED_PARAMS = {"benchmark": "Public_AR_Current", "vintage": "Census2010_Current", "format": "json"}


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        params = dict(parse_qsl(url.query))
        address = params.pop("address", "")
        if url.path != _EXPECTED_PATH or params != _EXPECTED_PARAMS:
            self.send_error(400, "not the request these responses were recorded from")
            return
        body = (RESPONSES_DIR / _RECORDED.get(address, "no_match.json")).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextlib.contextmanager
def serve_fake_geocoder() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join()
