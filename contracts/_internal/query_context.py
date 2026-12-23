from datetime import date

from pydantic import BaseModel, ConfigDict

QUERY_CONTEXT_META_KEY = "query_context"
LATEST_DATA_DATE_URI = "meta://latest_data_date"


class QueryContext(BaseModel):
    """Bound once per Run by the harness; sent in the MCP request `_meta`, never as a tool argument, so the LLM cannot change it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    as_of: date
    exclude_business_ids: list[str] = []
    run_id: str
