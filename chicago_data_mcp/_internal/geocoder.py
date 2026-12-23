"""The Census Geocoder client (#28): the only outbound network call this server makes."""

from dataclasses import dataclass

import httpx

from chicago_data_mcp.mcp_result import ToolFailure
from contracts import ToolError

# The Census Bureau's ID for the City of Chicago. Its name in the response is "Chicago city", not "Chicago".
CHICAGO_PLACE_GEOID = "1714000"


@dataclass(frozen=True)
class GeocodedAddress:
    matched_address: str
    lat: float
    lng: float
    tract_2010: str


class CensusGeocoder:
    """One US Census Geocoder call: `geographies/onelineaddress`, no cache (#28)."""

    def __init__(self, base_url: str, client: httpx.AsyncClient | None = None) -> None:
        self._base_url = base_url.rstrip("/")
        self._client = client or httpx.AsyncClient(timeout=10.0)

    async def locate(self, address: str) -> GeocodedAddress:
        response = await self._client.get(
            f"{self._base_url}/geographies/onelineaddress",
            params={
                "address": address,
                "benchmark": "Public_AR_Current",
                "vintage": "Census2010_Current",
                "format": "json",
            },
        )
        # The Census answers 400 for an empty address or one over 100 characters.
        if response.status_code == httpx.codes.BAD_REQUEST:
            raise ToolFailure(
                ToolError(
                    code="INVALID_ARGUMENT",
                    message="the geocoder refused the address given",
                    hint="Pass one street address of 1 to 100 characters.",
                )
            )
        response.raise_for_status()
        matches = response.json()["result"]["addressMatches"]
        if not matches:
            raise ToolFailure(
                ToolError(
                    code="ADDRESS_NOT_FOUND",
                    message="the geocoder found no match for the address given",
                    hint="Ask the user to rephrase the address, with its city or ZIP code.",
                )
            )
        match = matches[0]
        geographies = match["geographies"]
        places = geographies.get("Incorporated Places", [])
        if not any(place.get("GEOID") == CHICAGO_PLACE_GEOID for place in places):
            raise ToolFailure(ToolError(code="OUTSIDE_CHICAGO", message="the address given is outside Chicago"))
        tracts = geographies.get("Census Tracts", [])
        if not tracts:
            raise ToolFailure(ToolError(code="INTERNAL", message="the geocoder match has no census tract"))
        coordinates = match["coordinates"]
        return GeocodedAddress(
            matched_address=match["matchedAddress"],
            lat=float(coordinates["y"]),
            lng=float(coordinates["x"]),
            tract_2010=tracts[0]["GEOID"],
        )
