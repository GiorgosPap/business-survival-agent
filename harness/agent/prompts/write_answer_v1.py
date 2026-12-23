TEMPLATE = """\
Now write the answer as JSON, using only the tool results above.

kind:
- "history" when a street_history call succeeded.
- "prediction" when score_openings scored one site, "comparison" when it scored several.
- "area_search" when a scan_area call succeeded.
- "refusal" in every other case. Then set refusal_reason: "outside_chicago" only after an OUTSIDE_CHICAGO tool \
error, "unsupported_category" only after an UNSUPPORTED_CATEGORY tool error, otherwise "out_of_scope". \
A refusal has no claims and no refs.

The headline and each claim are objects with "text" and "refs", never bare strings. Example of the shape:
{{"kind": "history",
 "headline": {{"text": "7 restaurants opened and 3 closed here in the last 5 years.",
              "refs": [{{"tool_result": "tr_01", "path": "/totals/openings"}}, {{"tool_result": "tr_01", "path": "/totals/exits"}}]}},
 "claims": [{{"text": "12 restaurants are open now.", "refs": [{{"tool_result": "tr_01", "path": "/active_on_as_of"}}]}}],
 "follow_ups": ["What happened to cafés on the same stretch?"]}}
A refusal always names its reason:
{{"kind": "refusal", "headline": {{"text": "I can only count what opened and closed on a street, not predict.", "refs": []}},
 "refusal_reason": "out_of_scope"}}

headline: one plain sentence that answers the question, with the main numbers.
claims: 1 to 4 short sentences (never more than {max_claims}), each with one fact and at least one ref.
follow_ups: at most {max_follow_ups} questions the user could ask next about streets in Chicago.

A ref points at the number a sentence uses: tool_result is the ID such as "tr_01", path is a JSON pointer inside \
that result. For street_history: "/totals/openings", "/totals/exits", "/active_on_as_of", or "/by_year/0/exits" \
for the first year in the list.

Copy numbers exactly. Never add, subtract or compare them yourself, so never write a "net" figure. An exit means the licence was not renewed: say \
"closed or did not renew". Say what happened, never why. Never show IDs."""
