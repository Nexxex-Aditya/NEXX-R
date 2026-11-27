"""Defensive mapping: findings → recognized standards (OWASP / OWASP-LLM / NIST AI RMF /
CWE) + remediation. See docs/08-PLATFORM-AND-SANDBOX.md."""

from __future__ import annotations

from .standards import Mapping, StandardRef, map_finding, refs_as_dicts

__all__ = ["map_finding", "refs_as_dicts", "Mapping", "StandardRef"]
