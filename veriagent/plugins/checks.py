"""Domain checks consume trusted rules and untrusted bytes independently."""

import math
import re
from decimal import Decimal, localcontext

from .base import Check, Plugin, compare, decode, digest, json_value, require
from .table import TABLE


def phrase(s):
    return isinstance(s, str) and 0 < len(s) <= 256 and bool(s.strip())


def number(value):
    return (
        type(value) is int
        and abs(value) <= 10**100
        or type(value) is float
        and math.isfinite(value)
    )


def validate_text(r):
    require(
        r and r.keys() <= {"include", "exclude", "min_words", "max_words"},
        "Specify included or excluded phrases or a word count.",
    )
    for key in ("include", "exclude"):
        if key in r:
            terms = r[key]
            require(
                isinstance(terms, list)
                and 1 <= len(terms) <= 20
                and all(map(phrase, terms))
                and len(set(terms)) == len(terms),
                "Use 1–20 distinct nonblank phrases of up to 256 characters.",
            )
    low, high = r.get("min_words", 0), r.get("max_words", 5 * 1024 * 1024)
    require(
        type(low) is int and type(high) is int and 0 <= low <= high <= 5 * 1024 * 1024,
        "Use consistent, nonnegative integer word limits.",
    )
    for term in r.get("include", []):
        require(
            not any(bad in term for bad in r.get("exclude", [])),
            "A required phrase contains a forbidden phrase.",
        )
        require(len(term.split()) <= high, "A required phrase exceeds the word limit.")


def text_checks(r, raw):
    body = decode(raw)
    result = []
    if "min_words" in r or "max_words" in r:
        count = sum(1 for _ in re.finditer(r"\S+", body))
        low, high = r.get("min_words", 0), r.get("max_words")
        result.append(
            compare(
                "Word count",
                {"min": low, "max": high},
                count,
                count >= low and (high is None or count <= high),
            )
        )
    for key in ("include", "exclude"):
        for term in r.get(key, []):
            at = body.find(term)
            present = at >= 0
            result.append(
                compare(
                    "Required phrase" if key == "include" else "Forbidden phrase",
                    term,
                    {"present": present, "offset": at if present else None},
                    present == (key == "include"),
                )
            )
    return result


def validate_json(r):
    require(
        set(r) == {"equals"} and isinstance(r["equals"], dict) and 1 <= len(r["equals"]) <= 32,
        "Specify 1–32 JSON pointer comparisons in equals.",
    )
    for path, want in r["equals"].items():
        require(
            len(path) <= 256
            and (not path or path.startswith("/"))
            and not re.search(r"~(?![01])", path),
            "Use JSON pointers such as /items/0/name.",
        )
        require(
            want is None
            or type(want) is bool
            or number(want)
            or isinstance(want, str)
            and len(want) <= 256,
            "Expected values must be short JSON scalars.",
        )
        parts = path.split("/")
        require(
            all("/".join(parts[:i]) not in r["equals"] for i in range(1, len(parts))),
            "A scalar field cannot have required children.",
        )


MISSING = object()


def lookup(obj, path):
    for token in path.split("/")[1:]:
        key = token.replace("~1", "/").replace("~0", "~")
        if isinstance(obj, dict) and key in obj:
            obj = obj[key]
        elif (
            isinstance(obj, list)
            and re.fullmatch(r"0|[1-9][0-9]*", key)
            and int(key) < len(obj)
        ):
            obj = obj[int(key)]
        else:
            return MISSING
    return obj


def json_checks(r, raw):
    obj = json_value(raw)
    results = []
    for path, want in sorted(r["equals"].items()):
        value = lookup(obj, path)
        ok = type(value) is type(want) and value == want
        shown = value
        if value is MISSING:
            shown = {"missing": True}
        elif isinstance(value, (dict, list)):
            shown = {"type": type(value).__name__, "length": len(value)}
        elif isinstance(value, str) and len(value) > 256:
            shown = {"prefix": value[:256], "truncated": True}
        results.append(compare(f"JSON {path or '(root)'}", want, shown, ok))
    return results


def validate_numeric(r):
    require(
        set(r) == {"target", "tolerance"}
        and all(map(number, r.values()))
        and r["tolerance"] >= 0,
        "Supply a finite target and a nonnegative absolute tolerance.",
    )


def numeric_checks(r, raw):
    actual = json_value(raw)
    require(number(actual), "Supply one finite JSON number.")
    target, tolerance = Decimal(str(r["target"])), Decimal(str(r["tolerance"]))
    with localcontext() as ctx:
        ctx.prec = 700
        delta = abs(Decimal(str(actual)) - target)
    return [
        compare("Absolute error", r, {"value": actual, "error": str(delta)}, delta <= tolerance)
    ]


def validate_classification(r):
    require(
        set(r) == {"labels", "min_accuracy"}
        and number(r["min_accuracy"])
        and 0 <= r["min_accuracy"] <= 1,
        "Set min_accuracy between 0 and 1 and supply reference labels.",
    )
    labels = r["labels"]
    require(
        isinstance(labels, list) and 1 <= len(labels) <= 50000 and all(map(phrase, labels)),
        "Supply 1–50,000 nonblank reference labels as strings.",
    )


def classification_checks(r, raw):
    predicted = json_value(raw)
    require(
        isinstance(predicted, list) and all(map(phrase, predicted)),
        "Supply a JSON array of predicted labels as strings.",
    )
    truth = r["labels"]
    if len(predicted) != len(truth):
        return [compare("Prediction count", len(truth), len(predicted), False)]
    errors = [i for i, (a, b) in enumerate(zip(truth, predicted, strict=True), 1) if a != b]
    correct = len(truth) - len(errors)
    observed = {
        "correct": correct,
        "total": len(truth),
        "accuracy": correct / len(truth),
        "first_errors": errors[:10],
        "truncated": len(errors) > 10,
    }
    return [
        compare(
            "Minimum accuracy",
            r["min_accuracy"],
            observed,
            correct >= Decimal(str(r["min_accuracy"])) * len(truth),
        )
    ]


def validate_file(r):
    require(
        set(r) == {"sha256"}
        and isinstance(r["sha256"], str)
        and re.fullmatch(r"[0-9a-f]{64}", r["sha256"]),
        "Supply the trusted lowercase SHA-256 digest (64 hex characters).",
    )


def file_checks(r, raw):
    actual = digest(raw)
    return [compare("SHA-256", r["sha256"], actual, r["sha256"] == actual)]


def validate_review(r):
    require(set(r) == {"question"} and phrase(r["question"]), "Supply a short review question.")


def review_checks(r, raw):
    return [Check("Manual assessment", "HUMAN_REVIEW", r["question"], {"bytes": len(raw)})]


PLUGINS = {
    "table": TABLE,
    "text": Plugin(
        validate_text,
        text_checks,
        "UTF-8 text · case-sensitive phrases and whitespace-separated words",
    ),
    "json": Plugin(validate_json, json_checks, "JSON · exact scalar values at specified paths"),
    "number": Plugin(validate_numeric, numeric_checks, "One JSON number · absolute tolerance"),
    "classification": Plugin(
        validate_classification,
        classification_checks,
        "JSON array of predicted strings · same order as the reference labels",
    ),
    "file": Plugin(
        validate_file, file_checks, "File bytes · compare against a trusted SHA-256"
    ),
    "review": Plugin(
        validate_review, review_checks, "Manual judgment required · never passes automatically"
    ),
}
