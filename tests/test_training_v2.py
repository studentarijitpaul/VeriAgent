"""Offline checks of the public synthetic data and the scoring protocol."""

import json
from pathlib import Path

import pytest

from training.benchmark import compare
from veriagent.ai.data import examples

DATA = Path("training/v2")


def test_separate_splits_and_full_coverage():
    seen = set()
    # Reserve the original validation and probe prompts as well.
    for path in (
        Path("training/validation.jsonl"),
        Path("adapters/qwen2.5-0.5b-v1/probes.jsonl"),
    ):
        list(examples(path, seen))

    for name, count in [("train", 240), ("validation", 24), ("test", 24)]:
        pairs = list(examples(DATA / f"{name}.jsonl", seen))
        assert len(pairs) == count
        if name == "train":
            assert set(examples(Path("training/train.jsonl"), set())) <= set(pairs)
        answers = [json.loads(answer) for _, answer in pairs]
        assert any("question" in a for a in answers)
        assert any("\n" in a.get("instructions", "") for a in answers)
        assert {
            rule.split()[0] for a in answers for rule in a.get("instructions", "").splitlines()
        } == {
            "Include",
            "Exclude",
            "Use",
            "Expect",
            "Table",
            "Target",
            "Accuracy",
            "SHA256",
            "Review",
        }


@pytest.mark.parametrize(
    ("expected", "draft"),
    [
        ('Expect /status = "007"', "Expect /status = 7"),
        ("Expect /ready = false", "Expect /ready = 0"),
        ('Include "News"\nExclude "Draft"', 'Include "News"'),
        ("Target 3 +/- 0.2", "Target 3 +/- 2"),
        ('Table {"columns":["a","b"],"rows":2}', 'Table {"columns":["b","a"],"rows":2}'),
    ],
)
def test_valid_drafts_can_change_meaning(expected, draft):
    wanted = {"instructions": expected}
    assert compare(wanted, wanted)
    assert not compare(wanted, {"instructions": draft})
    assert not compare(wanted, {"question": "What is the intended value?"})


def test_clarification_exactness_is_literal():
    question = {"question": "Which labels?"}
    assert compare(question, question)
    assert not compare(question, {"question": "Which reference labels?"})
