"""Privacy: PRIVATE_TERMS (from the git-ignored .env) never reach an answer, knowledge/ or the site.
These tests use made-up terms; the real names are never written into tracked files."""

import json
import re
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import app
import knowledge
import ops
import privacy
import tools


def with_terms(monkeypatch, *terms):
    monkeypatch.setattr(app, "PRIVATE_RE", privacy.pattern(list(terms)))
    monkeypatch.setattr(app, "PRIVATE_HOLD", max(map(len, terms)) + 8)


def test_detects_terms_case_insensitively_on_word_boundaries(monkeypatch):
    with_terms(monkeypatch, "Acme Widgets", "Gotham")
    assert app.private_term_in("Earlier he worked at ACME widgets in Gotham.") == "ACME widgets"
    assert app.private_term_in("He worked in Gotham City.") == "Gotham"
    assert app.private_term_in("Gothamite is not a match, nor is Acme or a widget.") is None


def test_no_terms_means_checks_are_skipped(monkeypatch):
    monkeypatch.setattr(app, "PRIVATE_RE", None)
    assert app.private_term_in("anything at all") is None


def test_startup_check_flags_knowledge_and_site(monkeypatch):
    with_terms(monkeypatch, "Senior Software Engineer")  # a phrase that is in knowledge/ and on the site
    leaks = app._private_leaks()
    assert any(l.startswith("profile#") for l in leaks) and "portfolio/index.html" in leaks


def test_current_knowledge_and_site_pass_with_the_configured_terms():
    assert app._private_leaks() == [] if app.PRIVATE_RE else True


def test_no_role_dates_in_knowledge():
    # Only education dates and 2026 project dates may remain; no role start/end dates.
    years = {int(y) for c in knowledge.CHUNKS for y in re.findall(r"\b(20\d\d)\b", c.text)
             if not c.id.startswith("education#")}
    assert years <= {2026}


def test_contact_tool_has_phone_for_the_button_but_not_for_the_model():
    out = tools.contact_nitin()
    assert out.event["contact"]["phone"].startswith("+1")
    assert not knowledge.PHONE_LIKE.search(out.content) and ".pdf" not in out.content
    assert "available on request" in out.content


def test_fit_endpoint_redacts_private_terms_before_return_and_cache(monkeypatch, tmp_path):
    with_terms(monkeypatch, "Acme Widgets", "Gotham")
    monkeypatch.setattr(app, "model_configured", lambda: True)
    monkeypatch.setattr(ops, "LOG_PATH", tmp_path / "requests.jsonl")
    monkeypatch.setattr(ops, "_spend", {"day": None, "size": -1, "public": 0.0, "eval": 0.0})
    monkeypatch.setattr(ops, "rate_limiter", ops.RateLimiter(ops.RATE_LIMITS_PER_HOUR))
    monkeypatch.setattr(ops, "answer_cache", ops.AnswerCache())

    calls = 0

    async def fake_structured_model(model, system, user, schema):
        nonlocal calls
        calls += 1
        report = app.FitReport(
            role_title="Senior Java Engineer at Acme Widgets",
            overall_fit="good",
            summary="Built backend platforms at Acme Widgets in Gotham, alongside strong Java skills.",
            requirements=[
                app.FitRequirement(
                    requirement="Java and Spring Boot",
                    status="match",
                    evidence="Hands-on Java and Spring Boot microservices experience.",
                    source_id="skills#1",
                ),
                app.FitRequirement(
                    requirement="Background like Acme Widgets",
                    status="match",
                    evidence="Built payment workflows at Acme Widgets in Gotham.",
                    source_id="experience-earlier#2",
                ),
            ],
        )
        usage = {"model": "claude-sonnet-5-5", "input": 100, "output": 50, "cache_write": 0, "cache_read": 0}
        return report, usage

    monkeypatch.setattr(app, "structured_model", fake_structured_model)
    client = TestClient(app.app)
    jd = "Senior Java Engineer with 5+ years of Spring Boot microservices and payment systems experience."

    first = client.post("/api/fit", json={"job_description": jd})
    second = client.post("/api/fit", json={"job_description": jd})
    assert first.status_code == 200 and second.status_code == 200
    assert calls == 1  # second request was served from ops.answer_cache

    for data in (first.json(), second.json()):
        assert {"role_title", "overall_fit", "summary", "requirements", "sources", "checks"} <= data.keys()
        assert data["requirements"][0]["source_id"] == "skills#1"
        assert "skills#1" in data["sources"]
        for req in data["requirements"]:
            assert app.private_term_in(req["requirement"]) is None
            assert app.private_term_in(req["evidence"]) is None
        assert app.private_term_in(data["role_title"]) is None
        assert app.private_term_in(data["summary"]) is None
        assert all(app.private_term_in(c) is None for c in data["checks"])


