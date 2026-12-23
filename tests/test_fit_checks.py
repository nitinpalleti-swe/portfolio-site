"""Unit tests for the deterministic job-fit checks (no API key or network needed).

Run:  .venv/bin/python -m pytest -q tests/
"""

import re

import pytest

from app import FitReport, FitRequirement, check_fit_report


def check(requirement: str, source_id: str, status: str = "match", jd: str = "job text", evidence: str = "e"):
    report = FitReport(role_title="T", overall_fit="good", summary="s",
                       requirements=[FitRequirement(requirement=requirement, status=status, evidence=evidence, source_id=source_id)])
    fixed, notes = check_fit_report(report, jd)
    return fixed, notes


@pytest.mark.parametrize("requirement, source_id, expected", [
    # Python/ML cap respects alternatives: "X or Python" keeps match when the cited source supports X.
    ("Strong Java or Python and REST microservices", "skills#1", "match"),
    ("Java or Python", "skills#1", "match"),
    ("Java or Python", "skills#7", "match"),        # skills#7 states "his primary language is Java"
    ("Strong Java or Python and REST microservices", "experience-earlier#2", "match"),  # the section says "Java"
    ("Python required", "skills#7", "partial"),     # Python match needs the production Python source
    ("Python/Go backend services", "skills#1", "partial"),  # the alternative (Go) isn't supported → capped
    ("Machine learning or deep learning frameworks", "skills#6", "partial"),  # every option is ML → capped
    # General Python development can match when cited to Agentic Compass (production Python at work) ...
    ("Python development", "project-agentic-compass#7", "match"),
    ("Strong Python backend experience", "project-agentic-compass#1", "match"),
    # ... but ML research / model training / data-science libraries stay capped whatever the source.
    ("Python and PyTorch for model training", "project-agentic-compass#7", "partial"),
    ("pandas and NumPy data analysis", "project-agentic-compass#7", "partial"),
])
def test_python_ml_cap(requirement, source_id, expected):
    fixed, _ = check(requirement, source_id)
    assert fixed.requirements[0].status == expected


def test_unknown_source_becomes_gap():
    fixed, notes = check("Kubernetes", "made-up#3")
    assert (fixed.requirements[0].status, fixed.requirements[0].source_id) == ("gap", "")
    assert notes


def test_sourceless_partial_becomes_gap():
    fixed, _ = check("Kafka", "", status="partial")
    assert fixed.requirements[0].status == "gap"


@pytest.mark.parametrize("requirement, expected", [
    ("10+ years of backend experience", "partial"),  # profile#1 states 9 years
    ("5+ years of backend experience", "match"),
])
def test_years_need_a_source(requirement, expected):
    fixed, _ = check(requirement, "profile#1")
    assert fixed.requirements[0].status == expected


def test_no_sponsorship_adds_work_auth_gap():
    fixed, notes = check("Java", "skills#1", jd="We are unable to sponsor visas for this position.")
    auth = [r for r in fixed.requirements if r.source_id.startswith("looking-for#")]
    assert len(auth) == 1 and auth[0].status == "gap"


def test_sponsorship_available_adds_nothing():
    fixed, _ = check("Java", "skills#1", jd="Visa sponsorship available.")
    assert len(fixed.requirements) == 1


def test_overall_fit_capped_by_rows():
    report = FitReport(role_title="T", overall_fit="strong", summary=" ".join(["w"] * 70), requirements=[
        FitRequirement(requirement="Swift", status="gap", evidence="e", source_id=""),
        FitRequirement(requirement="Java", status="match", evidence="e", source_id="skills#1"),
    ])
    fixed, _ = check_fit_report(report, "job text")
    assert fixed.overall_fit == "partial"
    assert fixed.summary == "Partial fit: 1 of 2 requirements match and 0 partly match. Gaps: Swift."


# Evidence naming an employer/project must cite a source about it: re-point when one fits, otherwise downgrade.
@pytest.mark.parametrize("evidence, cited, expected_id", [
    ("Built Java/Spring Boot microservices and REST APIs for the Offers team at MAS Global.", "skills#1",
     "experience-jpmc-offers#1"),
    ("Agentic Compass has two-layer evals with skill-selection prompts and routing fixtures.", "project-paymentops#1",
     "project-agentic-compass#8"),
])
def test_wrong_employer_citation_is_repointed(evidence, cited, expected_id):
    fixed, notes = check("Event-driven messaging", cited, evidence=evidence)
    assert (fixed.requirements[0].source_id, fixed.requirements[0].status) == (expected_id, "match")
    assert any("citation moved" in n for n in notes)


