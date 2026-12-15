"""General CSV shape and completeness checks. No domain-specific comparison."""

import csv
from io import StringIO

from .base import Invalid, Plugin, compare, decode, require


def validate_table(r):
    require(
        set(r) >= {"columns", "rows"} and r.keys() <= {"columns", "rows", "required"},
        "Specify columns, data row count and optional required columns.",
    )
    columns = r["columns"]
    require(
        isinstance(columns, list)
        and 1 <= len(columns) <= 100
        and all(isinstance(c, str) and c.strip() and len(c) <= 128 for c in columns)
        and len(columns) == len(set(columns)),
        "Provide up to 100 distinct column headers.",
    )
    require(type(r["rows"]) is int and 0 <= r["rows"] <= 50000, "Specify 0–50,000 data rows.")
    filled = r.get("required", [])
    require(
        isinstance(filled, list)
        and len(filled) <= len(columns)
        and all(c in columns for c in filled)
        and len(set(filled)) == len(filled),
        "Only list distinct required columns from the header.",
    )


def table_checks(r, raw):
    reader = csv.reader(StringIO(decode(raw), newline=""), strict=True)
    count = 0
    blanks = 0
    first = []
    try:
        names = next(reader, None)
        if names != r["columns"]:
            return [
                compare(
                    "Ordered headers",
                    r["columns"],
                    None
                    if names is None
                    else {"count": len(names), "preview": [s[:128] for s in names[:10]]},
                    False,
                )
            ]
        indices = [names.index(n) for n in r.get("required", [])]
        for count, row in enumerate(reader, 1):
            if count > 50000 or len(row) != len(names):
                return [
                    compare(
                        f"Data record {count}",
                        len(names) if count <= 50000 else "at most 50000 rows",
                        len(row) if count <= 50000 else "too many rows",
                        False,
                    )
                ]
            for index in indices:
                if not row[index].strip():
                    blanks += 1
                    if len(first) < 10:
                        first.append({"record": count, "column": names[index]})
    except csv.Error:
        raise Invalid("Check CSV quoting and cell sizes.") from None
    checks = [
        compare("Ordered headers", names, names, True),
        compare("Data rows", r["rows"], count, count == r["rows"]),
    ]
    if indices:
        checks.append(
            compare("Blank required cells", 0, {"count": blanks, "first": first}, blanks == 0)
        )
    return checks


TABLE = Plugin(
    validate_table, table_checks, "UTF-8 CSV · ordered headers, row count and required cells"
)
