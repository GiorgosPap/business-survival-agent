# Coding Standards

## Structured data goes in structured fields, not inside a message string

If a result type has a field for structured data (e.g. `ToolError.candidates`), put the data there — never embed it in a free-text field (`message`, `hint`) for a caller or test to re-parse.

A caller that has to split or regex a string to recover a list is depending on the string's wording, not its meaning. That breaks the moment the wording changes, even if nothing about the underlying data did.

**Example (fixed in `chicago_data_mcp/_internal/area.py`):** `resolve_area`'s `AREA_NOT_RECOGNISED` error used to carry its 3 closest area names only inside `hint`, forcing the test to split the string. It now puts them, with their IDs, only in `candidates`, matching how `AMBIGUOUS_MATCH` already does it.

**Checked by:** `tests/test_coding_standards.py`, which fails when Python code splits or regexes a `message` or `hint`. Data written into those texts is left to review.

## TypeScript: types live at the top of the file

Put every `interface` and `type` at the top of the file, after the imports, or in a file of their own. Never declare one between functions or inside a function.

A reader scans the top of the file to learn its shapes. A type declared halfway down is easy to miss.

**Checked by:** `npm run lint` (`house/types-at-top`).

## TypeScript: use arrow functions

Write functions and React components as `const name = (…) => …`, not `function name(…) {…}`.

**Checked by:** `npm run lint` (`func-style`, `house/no-function-expression`).

## No comments on fields whose name already says it

Give an interface field, or a Pydantic `Field`, a meaningful name instead of a comment. Only write a comment, or a `description=`, when it adds something the name cannot say: a unit, a constraint, or why the field exists.

A Pydantic `description=` becomes a comment in the generated TypeScript (`npm run gen:types`), so the same rule applies to it.

**Checked by:** review only.

## TypeScript: avoid `unknown`, use types

Give a value a real type instead of `unknown`. For parsed JSON, use the `Json` type in `ui/src/run/answerView.ts`. When a generated contract type says `unknown`, cast it once where the data enters the UI, with a comment that says why the cast is safe. Cast to the generated contract type, not to a handwritten shape: a handwritten copy stays the same when the contract changes.

**Checked by:** `npm run lint` (`house/no-unknown`), except in generated `ui/src/contracts/` and on caught errors. The comment on a cast, and the type it casts to, are left to review.