def test_wrong_employer_citation_without_a_fit_is_downgraded():
    fixed, notes = check("Kubernetes", "skills#1", evidence="Led a Kubernetes migration at MAS Global.")
    assert (fixed.requirements[0].source_id, fixed.requirements[0].status) == ("skills#1", "partial")
    assert any("now partial" in n for n in notes)


def test_correct_or_entity_free_citation_is_untouched():
    for evidence, cited in [("Designed and evolved Java/Spring Boot microservices and REST APIs for the Offers team at MAS Global.",
                             "experience-jpmc-offers#2"),
                            ("Strong Java and Spring Boot skills.", "skills#1")]:
        fixed, notes = check("Java", cited, evidence=evidence)
        assert (fixed.requirements[0].source_id, fixed.requirements[0].status, notes) == (cited, "match", [])


def test_citation_moves_to_the_sibling_section_with_the_evidence():
    evidence = "Developed Java and Spring Boot microservices supporting real-time payment workflows."
    fixed, notes = check("Java and Spring Boot microservices", "experience-earlier#3", evidence=evidence)
    assert (fixed.requirements[0].source_id, fixed.requirements[0].status) == ("experience-earlier#2", "match")
    assert any("the section with the evidence" in n for n in notes)


def test_citation_stays_when_no_sibling_has_the_evidence():
    fixed, notes = check("GraphQL", "experience-earlier#3", status="partial", evidence="Built GraphQL federation gateways.")
    assert fixed.requirements[0].source_id == "experience-earlier#3"
    assert not any("citation moved" in n for n in notes)


def test_evidence_is_always_a_quote_from_the_cited_section():
    from app import CHUNKS_BY_ID
    fixed, _ = check("CI/CD and JUnit", "skills#5", evidence="His skills list Jenkins, CI/CD and JUnit.")
    row = fixed.requirements[0]
    assert row.status == "match" and "JUnit" in row.evidence and "Jenkins" not in row.evidence
    assert row.evidence in CHUNKS_BY_ID["skills#5"].text


def test_quote_is_the_sentence_about_the_requirement():
    fixed, _ = check("Datadog monitoring", "experience-jpmc-offers#6", evidence="Onboarded services to Datadog APM.")
    assert "Datadog" in fixed.requirements[0].evidence


def test_partial_row_citing_the_wrong_project_does_not_keep_the_claim():
    fixed, notes = check("LLM evaluation", "project-ask-nitin#8", status="partial",
                         evidence="Agentic Compass has two-layer evals; Ask Nitin has an evaluation suite with an LLM judge.")
    row = fixed.requirements[0]
    assert row.status == "partial" and "Agentic Compass" not in row.evidence and notes


def test_gap_evidence_is_fixed_except_for_authorization_and_location():
    from app import GAP_EVIDENCE
    assert check("Swift", "skills#4", status="gap", evidence="No Swift at Initech.")[0].requirements[0].evidence == GAP_EVIDENCE
    assert "H-1B" in check("US citizen", "looking-for#3", status="gap")[0].requirements[0].evidence


def test_every_quote_from_every_section_is_clean():
    """No quote may start or stop in the middle of a quotation, a bracket or an abbreviation."""
    import app
    checked = 0
    for chunk in app.CHUNKS:
        parts = app.sentences(chunk.text)
        assert parts, chunk.id
        for sentence in parts:
            # each sentence asked for by its own words, by its first word only (forces the long ones to be shortened), and by nothing
            for quote in (app.shorten(sentence, set(app.tokenize(sentence))), app.shorten(sentence, set()), app.source_quote(chunk.id)):
                checked += 1
                where = f"{chunk.id}: {quote}"
                assert quote.count('"') % 2 == 0, where
                assert all(quote.count(a) == quote.count(b) for a, b in ("()", "[]")), where
                assert quote.rstrip("…") in chunk.text, where
                command_or_contact = chunk.id.startswith("project-paymentops#") and quote.startswith("make ") or chunk.id == "profile#6"
                assert command_or_contact or (re.match(r'[A-Z0-9"]', quote) and re.search(r'[.!?…]["\')]?$', quote)), where
                assert not re.search(r"(?:\b[A-Z]\.){2,}$|\b(e\.g|i\.e|vs|etc)\.$", quote), where
    assert checked > 500


def test_quotes_that_used_to_break():
    import app
    assert app.source_quote("project-agentic-compass#1").startswith('Agentic Compass ("Understand. Route. Build. Prove.") is a human-supervised')
    assert app.source_quote("education#1").startswith("M.S. in Computer Science, The University of Texas at Arlington")
    assert app.sentences("He uses tools, e.g. Kafka. He works in the U.S. Army style (see No. 5). Done") == [
        "He uses tools, e.g. Kafka.", "He works in the U.S. Army style (see No. 5).", "Done"]
