"""Versioned, typed semantic knowledge layer with an evolution gate.
See docs/04-KNOWLEDGE-LAYER.md."""

from __future__ import annotations

from .client import InProcessOntologyClient
from .evaluation import EvaluationGate, wilson_bounds
from .models import Constraint, Evidence, Mapping, Relation, Term
from .runtime import SemanticLayer
from .session import EvolutionError, EvolutionSession
from .store import OntologyWorkspace, SemanticStore

__all__ = [
    "Term", "Mapping", "Relation", "Constraint", "Evidence",
    "OntologyWorkspace", "SemanticStore", "SemanticLayer",
    "EvaluationGate", "wilson_bounds", "EvolutionSession", "EvolutionError",
    "InProcessOntologyClient",
]
