"""Check a deduplicated export against its original string-valued records."""

from collections.abc import Iterable, Mapping

Row = Mapping[str, str]


def verify(source: Iterable[Row], output: Iterable[Row]) -> list[tuple[str, str]]:
    """Report each issue once per ID, independent of row order.

    The upload path checks headers and limits before calling this function.
    A conflicting original has no single reference value, even for direct callers.
    """
    original = {}
    for row in source:
        key = row["college_id"]
        fields = row["name"], row["fee_inr"]
        if original.setdefault(key, fields) != fields:
            raise ValueError("Conflicting rows for the same original ID.")

    seen = set()
    issues = set()
    for row in output:
        key = row["college_id"]
        if key in seen:
            issues.add(("duplicate", key))
        seen.add(key)
        if key not in original:
            issues.add(("extra", key))
        elif original[key] != (row["name"], row["fee_inr"]):
            issues.add(("changed", key))

    issues.update(("missing", key) for key in original.keys() - seen)
    return sorted(issues)
