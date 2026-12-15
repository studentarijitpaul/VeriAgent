"""Validate one CSV at a time. Keep each logical record's original spelling."""

import csv
from dataclasses import dataclass
from hashlib import sha256
from io import StringIO
from typing import Literal

HEADERS = ["college_id", "name", "fee_inr"]
MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 50_000
MAX_CELL = 4096
Role = Literal["source", "output"]
Row = dict[str, str]


@dataclass
class Summary:
    sha256: str | None = None
    row_count: int | None = None
    unique_id_count: int | None = None


@dataclass
class Table:
    rows: list[Row]
    records: dict[str, list[int]]

    def copies(self) -> list[Row]:
        return [row.copy() for row in self.rows]


class Invalid(ValueError):
    def __init__(self, role: Role, reason: str):
        self.code = f"{role}_{reason}"
        self.definite = role == "output" and reason not in {
            "missing",
            "byte_limit",
            "row_limit",
            "cell_limit",
        }
        super().__init__(self.code)


def describe(data: bytes | None) -> Summary:
    if data is None or len(data) > MAX_BYTES:
        return Summary()
    return Summary(sha256(data).hexdigest())


def parse(data: bytes | None, role: Role, summary: Summary) -> Table:
    if data is None:
        raise Invalid(role, "missing")
    if len(data) > MAX_BYTES:
        raise Invalid(role, "byte_limit")
    rows: list[Row] = []
    records: dict[str, list[int]] = {}
    try:
        stream = StringIO(data.decode("utf-8-sig"), newline="")
        reader = csv.reader(stream, strict=True)
        for number, cells in enumerate(reader):
            if number > MAX_ROWS:
                raise Invalid(role, "row_limit")
            if any(len(cell) > MAX_CELL for cell in cells):
                raise Invalid(role, "cell_limit")
            if number == 0:
                if cells != HEADERS:
                    raise Invalid(role, "header")
                continue
            if len(cells) != len(HEADERS):
                raise Invalid(role, "width")
            key = cells[0]
            if not key.strip():
                raise Invalid(role, "blank_id")
            row = dict(zip(HEADERS, cells, strict=True))
            positions = records.setdefault(key, [])
            if role == "source":
                if any(not cell.strip() for cell in cells):
                    raise Invalid(role, "blank_cell")
                if positions and rows[positions[0] - 1] != row:
                    raise Invalid(role, "conflict")
            positions.append(number)
            rows.append(row)
        if reader.line_num == 0:
            raise Invalid(role, "empty")
    except UnicodeDecodeError:
        raise Invalid(role, "encoding") from None
    except csv.Error as exc:
        reason = "cell_limit" if "field larger" in str(exc) else "csv"
        raise Invalid(role, reason) from None
    summary.row_count = len(rows)
    summary.unique_id_count = len(records)
    if role == "source" and not rows:
        raise Invalid(role, "no_rows")
    return Table(rows, records)
