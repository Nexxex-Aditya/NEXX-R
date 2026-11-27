"""Versioned ontology store: save/load, active pointer, publish/rollback (Phase 9)."""

from __future__ import annotations

import pytest

from nexxr.ontology.models import Term
from nexxr.ontology.store import OntologyWorkspace, SemanticStore


def _store(version: str, term_name: str) -> SemanticStore:
    store = SemanticStore(version=version)
    store.terms["t1"] = Term(id="t1", name=term_name, kind="endpoint", definition="the login endpoint")
    return store


def test_save_and_load_round_trip(tmp_path) -> None:
    ws = OntologyWorkspace(tmp_path)
    ws.save_version(_store("ontology_v0", "login"))
    loaded = ws.load_version("ontology_v0")
    assert loaded.terms["t1"].name == "login"
    assert loaded.counts()["terms"] == 1


def test_active_pointer(tmp_path) -> None:
    ws = OntologyWorkspace(tmp_path)
    ws.save_version(_store("ontology_v0", "login"))
    assert ws.active_version() == ""
    ws.set_active("ontology_v0")
    assert ws.active_version() == "ontology_v0"
    assert ws.load_active().terms["t1"].name == "login"


def test_set_active_rejects_unknown_version(tmp_path) -> None:
    with pytest.raises(KeyError):
        OntologyWorkspace(tmp_path).set_active("ontology_v9")


def test_next_version_increments(tmp_path) -> None:
    ws = OntologyWorkspace(tmp_path)
    assert ws.next_version() == "ontology_v1"
    ws.save_version(_store("ontology_v0", "a"))
    ws.save_version(_store("ontology_v1", "b"))
    assert ws.next_version() == "ontology_v2"


def test_publish_copies_candidate_and_activates(tmp_path) -> None:
    ws = OntologyWorkspace(tmp_path)
    ws.save_version(_store("ontology_v0", "login"))
    ws.set_active("ontology_v0")
    ws.save_version(_store("candidate_x", "login-improved"))

    published = ws.publish("candidate_x", "ontology_v1")
    assert published == "ontology_v1"
    assert ws.active_version() == "ontology_v1"
    assert ws.load_active().terms["t1"].name == "login-improved"
    # rollback is just re-pointing the active version
    ws.set_active("ontology_v0")
    assert ws.load_active().terms["t1"].name == "login"


def test_publish_refuses_existing_target(tmp_path) -> None:
    ws = OntologyWorkspace(tmp_path)
    ws.save_version(_store("ontology_v0", "a"))
    ws.save_version(_store("cand", "b"))
    with pytest.raises(ValueError):
        ws.publish("cand", "ontology_v0")
