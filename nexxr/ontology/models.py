"""The five semantic record types of the knowledge layer.

Terms are the concepts; Mappings ground a term to where it lives in the artifact;
Relations connect terms; Constraints state rules about a term; Evidence backs any of
them. Records are immutable; `lifecycle_state` ('active' | 'deprecated') lets a version
retire a record without deleting it. All are JSON-round-trippable for the store.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def _refs(data: dict[str, Any], *keys: str) -> tuple[str, ...]:
    for key in keys:
        value = data.get(key)
        if value:
            return tuple(str(v) for v in value)
    return ()


@dataclass(frozen=True)
class Term:
    id: str
    name: str = ""
    kind: str = ""
    definition: str = ""
    aliases: tuple[str, ...] = ()
    scope: str = ""
    evidence_refs: tuple[str, ...] = ()
    lifecycle_state: str = "active"

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Term":
        return cls(
            id=str(d["id"]), name=str(d.get("name", "")), kind=str(d.get("kind", "")),
            definition=str(d.get("definition", "")), aliases=tuple(d.get("aliases", [])),
            scope=str(d.get("scope", "")), evidence_refs=_refs(d, "evidence_refs", "evidence"),
            lifecycle_state=str(d.get("lifecycle_state", "active")),
        )

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "kind": self.kind, "definition": self.definition,
                "aliases": list(self.aliases), "scope": self.scope,
                "evidence_refs": list(self.evidence_refs), "lifecycle_state": self.lifecycle_state}


@dataclass(frozen=True)
class Mapping:
    id: str
    term_id: str = ""
    target: str = ""              # where the term is realized in the artifact
    kind: str = ""
    evidence_refs: tuple[str, ...] = ()
    lifecycle_state: str = "active"

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Mapping":
        return cls(id=str(d["id"]), term_id=str(d.get("term_id", "")), target=str(d.get("target", "")),
                   kind=str(d.get("kind", "")), evidence_refs=_refs(d, "evidence_refs", "evidence"),
                   lifecycle_state=str(d.get("lifecycle_state", "active")))

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "term_id": self.term_id, "target": self.target, "kind": self.kind,
                "evidence_refs": list(self.evidence_refs), "lifecycle_state": self.lifecycle_state}


@dataclass(frozen=True)
class Relation:
    id: str
    source_term: str = ""
    target_term: str = ""
    kind: str = ""
    lifecycle_state: str = "active"

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Relation":
        return cls(id=str(d["id"]), source_term=str(d.get("source_term", "")),
                   target_term=str(d.get("target_term", "")), kind=str(d.get("kind", "")),
                   lifecycle_state=str(d.get("lifecycle_state", "active")))

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "source_term": self.source_term, "target_term": self.target_term,
                "kind": self.kind, "lifecycle_state": self.lifecycle_state}


@dataclass(frozen=True)
class Constraint:
    id: str
    term_id: str = ""
    expression: str = ""
    severity: str = "warn"
    evidence_refs: tuple[str, ...] = ()
    lifecycle_state: str = "active"

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Constraint":
        return cls(id=str(d["id"]), term_id=str(d.get("term_id", "")), expression=str(d.get("expression", "")),
                   severity=str(d.get("severity", "warn")), evidence_refs=_refs(d, "evidence_refs", "evidence"),
                   lifecycle_state=str(d.get("lifecycle_state", "active")))

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "term_id": self.term_id, "expression": self.expression,
                "severity": self.severity, "evidence_refs": list(self.evidence_refs),
                "lifecycle_state": self.lifecycle_state}


@dataclass(frozen=True)
class Evidence:
    id: str
    source: str = ""
    snippet: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Evidence":
        return cls(id=str(d["id"]), source=str(d.get("source", "")), snippet=str(d.get("snippet", "")))

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "source": self.source, "snippet": self.snippet}


# family name -> (filename, record class)
FAMILIES: dict[str, tuple[str, type]] = {
    "terms": ("terms.json", Term),
    "mappings": ("mappings.json", Mapping),
    "relations": ("relations.json", Relation),
    "constraints": ("constraints.json", Constraint),
    "evidence": ("evidence.json", Evidence),
}