@pytest.mark.parametrize("disguised", ["Acme  Widgets", "Acme-Widgets", "AcmeWidgets", "_Acme_Widgets_", "\u00c1cme Widgets",
                                       "Ac\u200bme Widgets", "\uff21cme Widgets", "Acme\nWidgets", "Acme Widgets's"])
def test_disguised_spellings_are_caught(monkeypatch, disguised):
    with_terms(monkeypatch, "Acme Widgets")
    assert app.private_term_in(f"He worked at {disguised}.")


def company_report(company: str) -> app.FitReport:
    """What a model could plausibly return, with the company in every text field and every status."""
    row = lambda requirement, status, evidence, source_id: app.FitRequirement(
        requirement=requirement, status=status, evidence=evidence, source_id=source_id)
    return app.FitReport(role_title=f"Senior Engineer, {company}", overall_fit="strong", summary=f"He is ready for {company}.", requirements=[
        row(f"Experience at {company}", "gap", f"No {company} experience is shown.", ""),
        row(f"{company} security clearance", "gap", f"{company} is not mentioned.", "skills#1"),
        row(f"On-site at {company}", "gap", f"He is not near {company}.", "looking-for#4"),
        row(f"Java services like {company}'s", "match", f"He built Java services at {company}.", "skills#1"),
        row(f"Payments at {company} scale", "partial", f"Payment workflows for {company}.", "experience-earlier#2"),
        row(f"{company} platform on AWS", "match", f"MAS Global work on AWS for {company}.", "skills#3"),
        row(f"5+ years at {company}", "match", f"9 years, some at {company}.", "profile#1"),
        row(f"Python at {company}", "match", f"Python for {company}.", "skills#7"),
        row(f"{company} tooling", "match", f"Used {company} tools.", f"{company}#1"),
    ])


def fit_output(company: str, jd: str | None = None) -> str:
    report, notes = app.check_fit_report(company_report(company), jd or f"{company} is hiring a senior engineer.")
    return json.dumps([report.model_dump(), notes], ensure_ascii=False)


@pytest.mark.parametrize("company", ["Acme", "Acme Widgets", "Acme-Widgets", "Java Widgets", "\u00c1cme Widgets"])
def test_fit_report_is_byte_identical_whether_or_not_the_company_is_listed(monkeypatch, company):
    """Non-interference: the private list must have no visible effect on a company the visitor named."""
    with_terms(monkeypatch, company)
    listed = fit_output(company)
    monkeypatch.setattr(app, "PRIVATE_RE", None)
    assert fit_output(company) == listed


@pytest.mark.parametrize("listed, unlisted", [("Acme", "Initech"), ("Acme Widgets", "Globex Partners"), ("Acme Widgets", "Initech")])
def test_fit_report_is_the_same_when_only_the_company_is_swapped(monkeypatch, listed, unlisted):
    with_terms(monkeypatch, listed)
    assert fit_output(listed).replace(listed, "COMPANY") == fit_output(unlisted).replace(unlisted, "COMPANY")


def test_fit_evidence_never_carries_a_company_name(monkeypatch):
    with_terms(monkeypatch, "Acme Widgets")
    report, _ = app.check_fit_report(company_report("Acme Widgets"), "Acme Widgets is hiring.")
    assert not any(app.private_term_in(r.evidence) for r in report.requirements)


