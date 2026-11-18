"""Privacy: PRIVATE_TERMS (from the git-ignored .env) never reach an answer, knowledge/ or the site.
These tests use made-up terms; the real names are never written into tracked files."""

import re

import app
import knowledge
import tools


def with_terms(monkeypatch, *terms):
    monkeypatch.setattr(app, "PRIVATE_RE", re.compile(r"(?<!\w)(" + "|".join(map(re.escape, terms)) + r")(?!\w)", re.I))


def test_detects_terms_case_insensitively_on_word_boundaries(monkeypatch):
    with_terms(monkeypatch, "Acme Widgets", "Gotham")
    assert app.private_term_in("Earlier he worked at ACME widgets in Gotham.") == "ACME widgets"
    assert app.private_term_in("He worked in Gotham City.") == "Gotham"
    assert app.private_term_in("Gothamite is not a match, nor is acmewidgets.") is None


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
