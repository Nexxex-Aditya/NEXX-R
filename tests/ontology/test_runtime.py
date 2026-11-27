"""SemanticLayer browse/resolve (Phase 9)."""

from __future__ import annotations

from nexxr.ontology.models import Constraint, Evidence, Mapping, Term
from nexxr.ontology.runtime import SemanticLayer
from nexxr.ontology.store import SemanticStore


def _layer() -> SemanticLayer:
    store = SemanticStore(version="ontology_v1")
    store.terms["login"] = Term(id="login", name="login endpoint", kind="endpoint",
                                definition="authenticates a user session", aliases=("signin",),
                                evidence_refs=("e1",))
    store.terms["monthly_active"] = Term(id="monthly_active", name="monthly active users",
                                         kind="metric", definition="distinct users active per month")
    store.mappings["m1"] = Mapping(id="m1", term_id="login", target="POST /login", kind="http")
    store.constraints["c1"] = Constraint(id="c1", term_id="login", expression="must rate-limit", severity="block")
    store.evidence["e1"] = Evidence(id="e1", source="capture:42", snippet="200 OK set-cookie")
    return SemanticLayer(store)


def test_browse_needs_a_query() -> None:
    assert _layer().browse("").get("status") == "needs_query"


def test_browse_finds_relevant_term() -> None:
    result = _layer().browse("login", kind="term")
    assert result["status"] == "ok"
    assert result["items"][0]["id"] == "login"


def test_browse_matches_alias() -> None:
    result = _layer().browse("signin")
    assert any(item["id"] == "login" for item in result["items"])


def test_browse_contradiction_filter() -> None:
    # 'weekly' contradicts the 'monthly active users' concept -> filtered out
    result = _layer().browse("weekly active users")
    assert all(item["id"] != "monthly_active" for item in result["items"])


def test_browse_is_bounded() -> None:
    result = _layer().browse("endpoint", limit=100)
    assert len(result["items"]) <= 6


def test_resolve_grounds_a_mention() -> None:
    result = _layer().resolve(["login"])
    res = result["resolutions"][0]
    assert res["resolved"] is True
    assert res["mappings"][0]["target"] == "POST /login"
    assert res["constraints"][0]["expression"] == "must rate-limit"
    assert res["evidence"][0]["id"] == "e1"


def test_resolve_unknown_mention() -> None:
    result = _layer().resolve(["nonexistent-concept"])
    assert result["resolutions"][0]["resolved"] is False
