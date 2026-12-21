"""A local fake of the US Census Geocoder (#28 Testing Decisions): replays 3 recorded responses."""

import contextlib
import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

IN_CHICAGO_ADDRESS = "2200 N Milwaukee Ave"
OUTSIDE_CHICAGO_ADDRESS = "1 Infinite Loop, Cupertino, CA"
# Anything else replays a no-match response.

_IN_CHICAGO_RESPONSE = {
    "result": {
        "addressMatches": [
            {
                "matchedAddress": "2200 N MILWAUKEE AVE, CHICAGO, IL, 60647",
                "coordinates": {"x": -87.7076, "y": 41.9289},
                "geographies": {
                    "Incorporated Places": [{"NAME": "Chicago city", "GEOID": "1714000"}],
                    "Census Tracts": [{"GEOID": "17031211700"}],
                },
            }
        ]
    }
}

_OUTSIDE_CHICAGO_RESPONSE = {
    "result": {
        "addressMatches": [
            {
                "matchedAddress": "1 INFINITE LOOP, CUPERTINO, CA, 95014",
                "coordinates": {"x": -122.0312, "y": 37.3318},
                "geographies": {
                    "Incorporated Places": [{"NAME": "Cupertino city", "GEOID": "0617610"}],
                    "Census Tracts": [{"GEOID": "06085504506"}],
                },
            }
        ]
    }
}

_NO_MATCH_RESPONSE = {"result": {"addressMatches": []}}


def _reply_for(address: str) -> dict:
    if address == IN_CHICAGO_ADDRESS:
        return _IN_CHICAGO_RESPONSE
    if address == OUTSIDE_CHICAGO_ADDRESS:
        return _OUTSIDE_CHICAGO_RESPONSE
    return _NO_MATCH_RESPONSE


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass

    def do_GET(self) -> None:
        query = parse_qs(urlsplit(self.path).query)
        [address] = query.get("address", [""])
        body = json.dumps(_reply_for(address)).encode()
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
