import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from veriagent.run import run

ROOT = Path(__file__).resolve().parents[1]
H = b"college_id,name,fee_inr\n"
S = H + b"001,A,10\n"
O = H + b"002,B,20\n"


@pytest.mark.parametrize(
    "left,right,verdict,reason",
    [
        (None, S, "INCONCLUSIVE", "source_missing"),
        (S, None, "INCONCLUSIVE", "output_missing"),
        (S + b"001,A,11", b"", "INCONCLUSIVE", "source_conflict"),
        (b"", b"", "INCONCLUSIVE", "source_empty"),
        (S, b"", "FAIL", "output_empty"),
        (S, H + b" ,X,5", "FAIL", "output_blank_id"),
        (S, H + b'1,"', "FAIL", "output_csv"),
        (S, b"\xff", "FAIL", "output_encoding"),
        (S, H + b"1,2", "FAIL", "output_width"),
        (S, b"x,y,z", "FAIL", "output_header"),
        (S, H + b"a" * 4097, "INCONCLUSIVE", "output_cell_limit"),
    ],
)
def test_unavailable(left, right, verdict, reason):
    with patch("verifier.verify") as engine:
        r = run(left, right)
        engine.assert_not_called()
    assert (r.verdict, r.reason_code, r.baseline) == (verdict, reason, "NOT_RUN")
    assert r.findings == [] and r.finding_count is r.affected_id_count is None


def test_unknown_task():
    assert run(S, S, contract="another").reason_code == "unsupported"


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        True,
        (),
        ["bad"],
        [["missing", "001"]],
        [("missing", 1)],
        [("missing", "001", 1)],
        [("missing", "001")] * 2,
        [("absent", "001")],
        [("duplicate", "002")],
        [("extra", "001")],
        [("missing", "002")],
        [("changed", "001")],
    ],
)
def test_bad_response(invalid):
    with patch("verifier.verify", return_value=invalid):
        r = run(S, O)
    assert (r.verdict, r.reason_code) == ("ERROR", "invalid_response")
    assert r.findings == [] and r.finding_count is None


@pytest.mark.parametrize(
    "error,state",
    [
        (NotImplementedError(), "INCONCLUSIVE"),
        (TimeoutError("secret"), "ERROR"),
        (RuntimeError("secret"), "ERROR"),
    ],
)
def test_exceptions(error, state):
    with patch("verifier.verify", side_effect=error):
        r = run(S, S)
    assert r.verdict == state and r.baseline == "PASS"
    assert b"secret" not in r.export() and r.finding_count is None


def test_changed_duplicate_and_limits():
    src = H + b"001,A,10\n" * 15
    out = H + b'001,"B\nB",9\n' * 11 + b"001,A,10"
    with patch("verifier.verify", return_value=[("duplicate", "001"), ("changed", "001")]):
        r = run(src, out)
        assert r.export() == run(src, out).export()
    data = json.loads(r.export())
    assert data["source"]["sha256"] == hashlib.sha256(src).hexdigest()
    assert data["output"]["sha256"] == hashlib.sha256(out).hexdigest()
    assert r.affected_id_count == 1 and r.finding_count == 2
    c, d = r.findings
    assert c.code == "changed" and d.code == "duplicate"
    assert c.difference_count == 22 and len(c.differences) == 10
    assert (c.source_record_count, c.output_record_count) == (15, 12)
    assert c.source_records == c.output_records == list(range(1, 11))
    assert c.evidence_truncated and d.evidence_truncated
    assert c.differences[0].expected == "10" and c.differences[1].observed == "B\nB"
    assert c.differences[2].output_record == 2


def test_beyond_report_limit():
    src = H + b"".join(f"{i:03},A,10\n".encode() for i in range(101))
    pairs = [("missing", f"{i:03}") for i in reversed(range(101))]
    with patch("verifier.verify", return_value=pairs):
        r = run(src, H)
        assert r.findings_truncated and len(r.findings) == 100
        assert r.findings[-1].college_id == "099"
        assert r.finding_count == r.affected_id_count == 101
        pairs.append(("missing", "zzz"))
        assert run(src, H).verdict == "ERROR"


def test_literal_and_immutable():
    def response(left, right):
        assert left[0]["college_id"] == "001"
        right.clear()
        return [("changed", "001")]

    with patch("verifier.verify", side_effect=response):
        r = run(S, H + b"001,<a>,=1+1")
    assert [v.observed for v in r.findings[0].differences] == ["=1+1", "<a>"]
    with patch("verifier.verify", return_value=[("changed", "001")]):
        assert run(S, S).verdict == "ERROR"
