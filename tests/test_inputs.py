import pytest

from veriagent.inputs import MAX_BYTES, MAX_ROWS, Invalid, Summary, parse

H = b"college_id,name,fee_inr\n"
R = b"001,A,1\n"


@pytest.mark.parametrize("role", ["source", "output"])
@pytest.mark.parametrize(
    "raw,reason",
    [
        (None, "missing"),
        (b"", "empty"),
        (b"\xff", "encoding"),
        (b"id,name,name\n", "header"),
        (b"name,college_id,fee_inr\n", "header"),
        (H + b'"open', "csv"),
        (H + b'"x"x,y,z\n', "csv"),
        (H + b"1,a\n", "width"),
        (H + R + b"\n", "width"),
        (H + b"1,a,b,c\n", "width"),
        (H + b" ,a,b\n", "blank_id"),
        (H + b"1," + b"a" * 150000 + b",2", "cell_limit"),
    ],
)
def test_invalid(role, raw, reason):
    with pytest.raises(Invalid) as err:
        parse(raw, role, Summary())
    assert err.value.code == f"{role}_{reason}"
    assert err.value.definite == (role == "output" and reason not in {"missing", "cell_limit"})


@pytest.mark.parametrize(
    "raw,reason",
    [
        (H, "no_rows"),
        (H + R + b"001,A,01", "conflict"),
        (H + b"1,\t,2", "blank_cell"),
        (H + b"1,B, ", "blank_cell"),
    ],
)
def test_untrusted(raw, reason):
    with pytest.raises(Invalid, match="source_" + reason):
        parse(raw, "source", Summary())
    parse(raw, "output", Summary())


def test_logical_records():
    raw = b"\xef\xbb\xbf" + H + b'001,"A,\r\n""B""", 001 \r\n' * 2 + b"1,A,001"
    t = parse(raw, "source", Summary())
    assert t.rows[0] == {"college_id": "001", "name": 'A,\r\n"B"', "fee_inr": " 001 "}
    assert t.records == {"001": [1, 2], "1": [3]}


@pytest.mark.parametrize("role", ["source", "output"])
def test_boundaries(role):
    unit = b"1," + b"a" * 4091 + b",1\n"
    # Repeated rows plus a distinct tail exactly fill the byte budget.
    whole, left = divmod(MAX_BYTES - len(H), len(unit))
    exact = H + unit * whole + b"2," + b"b" * (left - 5) + b",2\n"
    assert len(exact) == MAX_BYTES
    for data, over, limit in [
        (exact, exact + b"x", "byte"),
        (H + R * MAX_ROWS, H + R * (MAX_ROWS + 1), "row"),
        (
            H + ("1," + "é" * 4096 + ",2").encode(),
            H + ("1," + "é" * 4097 + ",2").encode(),
            "cell",
        ),
    ]:
        parse(data, role, Summary())
        with pytest.raises(Invalid, match=f"{role}_{limit}_limit") as err:
            parse(over, role, Summary())
        assert not err.value.definite
