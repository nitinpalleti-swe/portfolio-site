"""EXERCISE (Nitin, about 30 minutes): the counts guard misses numbers.

The guard catches "several roles" but not "two roles", so "Two roles combine Java and AWS" reached visitors.
1. Delete the xfail line below and run:  .venv/bin/python -m pytest -q tests/test_exercise_count_guard.py
2. Make it pass by changing COUNT_CLAIM_RE in app.py. Think first: which sentences must NOT match?
xfail(strict=True) keeps the suite green now and turns it red if the fix lands but the marker stays.
"""

import pytest

from app import unsupported_count_claim

SOURCES = ["In telecom he integrated messaging workflows using JMS and Apache Kafka."]


@pytest.mark.xfail(strict=True, reason="exercise: number words and digits are not covered yet")
@pytest.mark.parametrize("answer, claim", [
    ("Two roles combine Java and AWS.", "Two roles"),
    ("He used it in three different jobs.", "three different jobs"),
    ("Kafka appears in 2 positions.", "2 positions"),
])
def test_catches_number_words(answer, claim):
    assert unsupported_count_claim(answer, SOURCES) == claim


@pytest.mark.parametrize("answer", [
    "He built two personal projects in 2026.",
    "He has 9 years of experience across earlier roles.",
    "One of his jobs used Kafka.",
])
def test_leaves_other_numbers_alone(answer):
    assert unsupported_count_claim(answer, SOURCES) is None
