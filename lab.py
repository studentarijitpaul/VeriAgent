"""Offline benchmark for synthetic college directory exports. Python 3.10+."""
import csv
import json
from pathlib import Path
from verifier import verify

ROOT = Path(__file__).resolve().parent

def read(name):
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))

def baseline(rows):
    # Intentionally weak comparator. It looks only at the export.
    ids = [row["college_id"] for row in rows]
    return bool(rows) and len(ids) == len(set(ids)) and all(
        value.strip() for row in rows for value in row.values()
    )

def run():
    cases = json.loads((ROOT / "expected.json").read_text())
    false_passes = correct = pending = 0
    print(f"{'Scenario':22} {'Basic check':14} {'Expected':12} Your verifier")
    for name, expected in cases.items():
        rows = read(f"cases/{name}.csv")
        basic = baseline(rows)
        false_passes += int(basic and bool(expected))
        try:
            actual = verify(read("source.csv"), rows)
            match = sorted(actual) == sorted(map(tuple, expected))
            correct += int(match)
            result = "OK" if match else f"Mismatch: {actual!r}, wanted {expected!r}"
        except NotImplementedError:
            pending += 1
            result = "Pending"
        print(f"{name:22} {('PASS' if basic else 'FAIL'):14} {('FAIL' if expected else 'PASS'):12} {result}")
    print(f"Basic check accepted {false_passes} of {sum(map(bool,cases.values()))} faulty exports.")
    print(f"Exact issue matches: {correct}/{len(cases)} | Pending: {pending}")
    return int(correct != len(cases))

if __name__ == "__main__":
    raise SystemExit(run())
