"""Conservative checks for values that the local drafting model can change.

This is a second pass over a parsed proposal. It never approves a task.
"""

import re
from decimal import Decimal, InvalidOperation

from ..contracts import compile_prompt
from ..plugins import Invalid, json_value

NUMBER = re.compile(
    r"(?<![\w.])([+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)(?!\w)(?:\s*(%|percent\b))?",
    re.IGNORECASE,
)


def numbers(text):
    values = set()
    for raw, percent in NUMBER.findall(text):
        try:
            value = Decimal(raw)
            if percent:
                # Exact division by 100 without rounding long literals.
                sign, digits, exponent = value.as_tuple()
                value = Decimal((sign, digits, exponent - 2))
            values.add(value)
        except InvalidOperation:
            continue
    return values


def ordered_labels(text):
    """Recognize explicit JSON lists and plain comma-separated label sequences."""
    for raw in re.findall(r"\[[^\[\]]*\]", text):
        try:
            value = json_value(raw.encode())
        except Invalid:
            continue
        if isinstance(value, list) and value and all(isinstance(x, str) for x in value):
            yield value
    # Stop at the first sentence boundary for unquoted single-word labels.
    for match in re.finditer(r"(?<![\w.])\w+(?:[ \t]*,[ \t]*\w+)+(?!\w)", text):
        labels = [x.strip() for x in match[0].split(",")]
        if any(not x.isdecimal() for x in labels):
            yield labels


def review_draft(request, proposal):
    if "question" in proposal:
        return proposal
    steps = compile_prompt(proposal["instructions"])["steps"]
    values = numbers(request)
    labels = list(ordered_labels(request))
    for step in steps:
        kind, rules = step["kind"], step["rules"]
        if kind == "number":
            target, tolerance = Decimal(str(rules["target"])), Decimal(str(rules["tolerance"]))
            if target not in values or (tolerance and tolerance not in values):
                return {
                    "question": "What exact numeric target and absolute tolerance should I use?"
                }
        if kind == "classification":
            if Decimal(str(rules["min_accuracy"])) not in values:
                return {"question": "What minimum accuracy should I require?"}
            if rules["labels"] not in labels:
                return {
                    "question": "Can you supply the full ordered reference labels as a JSON array?"
                }
        if kind == "json" and any(re.search(r"\[\d+\]", path) for path in rules["equals"]):
            return {
                "question": "Which JSON pointer should I check? Use /items/0/id for the first item's ID."
            }
        if kind == "file" and rules["sha256"] not in request.lower():
            return {"question": "Which trusted SHA-256 digest should I compare against?"}
    return proposal
