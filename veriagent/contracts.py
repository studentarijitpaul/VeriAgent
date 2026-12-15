"""Compile an entire request, or stop for clarification. Never infer missing thresholds."""

import json
import re

from .plugins import PLUGINS, Invalid, digest, json_value, require

MAX_CONTRACT = 1024 * 1024
SCHEMA = "veriagent/v1"


class Clarify(Invalid):
    """The user needs to disambiguate their request."""


def encode(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def fingerprint(plan):
    return digest(encode(plan))


def validate(plan):
    require(
        type(plan) is dict
        and set(plan) == {"schema", "goal", "steps"}
        and plan["schema"] == SCHEMA,
        "Provide schema veriagent/v1, a goal and steps only.",
    )
    goal, steps = plan["goal"], plan["steps"]
    if not isinstance(goal, str) or not goal.strip():
        raise Clarify("What outcome do you want to verify?")
    require(len(goal) <= 500, "Limit the goal to 500 characters.")
    if steps == []:
        raise Clarify("Add at least one measurable requirement.")
    require(isinstance(steps, list) and 1 <= len(steps) <= 16, "Supply 1–16 steps.")
    names = set()
    for i, step in enumerate(steps, 1):
        require(
            type(step) is dict and set(step) == {"id", "kind", "rules"},
            f"Step {i} needs id, kind and rules.",
        )
        key, kind, rules = step["id"], step["kind"], step["rules"]
        require(
            isinstance(key, str)
            and re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", key)
            and key not in names,
            f"Step {i} needs a unique short lowercase ID beginning with a letter.",
        )
        names.add(key)
        require(
            isinstance(kind, str) and kind in PLUGINS,
            f"Step {i} has an unsupported check type.",
        )
        require(isinstance(rules, dict), f"Step {i} needs a rules object.")
        try:
            PLUGINS[kind].validate(rules)
        except Invalid as exc:
            raise Invalid(f"Step {i} · {exc}") from None
    require(len(encode(plan)) <= MAX_CONTRACT, "Use a contract under 1 MiB.")
    return plan


def read_plan(raw: bytes):
    require(len(raw) <= MAX_CONTRACT, "Use a contract under 1 MiB.")
    return validate(json_value(raw))


def literal(s):
    return json_value(s.encode())


def compile_prompt(prompt: str):
    """Restricted instruction language. One artifact per distinct check type."""
    require(len(prompt.encode()) <= MAX_CONTRACT, "Use a prompt under 1 MiB.")
    groups = {}
    for i, line in enumerate(prompt.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        if match := re.fullmatch(r"(Include|Exclude) (.+)", line, re.IGNORECASE):
            op = match[1].lower()
            groups.setdefault("text", {}).setdefault(op, []).append(literal(match[2]))
        elif match := re.fullmatch(
            r"Use ([0-9]{1,7}) to ([0-9]{1,7}) words", line, re.IGNORECASE
        ):
            rules = groups.setdefault("text", {})
            require("min_words" not in rules, "Set the word range just once.")
            rules.update(min_words=int(match[1]), max_words=int(match[2]))
        elif match := re.fullmatch(r"Expect (/\S*) = (.+)", line, re.IGNORECASE):
            fields = groups.setdefault("json", {"equals": {}})["equals"]
            require(match[1] not in fields, "Set each JSON field just once.")
            fields[match[1]] = literal(match[2])
        elif match := re.fullmatch(r"Target (\S+) \+/- (\S+)", line, re.IGNORECASE):
            require("number" not in groups, "Use a separate step for each target.")
            groups["number"] = {"target": literal(match[1]), "tolerance": literal(match[2])}
        elif match := re.fullmatch(r"Accuracy >= (\S+) against (.+)", line, re.IGNORECASE):
            require("classification" not in groups, "Set accuracy just once.")
            groups["classification"] = {
                "min_accuracy": literal(match[1]),
                "labels": literal(match[2]),
            }
        elif match := re.fullmatch(r"SHA256 (\S+)", line, re.IGNORECASE):
            require("file" not in groups, "Use a separate step for each file.")
            groups["file"] = {"sha256": match[1]}
        elif match := re.fullmatch(r"Table (.+)", line, re.IGNORECASE):
            require("table" not in groups, "Use a separate step for each table.")
            groups["table"] = literal(match[1])
        elif match := re.fullmatch(r"Review (.+)", line, re.IGNORECASE):
            require("review" not in groups, "Use a separate step for each review.")
            groups["review"] = {"question": literal(match[1])}
        else:
            raise Clarify(
                f"Line {i} needs a measurable rule. Use the examples or add a Review question."
            )
    if not groups:
        raise Clarify("Describe what to check using at least one instruction.")
    steps = [{"id": k, "kind": k, "rules": r} for k, r in groups.items()]
    return validate(
        {"schema": SCHEMA, "goal": "Verify all listed requirements", "steps": steps}
    )
