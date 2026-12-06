"""Figure rules for Evidentrace, one `match` comparator per module (ADR 0004).

The engine runs each `match` from its own source alone, with no imports and only basic built-ins,
so a comparator cannot use helpers or modules from outside its body.
"""
