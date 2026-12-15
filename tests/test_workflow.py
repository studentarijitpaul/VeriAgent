import json
from dataclasses import replace

import pytest

from veriagent.contracts import Clarify, compile_prompt, encode, fingerprint, read_plan
from veriagent.inputs import MAX_BYTES
from veriagent.plugins import PLUGINS, Invalid, digest
from veriagent.workflow import checkpoint, restore, verify_task


def run(prompt, raw):
    plan = compile_prompt(prompt)
    return verify_task(
        plan, {plan["steps"][0]["id"]: raw}, approved=fingerprint(plan), execution="COMPLETED"
    )


@pytest.mark.parametrize(
    "prompt,good,bad",
    [
        ('Include "OK"\nExclude "TODO"\nUse 1 to 3 words', b"OK finished", b"OK TODO"),
        (
            'Expect /items/0/id = "007"\nExpect /x~1y = null',
            b'{"items":[{"id":"007"}],"x/y":null}',
            b'{"items":[{"id":"007"}]}',
        ),
        ("Expect /ok = true", b'{"ok":true}', b'{"ok":1}'),
        ("Target 0.3 +/- 0.1", b"0.4", b"0.40001"),
        (
            'Accuracy >= 0.75 against ["a","b","a","b"]',
            b'["a","a","a","b"]',
            b'["a","a","a","a"]',
        ),
        ("SHA256 " + digest(b"\x00\x01"), b"\x00\x01", b"\x00\x02"),
        (
            'Table {"columns":["sku","qty"],"required":["qty"],"rows":1}',
            b'sku,qty\n"1,2",42\n',
            b"sku,qty\n1, \n",
        ),
    ],
)
def test_pass_and_fail(prompt, good, bad):
    report = run(prompt, good)
    assert report["verdict"] == "PASS"
    assert report["steps"][0]["sha256"] == digest(good)
    assert run(prompt, bad)["verdict"] == "FAIL"
    assert report == run(prompt, good)


@pytest.mark.parametrize("prompt", ["", "Do a great job", 'Include "A"\nuse a powerful model'])
def test_no_partial_compilation(prompt):
    with pytest.raises(Clarify):
        compile_prompt(prompt)


@pytest.mark.parametrize(
    "prompt",
    [
        'Include "a"\nExclude "a"',
        "Use 12 to 2 words",
        'Include "a b c"\nUse 1 to 2 words',
        "Expect /ok = true\nExpect /ok = false",
        "Expect /ok = true\nExpect /ok/x = 1",
        "Target 4 +/- -1",
        "Target true +/- 1",
        "Target 1e999 +/- 0",
        'Accuracy >= 1.5 against ["a"]',
        "Accuracy >= 1 against []",
        "SHA256 x",
        'Table {"columns":["x","x"],"rows":0}',
        'Table {"rows":1,"columns":["x"],"required":["z"]}',
        'Review ""',
        'Include "a"\nInclude "a"',
    ],
)
def test_invalid_contract(prompt):
    with pytest.raises(Invalid):
        compile_prompt(prompt)


@pytest.mark.parametrize(
    "raw",
    [b'{"a":2,"a":1}', b'{"a":1.00000000000000000001}', b'{"a":NaN}', b"\xff", b"{}", b"[]"],
)
def test_bad_json(raw):
    assert run("Expect /a = 1", raw)["verdict"] == "FAIL"


def test_review_and_alignment():
    assert run('Review "Check the citations"', b"great")["verdict"] == "HUMAN_REVIEW"
    assert run('Accuracy >= 0 against ["a","a"]', b'["a"]')["verdict"] == "FAIL"


def test_approval_and_shape():
    p = compile_prompt('Include "A"')
    key = fingerprint(p)
    p["goal"] = "Changed"
    with pytest.raises(Invalid, match="approve"):
        verify_task(p, {}, approved=key)
    p["steps"] *= 2
    with pytest.raises(Invalid, match="unique"):
        read_plan(encode(p))


def test_interrupt_and_resume():
    p = compile_prompt('Include "A"\nTarget 3 +/- 0')
    evidence = {"text": b"A"}
    key = fingerprint(p)

    def verify(inputs, state):
        return verify_task(p, inputs, execution=state, approved=key)

    assert verify({}, "COMPLETED")["verdict"] == "INCONCLUSIVE"
    partial = verify(evidence, "INTERRUPTED")
    assert partial["verdict"] == "PARTIAL" and partial["missing_steps"] == ["number"]
    saved = checkpoint(p, evidence)
    resumed = restore(p, saved) | {"number": b"3"}
    for state in ("RUNNING", "INTERRUPTED", "UNKNOWN"):
        assert verify(resumed, state)["verdict"] == "INCONCLUSIVE"
    assert verify(resumed, "COMPLETED")["verdict"] == "PASS"
    assert verify({"number": b"4"}, "INTERRUPTED")["verdict"] == "FAIL"
    assert verify(resumed | {"text": b"X"}, "COMPLETED")["verdict"] == "FAIL"
    with pytest.raises(Invalid, match="exact contract"):
        restore(compile_prompt("Target 3 +/- 0"), saved)
    obj = json.loads(saved)
    obj["artifacts"]["text"]["base64"] = "Qg=="
    with pytest.raises(Invalid, match="hash"):
        restore(p, encode(obj))
    obj["artifacts"]["text"]["sha256"] = digest(b"B")
    assert verify(restore(p, encode(obj)) | {"number": b"3"}, "COMPLETED")["verdict"] == "FAIL"


def test_limits():
    p = compile_prompt("Target 1 +/- 0")
    for inputs in ({"other": b"1"}, {"number": b"x" * (MAX_BYTES + 1)}):
        with pytest.raises(Invalid):
            checkpoint(p, inputs)


def test_plugin_fault_is_private(monkeypatch):
    def stop(*args):
        raise RuntimeError("confidential")

    for evaluator in (stop, lambda *_: [], lambda *_: [True]):
        monkeypatch.setitem(PLUGINS, "number", replace(PLUGINS["number"], evaluate=evaluator))
        result = run("Target 3 +/- 0", b"3")
        assert result["verdict"] == "ERROR" and b"confidential" not in encode(result)
