from decimal import Decimal

import pytest

from veriagent.ai import model
from veriagent.ai.review import numbers, review_draft


@pytest.mark.parametrize(
    ("text", "instructions"),
    [
        ("Temperature within 0.4 of -6.5.", "Target -6.9 +/- 0.4"),
        ("Require 7 +/- 0.1.", "Target 7 +/- 0.2"),
        ("Accept 75% on fox, owl, owl, fox.", 'Accuracy >= 0.75 against ["fox","owl"]'),
        ('Accuracy 80% on ["yes","no"].', 'Accuracy >= 0.8 against ["no","yes"]'),
        ("I need 90% accuracy.", 'Accuracy >= 0.9 against ["A","B"]'),
        ("Check the first item.", "Expect /items[0]/id = 1"),
        ("Verify this file.", "SHA256 " + "a" * 64),
    ],
)
def test_draft_asks_for_clarification_on_suspect_literals(monkeypatch, text, instructions):
    monkeypatch.setattr(model, "load", lambda *_: None)
    monkeypatch.setattr(model, "generate", lambda *_: {"instructions": instructions})
    assert list(model.draft(text)) == ["question"]


@pytest.mark.parametrize(
    ("text", "instructions"),
    [
        ("Temperature within 0.4 of -6.5.", "Target -6.5 +/- 0.4"),
        ("The total must be exactly 17.", "Target 17 +/- 0"),
        (
            "75 percent accuracy for fox, owl, owl, fox.",
            'Accuracy >= 0.75 against ["fox","owl","owl","fox"]',
        ),
        ('Score 90% against ["yes","no"].', 'Accuracy >= 0.9 against ["yes","no"]'),
        ("First item's ID is 7", "Expect /items/0/id = 7"),
        ("Check " + "a" * 64, "SHA256 " + "a" * 64),
    ],
)
def test_matching_references_survive(text, instructions):
    proposal = {"instructions": instructions}
    assert review_draft(text, proposal) == proposal


def test_percent_and_sign():
    assert numbers("75%, -4.5 and 1e-5") == {Decimal("0.75"), Decimal("-4.5"), Decimal("1e-5")}
    question = {"question": "Which numbers?"}
    assert review_draft("Check it", question) == question
