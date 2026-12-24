"""One LLM call outside a Run that must reply in JSON: the judge, the L1 ablation and the memorisation probe (#31)."""

from langchain_core.exceptions import OutputParserException
from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, ValidationError

from harness._internal.retries import with_model_retry


async def ask_json[T: BaseModel](model: BaseChatModel, schema: type[T], prompt: str) -> T | None:
    """None when the reply does not fit `schema`. A model that cannot be reached raises, so it is never counted as one."""
    try:
        return await with_model_retry(model.with_structured_output(schema, method="json_schema")).ainvoke(prompt)
    except (ValidationError, OutputParserException):
        return None
