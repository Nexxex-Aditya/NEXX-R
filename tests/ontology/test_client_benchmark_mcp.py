"""OntologyClient (contract) + benchmark-driven evolution + MCP dispatch (Phase 9)."""

from __future__ import annotations

import json

from nexxr.benchmark import PROVENANCE, ScoredBenchmarkAdapter
from nexxr.contracts.ontology import OntologyClient
from nexxr.mcp import SemanticMCPServer
from nexxr.ontology import (
    EvolutionSession,
    InProcessOntologyClient,
    OntologyWorkspace,
    SemanticLayer,
    SemanticStore,
    Term,
)


def _workspace(tmp_path) -> OntologyWorkspace:
    ws = OntologyWorkspace(tmp_path)
    store = SemanticStore(version="ontology_v0")
    store.terms["login"] = Term(id="login", name="login endpoint", kind="endpoint",
                                definition="authenticates a session")
    ws.save_version(store)
    ws.set_active("ontology_v0")
    return ws


# ---------------------------------------------------------------- client
def test_client_satisfies_protocol(tmp_path) -> None:
    assert isinstance(InProcessOntologyClient(_workspace(tmp_path)), OntologyClient)


async def test_client_browse_resolve_active(tmp_path) -> None:
    client = InProcessOntologyClient(_workspace(tmp_path))
    assert await client.active_version() == "ontology_v0"
    browse = await client.browse_semantics("login")
    assert browse["items"][0]["id"] == "login"
    resolve = await client.resolve_semantics(["login"])
    assert resolve["resolutions"][0]["resolved"] is True


# ---------------------------------------------------------------- MCP
def test_mcp_dispatch(tmp_path) -> None:
    server = SemanticMCPServer(SemanticLayer(_workspace(tmp_path).load_active()))
    assert {t["name"] for t in server.dispatch("tools/list", {})["tools"]} == {"browse_semantics", "resolve_semantics"}
    call = server.dispatch("tools/call", {"name": "browse_semantics", "arguments": {"query": "login"}})
    payload = json.loads(call["content"][0]["text"])
    assert payload["items"][0]["id"] == "login"


def test_mcp_unknown_method_errors(tmp_path) -> None:
    server = SemanticMCPServer(SemanticLayer(_workspace(tmp_path).load_active()))
    resp = server.handle_message({"jsonrpc": "2.0", "id": 1, "method": "bogus", "params": {}})
    assert resp["error"]["code"] == -32601


# ------------------------------------------------- benchmark-gated evolution
def test_benchmark_drives_a_gated_accept(tmp_path) -> None:
    ws = _workspace(tmp_path)
    # a candidate version that the benchmark will score higher
    cand = SemanticStore(version="cand")
    cand.terms["login"] = Term(id="login", name="login endpoint", definition="authenticates and rate-limits")
    ws.save_version(cand)

    # held-out benchmark: the candidate passes more cases than the parent
    def score(version: str, case: str) -> float:
        good = {"ontology_v0": 12, "cand": 18}.get(version, 0)
        return 1.0 if int(case) < good else 0.0

    adapter = ScoredBenchmarkAdapter(score, cases=[str(i) for i in range(20)])
    gate_input = adapter.gate_input("ontology_v0", "cand")
    assert gate_input["provenance"] == PROVENANCE

    session = EvolutionSession(ws, parent="ontology_v0")
    session.begin_round("cand")
    session.record_evaluation(gate_input)
    assert session.accept() == "ontology_v1"
    assert ws.active_version() == "ontology_v1"


def test_benchmark_rejects_a_regression(tmp_path) -> None:
    ws = _workspace(tmp_path)
    cand = SemanticStore(version="cand")
    cand.terms["login"] = Term(id="login", name="worse")
    ws.save_version(cand)

    def score(version: str, case: str) -> float:
        good = {"ontology_v0": 18, "cand": 10}.get(version, 0)  # candidate is worse
        return 1.0 if int(case) < good else 0.0

    adapter = ScoredBenchmarkAdapter(score, cases=[str(i) for i in range(20)])
    gate_input = adapter.gate_input("ontology_v0", "cand")
    assert gate_input["unacceptable_regressions"] is True  # benchmark flags it
