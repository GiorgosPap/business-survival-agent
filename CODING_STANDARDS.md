# Coding Standards

## Structured data goes in structured fields, not inside a message string

If a result type has a field for structured data (e.g. `ToolError.candidates`), put the data there — never embed it in a free-text field (`message`, `hint`) for a caller or test to re-parse.

A caller that has to split or regex a string to recover a list is depending on the string's wording, not its meaning. That breaks the moment the wording changes, even if nothing about the underlying data did.

**Example (fixed in `chicago_data_mcp/server.py`):** `resolve_area`'s `AREA_NOT_RECOGNISED` error used to carry its 3 closest area names only inside `hint`, forcing the test to split the string. It now puts them, with their IDs, only in `candidates`, matching how `AMBIGUOUS_MATCH` already does it.