def test_fit_endpoint_gives_the_same_answer_for_listed_and_unlisted(monkeypatch, tmp_path):
    """The same swap through the real endpoint, including sources and the cached second response."""
    with_terms(monkeypatch, "Acme Widgets")
    monkeypatch.setattr(app, "model_configured", lambda: True)
    monkeypatch.setattr(ops, "LOG_PATH", tmp_path / "requests.jsonl")
    monkeypatch.setattr(ops, "_spend", {"day": None, "size": -1, "public": 0.0, "eval": 0.0})
    monkeypatch.setattr(ops, "rate_limiter", ops.RateLimiter(ops.RATE_LIMITS_PER_HOUR))
    monkeypatch.setattr(ops, "answer_cache", ops.AnswerCache())
    bodies = []
    for company in ("Acme Widgets", "Globex Partners"):
        async def fake(*args, _company=company):
            return company_report(_company), {"model": "claude-sonnet-5-5", "input": 1, "output": 1, "cache_write": 0, "cache_read": 0}
        monkeypatch.setattr(app, "structured_model", fake)
        for _ in range(2):
            r = TestClient(app.app).post("/api/fit", json={"job_description": f"{company} is hiring a senior Java engineer for its payments team."})
            assert r.status_code == 200
            bodies.append(r.text.replace(company, "COMPANY"))
    assert len(set(bodies)) == 1


def test_fit_names_the_visitor_did_not_supply_are_dropped(monkeypatch):
    with_terms(monkeypatch, "Acme Widgets")
    assert not app.private_term_in(fit_output("Acme Widgets", jd="A job description that names no company."))


def chat_events(monkeypatch, tmp_path, *answers, question="Where did he work?"):
    monkeypatch.setattr(app, "model_configured", lambda: True)
    monkeypatch.setattr(ops, "LOG_PATH", tmp_path / "requests.jsonl")
    monkeypatch.setattr(ops, "_spend", {"day": None, "size": -1, "public": 0.0, "eval": 0.0})
    monkeypatch.setattr(ops, "rate_limiter", ops.RateLimiter(ops.RATE_LIMITS_PER_HOUR))
    monkeypatch.setattr(ops, "answer_cache", ops.AnswerCache())
    calls = iter(answers)

    async def fake_stream(*args, **kwargs):
        for piece in re.findall(r"\S+\s*|\s+", next(calls)):
            yield "text", piece
        yield "turn", SimpleNamespace(usage={"model": "claude-haiku-5-5", "input": 1, "output": 1, "cache_write": 0, "cache_read": 0},
                                      stop_reason="end_turn", tool_calls=[], assistant_message={})

    monkeypatch.setattr(app, "stream_model", fake_stream)
    client = TestClient(app.app)
    bodies = [client.post("/api/chat", json={"message": question}).text for _ in range(2)]  # the second comes from the cache
    assert bodies[0] == bodies[1]
    return [json.loads(line[6:]) for line in bodies[0].splitlines() if line.startswith("data: ")]


def shown(events):
    text = ""
    for e in events:
        text = e["text"] if e["type"] == "reset" else text + e["text"] if e["type"] == "delta" else text
    return text


def test_chat_never_sends_a_private_name_even_before_the_retry(monkeypatch, tmp_path):
    with_terms(monkeypatch, "Acme Widgets")
    events = chat_events(monkeypatch, tmp_path, "Earlier in his career he worked at Acme Widgets as an engineer.", "Ask him by email.")
    wire = "".join(e.get("text", "") for e in events if e["type"] in ("delta", "reset"))
    assert not app.private_term_in(wire) and shown(events) == "Ask him by email."


def test_chat_falls_back_when_the_retry_leaks_too(monkeypatch, tmp_path):
    with_terms(monkeypatch, "Acme Widgets")
    events = chat_events(monkeypatch, tmp_path, "He was at Acme Widgets.", "Yes, Acme Widgets.")
    assert not app.private_term_in(json.dumps(events)) and shown(events) == app.PRIVACY_FALLBACK


def test_chat_sends_a_clean_answer_completely(monkeypatch, tmp_path):
    with_terms(monkeypatch, "Acme Widgets")
    answer = "He builds Java services for the Offers team and works with Kafka."
    events = chat_events(monkeypatch, tmp_path, answer)
    assert shown(events) == answer and not any(e["type"] == "reset" for e in events)
    assert sum(e["type"] == "delta" for e in events) > 3  # still streamed, not sent in one piece
