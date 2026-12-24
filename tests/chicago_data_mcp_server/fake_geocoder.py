"""A local fake of the US Census Geocoder (#28 Testing Decisions): replays real responses, recorded 2026-12-23."""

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
NO_MATCH_ADDRESS = "nonsense address nowhere"
# Western Ave has a 1200 North and a 1200 South.
AMBIGUOUS_ADDRESS = "1200 Western Ave, Chicago, IL"
# Not a real response: the in-Chicago one, cut down, with its match repeated at other coordinates.
SAME_ADDRESS_TWICE = "2200 Milwaukee Ave, Chicago, IL"

_RECORDED = {
    IN_CHICAGO_ADDRESS: "in_chicago.json",
    OUTSIDE_CHICAGO_ADDRESS: "outside_chicago.json",
    NO_CITY_ADDRESS: "no_city.json",
    NO_MATCH_ADDRESS: "no_match.json",
    AMBIGUOUS_ADDRESS: "ambiguous.json",
    SAME_ADDRESS_TWICE: "same_address_twice.json",
}

_EXPECTED_PATH = "/geographies/onelineaddress"
_EXPECTED_PARAMS = {"benchmark": "Public_AR_Current", "vintage": "Census2010_Current", "format": "json"}


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        params = dict(parse_qsl(url.query, keep_blank_values=True))
        address = params.pop("address", "")
        if url.path != _EXPECTED_PATH or params != _EXPECTED_PARAMS or address not in _RECORDED:
            self.send_error(404, "not the request these responses were recorded from")
            return
        body = (RESPONSES_DIR / _RECORDED[address]).read_bytes()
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
