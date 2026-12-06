from typing import Any

MISSING = object()


def resolve(doc: Any, pointer: str) -> Any:
    """RFC 6901 JSON pointer lookup; `MISSING` when it does not resolve."""
    if pointer == "":
        return doc
    if not pointer.startswith("/"):
        return MISSING
    for token in pointer[1:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(doc, dict) and token in doc:
            doc = doc[token]
        elif isinstance(doc, list) and token.isdigit() and int(token) < len(doc):
            doc = doc[int(token)]
        else:
            return MISSING
    return doc
