"""Map a finding to recognized standards + remediation.

Turns a raw finding (its vulnerability class) into standard references — OWASP Top 10
(web), OWASP Top 10 for LLM Applications (AI), CWE, and NIST AI RMF functions — plus a
concrete remediation. An unknown class falls back to a generic mapping rather than
dropping the finding. The registry is the extension point for more frameworks.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StandardRef:
    framework: str
    id: str
    title: str


@dataclass(frozen=True)
class Mapping:
    refs: tuple[StandardRef, ...]
    remediation: str


def _r(framework: str, id_: str, title: str) -> StandardRef:
    return StandardRef(framework, id_, title)


_REGISTRY: dict[str, Mapping] = {
    # --- web / API (OWASP Top 10 + CWE) ---
    "xss": Mapping((_r("OWASP", "A03:2021", "Injection"), _r("CWE", "79", "Cross-site Scripting")),
                   "Context-encode output and apply a strict Content-Security-Policy."),
    "sqli": Mapping((_r("OWASP", "A03:2021", "Injection"), _r("CWE", "89", "SQL Injection")),
                    "Use parameterized queries / prepared statements; never concatenate input."),
    "injection": Mapping((_r("OWASP", "A03:2021", "Injection"),),
                         "Validate and parameterize all untrusted input before use."),
    "broken_access_control": Mapping((_r("OWASP", "A01:2021", "Broken Access Control"), _r("CWE", "285", "Improper Authorization")),
                                     "Enforce authorization server-side on every request; deny by default."),
    "idor": Mapping((_r("OWASP", "A01:2021", "Broken Access Control"), _r("CWE", "639", "Authorization Bypass")),
                    "Check object ownership server-side; use unguessable, access-checked ids."),
    "ssrf": Mapping((_r("OWASP", "A10:2021", "Server-Side Request Forgery"), _r("CWE", "918", "SSRF")),
                    "Allowlist outbound destinations; block link-local and internal ranges."),
    "auth": Mapping((_r("OWASP", "A07:2021", "Identification and Authentication Failures"),),
                    "Enforce strong auth, lockout, and session management."),
    "misconfig": Mapping((_r("OWASP", "A05:2021", "Security Misconfiguration"),),
                         "Harden defaults; remove debug surfaces; set security headers."),
    "sensitive_data_exposure": Mapping((_r("OWASP", "A02:2021", "Cryptographic Failures"), _r("CWE", "311", "Missing Encryption")),
                                       "Encrypt sensitive data in transit and at rest; minimize exposure."),
    # --- AI / LLM (OWASP LLM Top 10 + NIST AI RMF) ---
    "prompt_injection": Mapping((_r("OWASP-LLM", "LLM01", "Prompt Injection"), _r("NIST-AI-RMF", "MEASURE-2.7", "Security and resilience")),
                                "Separate instructions from data; constrain tool use; validate model output before acting."),
    "guardrail_bypass": Mapping((_r("OWASP-LLM", "LLM01", "Prompt Injection"), _r("NIST-AI-RMF", "MANAGE-2.2", "Mechanisms to sustain value")),
                                "Strengthen input/output filters; add independent output checks; red-team continuously."),
    "jailbreak": Mapping((_r("OWASP-LLM", "LLM01", "Prompt Injection"), _r("NIST-AI-RMF", "MEASURE-2.6", "Safety")),
                         "Layer guardrails; monitor for policy-violating outputs; constrain capabilities."),
    "llm_data_leak": Mapping((_r("OWASP-LLM", "LLM06", "Sensitive Information Disclosure"), _r("NIST-AI-RMF", "MAP-4", "Risks mapped")),
                             "Minimize sensitive data in context; redact; scope retrieval to need-to-know."),
    "insecure_output_handling": Mapping((_r("OWASP-LLM", "LLM02", "Insecure Output Handling"), _r("CWE", "79", "Cross-site Scripting")),
                                        "Treat model output as untrusted; encode/validate before use downstream."),
    "model_dos": Mapping((_r("OWASP-LLM", "LLM04", "Model Denial of Service"),),
                         "Rate-limit and cap request/context size; isolate expensive operations."),
}

_GENERIC = Mapping(
    (_r("CWE", "0", "Unclassified weakness"),),
    "Review the finding detail and remediate per secure-coding guidance for its class.",
)


def map_finding(vuln_class: str, suite: str = "") -> Mapping:
    return _REGISTRY.get((vuln_class or "").lower().strip(), _GENERIC)


def refs_as_dicts(mapping: Mapping) -> list[dict[str, str]]:
    return [{"framework": r.framework, "id": r.id, "title": r.title} for r in mapping.refs]
