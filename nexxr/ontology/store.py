"""Versioned ontology store.

A workspace holds immutable versions under ``versions/<v>/`` (one JSON file per record
family) and an ``active.json`` pointer. Publishing a candidate copies it to a new
official version and switches the pointer, so rollback is a pointer change and no version
is ever overwritten.
"""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from .models import FAMILIES

_OFFICIAL = re.compile(r"^ontology_v(\d+)$")


@dataclass
class SemanticStore:
    version: str
    terms: dict = field(default_factory=dict)
    mappings: dict = field(default_factory=dict)
    relations: dict = field(default_factory=dict)
    constraints: dict = field(default_factory=dict)
    evidence: dict = field(default_factory=dict)

    def family(self, name: str) -> dict:
        return getattr(self, name)

    def counts(self) -> dict[str, int]:
        return {name: len(getattr(self, name)) for name in FAMILIES}


class OntologyWorkspace:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    @property
    def _versions_dir(self) -> Path:
        return self.root / "versions"

    @property
    def _active_path(self) -> Path:
        return self.root / "active.json"

    def list_versions(self) -> list[str]:
        if not self._versions_dir.is_dir():
            return []
        return sorted(p.name for p in self._versions_dir.iterdir() if p.is_dir())

    def active_version(self) -> str:
        if not self._active_path.is_file():
            return ""
        return str(json.loads(self._active_path.read_text(encoding="utf-8")).get("active_version", ""))

    def set_active(self, version: str) -> None:
        if version not in self.list_versions():
            raise KeyError(f"no version {version}")
        self.root.mkdir(parents=True, exist_ok=True)
        self._active_path.write_text(json.dumps({"active_version": version}), encoding="utf-8")

    def save_version(self, store: SemanticStore) -> None:
        version_dir = self._versions_dir / store.version
        version_dir.mkdir(parents=True, exist_ok=True)
        for name, (filename, _cls) in FAMILIES.items():
            records = [record.to_dict() for record in store.family(name).values()]
            (version_dir / filename).write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")

    def load_version(self, version: str) -> SemanticStore:
        version_dir = self._versions_dir / version
        if not version_dir.is_dir():
            raise KeyError(f"no version {version}")
        store = SemanticStore(version=version)
        for name, (filename, cls) in FAMILIES.items():
            path = version_dir / filename
            if not path.is_file():
                continue
            records = json.loads(path.read_text(encoding="utf-8"))
            getattr(store, name).update({str(r["id"]): cls.from_dict(r) for r in records})
        return store

    def load_active(self) -> SemanticStore:
        version = self.active_version()
        if not version:
            raise KeyError("no active version")
        return self.load_version(version)

    def next_version(self) -> str:
        highest = 0
        for name in self.list_versions():
            match = _OFFICIAL.match(name)
            if match:
                highest = max(highest, int(match.group(1)))
        return f"ontology_v{highest + 1}"

    def publish(self, candidate_version: str, new_version: str | None = None) -> str:
        """Copy a candidate version to a new official version and activate it."""
        candidate_dir = self._versions_dir / candidate_version
        if not candidate_dir.is_dir():
            raise KeyError(f"no candidate version {candidate_version}")
        target = new_version or self.next_version()
        target_dir = self._versions_dir / target
        if target_dir.exists():
            raise ValueError(f"version {target} already exists")
        shutil.copytree(candidate_dir, target_dir)
        self.set_active(target)
        return target
