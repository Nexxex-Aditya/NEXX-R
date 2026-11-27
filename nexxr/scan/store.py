"""In-memory, tenant-scoped store for projects, builds and runs.

Every read is keyed by org_id, so an org can only reach its own objects — a direct URL to
another tenant's project/build/run returns nothing (the API turns that into 404). The
durable Postgres store (spec §08) is owner-gated and not built here.
"""

from __future__ import annotations

import secrets
import time

from .model import Build, Project, ScanRun


class ScanStore:
    def __init__(self) -> None:
        self._projects: dict[str, Project] = {}
        self._builds: dict[str, Build] = {}
        self._runs: dict[str, ScanRun] = {}

    # -- projects --
    def create_project(self, org_id: str, name: str) -> Project:
        pid = f"prj_{secrets.token_hex(5)}"
        project = Project(id=pid, org_id=org_id, name=name, created_at=time.time())
        self._projects[pid] = project
        return project

    def project(self, org_id: str, project_id: str) -> Project | None:
        p = self._projects.get(project_id)
        return p if p is not None and p.org_id == org_id else None

    def projects(self, org_id: str) -> list[Project]:
        return [p for p in self._projects.values() if p.org_id == org_id]

    # -- builds --
    def add_build(self, project: Project, *, digest: str, filename: str, files: int, path: str) -> Build:
        bid = f"bld_{secrets.token_hex(5)}"
        build = Build(id=bid, project_id=project.id, org_id=project.org_id, digest=digest,
                      filename=filename, files=files, path=path, created_at=time.time())
        self._builds[bid] = build
        project.builds.append(bid)
        return build

    def build(self, org_id: str, build_id: str) -> Build | None:
        b = self._builds.get(build_id)
        return b if b is not None and b.org_id == org_id else None

    # -- runs --
    def add_run(self, run: ScanRun) -> ScanRun:
        self._runs[run.id] = run
        project = self._projects.get(run.project_id)
        if project is not None:
            project.runs.append(run.id)
        return run

    def run(self, org_id: str, run_id: str) -> ScanRun | None:
        r = self._runs.get(run_id)
        return r if r is not None and r.org_id == org_id else None

    def runs_for_project(self, project: Project) -> list[ScanRun]:
        return [self._runs[r] for r in project.runs if r in self._runs]

    def latest_run(self, project: Project) -> ScanRun | None:
        for run_id in reversed(project.runs):
            run = self._runs.get(run_id)
            if run is not None:
                return run
        return None
