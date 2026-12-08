"""The Census Geocoder client (#28): the only outbound network call this server makes."""

from dataclasses import dataclass

import httpx


class AddressNotFound(Exception):
    pass


class OutsideChicago(Exception):
    pass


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
        response.raise_for_status()
        matches = response.json()["result"]["addressMatches"]
        if not matches:
            raise AddressNotFound(address)
        match = matches[0]
        geographies = match["geographies"]
        places = geographies.get("Incorporated Places", [])
        if not any(place.get("NAME") == "Chicago" for place in places):
            raise OutsideChicago(address)
        tracts = geographies.get("Census Tracts", [])
        coordinates = match["coordinates"]
        return GeocodedAddress(
            matched_address=match["matchedAddress"],
            lat=float(coordinates["y"]),
            lng=float(coordinates["x"]),
            tract_2010=tracts[0]["GEOID"],
        )
