"""The Census Geocoder client (#28): the only outbound network call this server makes."""

from dataclasses import dataclass

import httpx

from chicago_data_mcp.mcp_result import ToolFailure
from contracts import ToolError

# The Census Bureau's ID for the City of Chicago. Its name in the response is "Chicago city", not "Chicago".
CHICAGO_PLACE_GEOID = "1714000"

MAX_CANDIDATES = 5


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
        in_chicago = {match["matchedAddress"]: match for match in matches if _is_in_chicago(match)}
        if not in_chicago:
            raise ToolFailure(ToolError(code="OUTSIDE_CHICAGO", message="the address given is outside Chicago"))
        if len(in_chicago) > 1:
            raise ToolFailure(
                ToolError(
                    code="AMBIGUOUS_MATCH",
                    message="several Chicago addresses fit the address given",
                    hint="Ask the user which address they meant.",
                    candidates=[{"matched_address": address} for address in list(in_chicago)[:MAX_CANDIDATES]],
                )
            )
        [match] = in_chicago.values()
        geographies = match["geographies"]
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


def _is_in_chicago(match: dict) -> bool:
    places = match["geographies"].get("Incorporated Places", [])
    return any(place.get("GEOID") == CHICAGO_PLACE_GEOID for place in places)
