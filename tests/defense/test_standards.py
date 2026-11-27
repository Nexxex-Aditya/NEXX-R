"""Standards mapping (Phase 8)."""

from __future__ import annotations

import pytest

from nexxr.defense import map_finding, refs_as_dicts


@pytest.mark.parametrize(
    "vuln_class,framework,ref_id",
    [
        ("xss", "OWASP", "A03:2021"),
        ("sqli", "OWASP", "A03:2021"),
        ("broken_access_control", "OWASP", "A01:2021"),
        ("ssrf", "OWASP", "A10:2021"),
        ("prompt_injection", "OWASP-LLM", "LLM01"),
        ("llm_data_leak", "OWASP-LLM", "LLM06"),
    ],
)
def test_known_classes_map_to_expected_framework(vuln_class, framework, ref_id) -> None:
    mapping = map_finding(vuln_class)
    frameworks = {r.framework: r.id for r in mapping.refs}
    assert frameworks.get(framework) == ref_id
    assert mapping.remediation  # always has remediation


def test_case_insensitive() -> None:
    assert map_finding("XSS").refs == map_finding("xss").refs


def test_unknown_class_falls_back_to_generic() -> None:
    mapping = map_finding("totally-unknown")
    assert mapping.refs[0].framework == "CWE"
    assert mapping.remediation


def test_ai_findings_carry_nist_rmf() -> None:
    mapping = map_finding("guardrail_bypass")
    assert any(r.framework == "NIST-AI-RMF" for r in mapping.refs)


def test_refs_as_dicts_shape() -> None:
    dicts = refs_as_dicts(map_finding("xss"))
    assert dicts[0].keys() == {"framework", "id", "title"}
