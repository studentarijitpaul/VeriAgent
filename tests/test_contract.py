"""Exercise the installed verifier and the independent report path."""

import json

import pytest
from hypothesis import given, seed, settings
from hypothesis import strategies as st

import lab
from veriagent.run import run

H = b"college_id,name,fee_inr\n"
A = b"001,A,10\n"
B = b"002,B,20\n"
C = b"003,B,30\n"
CASES = json.loads((lab.ROOT / "expected.json").read_text())


def check(source, output, expected):
    r = run(source, output)
    assert r.verdict == ("FAIL" if expected else "PASS")
    assert r.finding_count == len(expected)
    assert r.affected_id_count == len({key for _, key in expected})
    assert [(i.code, i.college_id) for i in r.findings] == sorted(expected)


@pytest.mark.parametrize("case", list(CASES))
def test_starter(case):
    expected = list(map(tuple, CASES[case]))
    check(
        (lab.ROOT / "source.csv").read_bytes(),
        (lab.ROOT / "cases" / f"{case}.csv").read_bytes(),
        expected,
    )
    assert sorted(lab.verify(lab.read("source.csv"), lab.read(f"cases/{case}.csv"))) == sorted(
        expected
    )


@pytest.mark.parametrize(
    "candidate,expected",
    [
        (b"1,A,10\n" + B + C, [("missing", "001"), ("extra", "1")]),
        (A + b"002,B,30\n003,B,20\n", [("changed", "002"), ("changed", "003")]),
        (b"001,A,11\n" + A + B + C, [("duplicate", "001"), ("changed", "001")]),
        (A + b"001,A,11\n" + B + C, [("duplicate", "001"), ("changed", "001")]),
        (A + B + C + b"X,A,1\n" * 2, [("duplicate", "X"), ("extra", "X")]),
        (b"", [("missing", "001"), ("missing", "002"), ("missing", "003")]),
        (b"001,,\n" + B + C, [("changed", "001")]),
    ],
)
def test_additional(candidate, expected):
    check(H + A + B + C, H + candidate, expected)


@seed(15122026)
@settings(max_examples=40, deadline=None)
@given(
    st.lists(st.integers(min_value=0, max_value=9999), min_size=1, max_size=25, unique=True),
    st.data(),
)
def test_permutation_and_mutation(ids, data):
    rows = [f"{i:04},College,{i}\n".encode() for i in ids]
    output = b"".join(data.draw(st.permutations(rows)))
    source = H + b"".join(rows)
    key = data.draw(st.sampled_from(ids))
    repeated = source + data.draw(st.sampled_from(rows))
    check(source, H + output, [])
    check(repeated, H + output, [])
    changed = output.replace(f"{key:04},College,".encode(), f"{key:04},College ,".encode())
    check(repeated, H + changed, [("changed", f"{key:04}")])


def test_mixed_export_reconciles_each_issue_and_logical_record():
    # A quoted newline spans two physical lines but still occupies one record.
    original = H + b'007,"North,\nCampus",0100\n' * 2 + b'7,"North,\nCampus",100\n'
    candidate = H + b'007,"North,\nCampus",0100\n' + b"007,South,100\n" * 2 + b"X,North,0\n" * 3
    report = run(original, candidate)
    assert report.verdict == "FAIL"
    assert (report.finding_count, report.affected_id_count) == (5, 3)
    assert [(f.code, f.college_id) for f in report.findings] == [
        ("changed", "007"),
        ("duplicate", "007"),
        ("duplicate", "X"),
        ("extra", "X"),
        ("missing", "7"),
    ]
    change = report.findings[0]
    assert change.source_records == [1, 2] and change.output_records == [1, 2, 3]
    assert change.difference_count == 4
    assert change.differences[0].expected == "0100"
    assert change.differences[0].observed == "100"


def test_direct_verifier_rejects_conflicting_originals():
    row = {"college_id": "A", "name": "Same", "fee_inr": "10"}
    with pytest.raises(ValueError, match="Conflicting"):
        lab.verify([row, dict(row, name="Other")], [row])


def test_distinct_source_duplicates_and_inputs_preserved():
    source = lab.read("source.csv")
    output = lab.read("cases/reordered.csv")
    before = [row.copy() for row in source + output]
    assert lab.verify(source, output) == []
    assert source + output == before


def test_real_verifier_truncates_evidence_without_losing_totals():
    source = H + b"".join(f"{i:04},A,9\n".encode() for i in range(120))
    result = run(source, H + b"0000,X,0\n" * 21)
    assert result.verdict == "FAIL" and result.findings_truncated
    assert result.affected_id_count == 120 and result.finding_count == 121
    assert len(result.findings) == 100
    changed = result.findings[0]
    assert changed.difference_count == 42 and len(changed.differences) == 10
    assert changed.evidence_truncated
