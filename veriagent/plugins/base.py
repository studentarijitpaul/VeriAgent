"""Small interface for deterministic, offline artifact checks."""

import hashlib
import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Literal


class Invalid(ValueError):
    """Safe, fixed diagnostic for bad contracts and evidence."""


def require(ok, reason):
    if not ok:
        raise Invalid(reason)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Invalid("Use UTF-8 text.") from None


def unique(items):
    result = {}
    for key, value in items:
        require(key not in result, "Remove duplicate JSON keys.")
        result[key] = value
    return result


def finite(s):
    number = float(s)
    require(math.isfinite(number), "Use finite JSON numbers.")
    try:
        require(
            Decimal(s) == Decimal(str(number)),
            "Use numbers that round-trip without precision loss.",
        )
    except InvalidOperation:
        raise Invalid("Use representable numbers.") from None
    return number


def json_value(data: bytes):
    try:
        value = json.loads(
            decode(data), object_pairs_hook=unique, parse_float=finite, parse_constant=finite
        )
        json.dumps(value, ensure_ascii=False).encode()
        return value
    except Invalid:
        raise
    except (ValueError, RecursionError, OverflowError):
        raise Invalid("Use valid UTF-8 JSON with bounded nesting.") from None


@dataclass(frozen=True)
class Check:
    label: str
    status: Literal["PASS", "FAIL", "HUMAN_REVIEW"]
    expected: object
    observed: object


def compare(label, expected, observed, ok):
    return Check(label, "PASS" if ok else "FAIL", expected, observed)


@dataclass(frozen=True)
class Plugin:
    validate: Callable[[dict], None]
    evaluate: Callable[[dict, bytes], list[Check]]
    help: str
