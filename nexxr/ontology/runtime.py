"""The query-time view of a semantic version: browse and resolve.

`browse` discovers concepts relevant to a specific query (token overlap + phrase match,
with a small contradiction filter); it refuses to dump the whole catalog. `resolve`
turns named mentions into grounded mappings plus their linked constraints and evidence.
Deliberately dependency-free and deterministic — no embeddings in v1.
"""

from __future__ import annotations

import re
from typing import Any

from .store import SemanticStore

_STOPWORDS = {"the", "a", "an", "of", "to", "in", "and", "or", "for", "with", "on", "is", "are", "be", "by"}
_CONTRADICTIONS = (
    ("monthly", "weekly"), ("weekly", "monthly"),
    ("male", "female"), ("female", "male"),
    ("before", "after"), ("after", "before"),
)
_MAX_ITEMS = 6
_KINDS = ("term", "mapping", "relation", "constraint", "all")


def _tokens(text: str) -> set[str]:
    out: set[str] = set()
    for token in re.findall(r"\w+", str(text).lower().replace("_", " ")):
        if len(token) <= 1 or token in _STOPWORDS:
            continue
        if len(token) > 4 and token.endswith("ies"):
            token = token[:-3] + "y"
        elif len(token) > 3 and token.endswith("s") and not token.endswith(("ss", "us", "is")):
            token = token[:-1]
        out.add(token)
    return out


def _contradicts(query_tokens: set[str], concept_tokens: set[str]) -> bool:
    return any(a in query_tokens and b in concept_tokens for a, b in _CONTRADICTIONS)


def _is_active(item: Any) -> bool:
    return getattr(item, "lifecycle_state", "active") == "active"


def _search_text(item: Any, kind: str) -> str:
    if kind == "term":
        return " ".join([item.name, " ".join(item.aliases), item.definition, item.kind, item.scope])
    if kind == "mapping":
        return " ".join([item.term_id, item.target, item.kind])
    if kind == "relation":
        return " ".join([item.source_term, item.target_term, item.kind])
    if kind == "constraint":
        return " ".join([item.term_id, item.expression, item.severity])
    return ""


def _view(item: Any, kind: str) -> dict[str, Any]:
    if kind == "term":
        return {"id": item.id, "kind": "term", "name": item.name, "summary": item.definition}
    if kind == "mapping":
        return {"id": item.id, "kind": "mapping", "name": item.target, "summary": f"maps term {item.term_id}"}
    if kind == "relation":
        return {"id": item.id, "kind": "relation", "name": item.kind,
                "summary": f"{item.source_term} -> {item.target_term}"}
    return {"id": item.id, "kind": "constraint", "name": item.term_id, "summary": item.expression}


class SemanticLayer:
    def __init__(self, store: SemanticStore) -> None:
        self.store = store

    @property
    def version(self) -> str:
        return self.store.version

    def _items(self, kind: str) -> list[tuple[Any, str]]:
        families = ("term", "mapping", "relation", "constraint") if kind == "all" else (kind,)
        plural = {"term": "terms", "mapping": "mappings", "relation": "relations", "constraint": "constraints"}
        items: list[tuple[Any, str]] = []
        for k in families:
            for item in self.store.family(plural[k]).values():
                if _is_active(item):
                    items.append((item, k))
        return items

    def browse(self, query: str, kind: str = "term", limit: int = _MAX_ITEMS) -> dict[str, Any]:
        kind = kind if kind in _KINDS else "term"
        limit = max(1, min(int(limit or _MAX_ITEMS), _MAX_ITEMS))
        catalog = self._items(kind)
        if not str(query or "").strip():
            return {"status": "needs_query", "items": [], "catalog_total": len(catalog),
                    "version": self.version, "note": "Provide a specific query; full enumeration is disabled."}

        query_tokens = _tokens(query)
        q_lower = query.lower()
        ranked: list[tuple[int, dict]] = []
        for item, k in catalog:
            text = _search_text(item, k)
            concept_tokens = _tokens(text)
            if _contradicts(query_tokens, concept_tokens):
                continue
            overlap = query_tokens & concept_tokens
            phrase = q_lower in text.lower()
            if not overlap and not phrase:
                continue
            score = (2 if phrase else 0) + len(overlap)
            view = _view(item, k)
            view["match"] = {"phrase": phrase, "overlap": sorted(overlap)}
            ranked.append((score, view))
        ranked.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
        return {"status": "ok", "items": [v for _s, v in ranked[:limit]],
                "matched_total": len(ranked), "catalog_total": len(catalog), "version": self.version}

    def _match_term(self, mention: str):
        tokens = _tokens(mention)
        low = mention.lower().strip()
        best = None
        best_score = 0
        for term in self.store.terms.values():
            if not _is_active(term):
                continue
            names = [term.name.lower(), *[a.lower() for a in term.aliases]]
            if low in names:
                return term
            overlap = tokens & _tokens(_search_text(term, "term"))
            if len(overlap) > best_score:
                best, best_score = term, len(overlap)
        return best if best_score > 0 else None

    def resolve(self, mentions: list[str], context: str = "") -> dict[str, Any]:
        resolutions = []
        for mention in list(mentions or [])[:5]:
            term = self._match_term(mention)
            if term is None:
                resolutions.append({"mention": mention, "resolved": False})
                continue
            mappings = [m.to_dict() for m in self.store.mappings.values()
                        if m.term_id == term.id and _is_active(m)]
            constraints = [c.to_dict() for c in self.store.constraints.values()
                           if c.term_id == term.id and _is_active(c)]
            evidence = [self.store.evidence[e].to_dict() for e in term.evidence_refs
                        if e in self.store.evidence]
            resolutions.append({"mention": mention, "resolved": True, "term": term.to_dict(),
                                "mappings": mappings, "constraints": constraints, "evidence": evidence})
        return {"version": self.version, "resolutions": resolutions}
