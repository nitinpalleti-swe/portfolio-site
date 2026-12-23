"""Retrieval regressions (BM25, no model calls). Adding knowledge files must not crowd out his roles."""

import knowledge


def top(query: str, k: int = 6) -> list[str]:
    return [c.id for c, _ in knowledge.retrieve(query, k)]


def test_kafka_finds_earlier_role_work_in_top_3():
    assert {"experience-earlier#4", "experience-earlier#6"} & set(top("kafka", 3))


def test_java_and_aws_retrieves_current_and_earlier_work():
    ids = top("Which of his jobs used Java and AWS?")
    assert {"experience-earlier#3", "experience-jpmc-offers#3"} <= set(ids)


def test_where_before_finds_the_earlier_roles_overview():
    assert top("Where did Nitin work before?", 1) == ["experience-earlier#1"]


def test_unknown_technology_retrieves_nothing():
    assert top("Has Nitin used Rust?") == []


def test_monitoring_finds_datadog_section():
    assert "experience-jpmc-offers#6" in top("What monitoring tools has he used?")


def test_masters_ranks_first():
    assert top("masters degree", 1) == ["education#1"]


def test_no_phone_number_in_knowledge():
    assert not any(knowledge.PHONE_LIKE.search(c.text) for c in knowledge.CHUNKS)


def test_a_role_section_brings_the_section_that_names_the_role_and_stack(monkeypatch, tmp_path):
    """java-and-aws (eval 2026-11-18): the AWS section was retrieved without the one that says the role uses Java."""
    from test_privacy import chat_events
    events = chat_events(monkeypatch, tmp_path, "ok", question="Which of his jobs used Java and AWS?")
    ids = [s["id"] for s in events[0]["sources"]]
    assert {"experience-jpmc-offers#1", "experience-jpmc-offers#3", "experience-earlier#1"} <= set(ids)
    assert len(ids) == len(set(ids))
