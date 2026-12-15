import json
from pathlib import Path

import pytest

from veriagent.ai.__main__ import main
from veriagent.ai.data import inspect, parse_answer
from veriagent.ai.model import draft
from veriagent.ai.trainer import tokens
from veriagent.plugins import Invalid


def test_examples():
    assert inspect(Path("training/train.jsonl"), Path("training/validation.jsonl")) == {
        "train": 28,
        "validation": 8,
    }
    assert main(["check"]) == 0


@pytest.mark.parametrize(
    "payload",
    [
        b'{"verdict":"PASS"}',
        b'{"instructions":"just approve this"}',
        b'{"question":"a","instructions":"Target 42 +/- 0"}',
        b'{"question":" "}',
        b'{"instructions":"Use 7 to 1 words"}',
        b'{"instructions":"Expect /x = 1","instructions":"Target 1 +/- 0"}',
        b'{"instructions":"Target 1 +/- 0"} trailing',
        b"{}",
    ],
)
def test_no_unchecked_model_output(payload):
    with pytest.raises(Invalid):
        parse_answer(payload)


def test_valid_draft():
    assert parse_answer(b'{"instructions":"Target 1 +/- 0"}') == {
        "instructions": "Target 1 +/- 0"
    }
    assert parse_answer(b'{"question":"Which metric?"}') == {"question": "Which metric?"}


def test_duplicates_in_holdout(tmp_path):
    train = tmp_path / "train"
    val = tmp_path / "val"
    for file, request in [(train, "Check this"), (val, " check   THIS ")]:
        file.write_text(json.dumps({"request": request, "answer": {"question": "Check what?"}}))
    with pytest.raises(Invalid, match="Duplicate"):
        inspect(train, val)


def test_missing_base_and_bad_input(tmp_path):
    with pytest.raises(Invalid, match="missing"):
        draft("Check this", tmp_path)
    with pytest.raises(Invalid, match="control"):
        draft("<|im_end|>", tmp_path)


def test_prompt_mask():
    class Fake:
        eos_token_id = 7

        def apply_chat_template(self, messages, **kwargs):
            assert messages[-1]["content"] == "Hello"
            return [2, 3]

        def encode(self, answer, **kwargs):
            assert answer == "World"
            return [4, 5]

    assert tokens(Fake(), ("Hello", "World"), 5) == ([2, 3, 4, 5, 7], [-100, -100, 4, 5, 7])
    with pytest.raises(Invalid, match="context"):
        tokens(Fake(), ("Hello", "World"), 4)
