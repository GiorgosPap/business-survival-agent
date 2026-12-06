def match(intent_text, fact_values, *, property_filter=None, rule=None):
    """Every figure in a claim's text must come from the values its refs cite.

    `fact_values` holds one `{"text", "facts"}` item per claim; `facts` are the cited values.
    - A figure is a written number: "61%", "61.2 percent", "9 points", "4,210". Digits inside a word
      or ID ("H3", "tr_01") are not figures.
    - Units: a percent or a point is 1/100 of a cited value on the 0-1 scale, or equal to one on the
      0-100 scale. In a range ("52-68%") the first number takes the unit of the second.
    - Rounding: a figure matches when the cited value rounds to it at the precision written
      ("61%" covers 0.605-0.615; "61.2%" covers 0.6115-0.6125).
    - Derived figures: the gap between two cited values counts as cited ("9 points above" 0.612 vs 0.52).
    """

    def numbers(value):
        if isinstance(value, bool):
            return []
        if isinstance(value, (int, float)):
            return [abs(float(value))]
        if isinstance(value, dict):
            return [n for v in value.values() for n in numbers(v)]
        if isinstance(value, (list, tuple)):
            return [n for v in value for n in numbers(v)]
        return []

    def unit_after(text, j):
        rest = text[j:].lstrip().lower()
        if rest.startswith("%") or rest.startswith("percent"):
            return "percent"
        if rest.startswith("pp") or rest.startswith("point"):
            return "points"
        return None

    def figures(text):
        found = []
        i = 0
        while i < len(text):
            if not text[i].isdigit():
                i += 1
                continue
            j = i
            while j < len(text) and (
                text[j].isdigit() or (text[j] in ",." and j + 1 < len(text) and text[j + 1].isdigit())
            ):
                j += 1
            raw = text[i:j]
            inside_word = i > 0 and (text[i - 1].isalnum() or text[i - 1] in "_#/")
            inside_word = inside_word or (j < len(text) and (text[j].isalnum() or text[j] == "_") and unit_after(text, j) is None)
            if not inside_word:
                digits = raw.replace(",", "")
                decimals = len(digits.split(".")[1]) if "." in digits else 0
                found.append({"raw": raw, "value": float(digits), "decimals": decimals, "unit": unit_after(text, j), "start": i, "end": j})
            i = j
        for a, b in zip(found, found[1:]):
            between = text[a["end"] : b["start"]].strip().lower()
            if a["unit"] is None and b["unit"] is not None and between in ("-", "–", "—", "to", "and"):
                a["unit"] = b["unit"]
        return found

    def matches(figure, cited):
        half = 0.5 * 10 ** (-figure["decimals"]) + 1e-9
        v = figure["value"]
        for c in cited:
            if abs(c - v) <= half:
                return True
            if figure["unit"] is not None and abs(c * 100 - v) <= half:
                return True
        return False

    problems = []
    checked = 0
    for index, claim in enumerate(fact_values):
        if not isinstance(claim, dict):
            continue
        facts = numbers(claim.get("facts"))
        gaps = [abs(a - b) for k, a in enumerate(facts) for b in facts[k + 1 :]]
        for figure in figures(str(claim.get("text") or "")):
            checked += 1
            if not matches(figure, facts + gaps):
                problems.append(f"claim {index}: {figure['raw']!r} matches no cited value {facts}")
    if problems:
        return False, "; ".join(problems)
    return True, f"{checked} figure(s) match their cited values"
