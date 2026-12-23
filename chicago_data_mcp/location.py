"""`resolve_location` (#28): one Census Geocoder call, an H3 res-15 encode, and a Tract -> Community Area lookup."""

from datetime import date

import h3

from chicago_data_mcp._internal.db import Database
from chicago_data_mcp._internal.geocoder import CensusGeocoder
from chicago_data_mcp.mcp_result import ToolFailure
from contracts import CommunityArea, LocationUi, ResolveLocationResult, ToolError

H3_RESOLUTION = 15


async def resolve_location(
    db: Database, geocoder: CensusGeocoder, address: str, as_of: date
) -> ResolveLocationResult:
    geocoded = await geocoder.locate(address)
    rows = await db.fetch(
        "SELECT id, name FROM community_area_for_tract_as_of(%s, %s)",
        (geocoded.tract_2010, as_of),
    )
    if not rows:
        raise ToolFailure(
            ToolError(code="INTERNAL", message=f"tract {geocoded.tract_2010} has no Community Area mapping")
        )
    cell = h3.latlng_to_cell(geocoded.lat, geocoded.lng, H3_RESOLUTION)
    return ResolveLocationResult(
        location=cell,
        matched_address=geocoded.matched_address,
        tract_2010=geocoded.tract_2010,
        community_area=CommunityArea(**rows[0]),
        ui=LocationUi(lat=geocoded.lat, lng=geocoded.lng),
    )
