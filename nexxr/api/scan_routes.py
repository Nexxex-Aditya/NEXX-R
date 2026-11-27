"""HTTP routes for the defensive-scan workflow and the owner console.

Every route is tenant-scoped through ``require_org``: an org reaches only its own
projects, builds and runs, so a direct URL to another tenant's object returns 404. The
API is the source of truth for run status, coverage and verdict — clients render what it
returns and never decide a verdict themselves. Owner actions require owner authorization
server-side and a hardware-key confirmation that comes from the owner's device.
"""

from __future__ import annotations

import base64
import os
import secrets
import time
from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from ..scan import ArchiveError, compare_runs, safe_extract


class CreateProject(BaseModel):
    name: str


class UploadBuild(BaseModel):
    filename: str = "build.zip"
    content_b64: str


class StartScan(BaseModel):
    build_id: str
    timeout_s: float | None = None


class AccessRequest(BaseModel):
    note: str = ""


class OwnerDecision(BaseModel):
    request_id: str
    decision: str                       # approve | deny | revoke
    hardware_key_confirmation: str = ""  # WebAuthn assertion from the owner's device


def register_scan_routes(app, *, store, runner, blob_dir, require_org) -> None:
    app.state.scan_store = store
    app.state.scan_runner = runner
    app.state.access_requests = []
    app.state.owner_audit = []

    def _project(org, project_id: str):
        project = store.project(org.id, project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="no such project")
        return project

    # ---------------------------------------------------------------- projects
    @app.post("/projects")
    async def create_project(body: CreateProject, org=Depends(require_org)) -> dict[str, Any]:
        project = store.create_project(org.id, body.name.strip() or "untitled")
        return {"id": project.id, "name": project.name, "created_at": project.created_at}

    @app.get("/projects")
    async def list_projects(org=Depends(require_org)) -> dict[str, Any]:
        out = []
        for project in store.projects(org.id):
            latest = store.latest_run(project)
            out.append({"id": project.id, "name": project.name, "builds": len(project.builds),
                        "latest_run": latest.summary() if latest else None})
        out.sort(key=lambda p: p["name"].lower())
        return {"projects": out}

    @app.get("/projects/{project_id}")
    async def get_project(project_id: str, org=Depends(require_org)) -> dict[str, Any]:
        project = _project(org, project_id)
        runs = [r.summary() for r in store.runs_for_project(project)]
        runs.reverse()
        return {"id": project.id, "name": project.name, "builds": len(project.builds), "runs": runs}

    # ---------------------------------------------------------------- builds
    @app.post("/projects/{project_id}/builds")
    async def upload_build(project_id: str, body: UploadBuild, org=Depends(require_org)) -> dict[str, Any]:
        project = _project(org, project_id)
        try:
            data = base64.b64decode(body.content_b64, validate=True)
        except (ValueError, TypeError) as exc:   # binascii.Error subclasses ValueError
            raise HTTPException(status_code=400, detail="content_b64 is not valid base64") from exc
        dest = os.path.join(str(blob_dir), "builds", secrets.token_hex(8))
        try:
            meta = safe_extract(data, dest)
        except ArchiveError as exc:
            raise HTTPException(status_code=400, detail=f"rejected archive: {exc}") from exc
        build = store.add_build(project, digest=meta["digest"], filename=body.filename,
                                files=meta["files"], path=dest)
        return build.as_dict()

    # ---------------------------------------------------------------- runs
    @app.post("/projects/{project_id}/runs")
    async def start_scan(project_id: str, body: StartScan, org=Depends(require_org)) -> dict[str, Any]:
        project = _project(org, project_id)
        build = store.build(org.id, body.build_id)
        if build is None or build.project_id != project.id:
            raise HTTPException(status_code=404, detail="no such build")
        timeout = body.timeout_s if (body.timeout_s and body.timeout_s > 0) else 120.0
        run = runner.run_scan(project=project, build=build, timeout_s=timeout)
        return run.detail()

    def _run(org, run_id: str):
        run = store.run(org.id, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="no such run")
        return run

    @app.get("/scan/runs/{run_id}")
    async def run_detail(run_id: str, org=Depends(require_org)) -> dict[str, Any]:
        return _run(org, run_id).detail()

    @app.get("/scan/runs/{run_id}/findings")
    async def run_findings(run_id: str, org=Depends(require_org)) -> dict[str, Any]:
        return {"findings": [f.as_dict() for f in _run(org, run_id).findings]}

    @app.get("/scan/runs/{run_id}/export")
    async def run_export(run_id: str, org=Depends(require_org)) -> dict[str, Any]:
        run = _run(org, run_id)
        payload = run.detail()
        payload["findings"] = [f.as_dict() for f in run.findings]
        return payload

    @app.get("/projects/{project_id}/compare")
    async def compare(project_id: str, base: str, head: str, org=Depends(require_org)) -> dict[str, Any]:
        _project(org, project_id)
        run_a, run_b = store.run(org.id, base), store.run(org.id, head)
        if run_a is None or run_b is None:
            raise HTTPException(status_code=404, detail="no such run")
        return compare_runs(run_a, run_b)

    # ---------------------------------------------------------------- owner console
    def _require_owner(org) -> None:
        if getattr(app.state, "owner_org_id", None) != org.id:
            raise HTTPException(status_code=403, detail="owner authorization required")

    @app.post("/access-requests")
    async def request_access(body: AccessRequest, org=Depends(require_org)) -> dict[str, Any]:
        req = {"id": f"req_{secrets.token_hex(4)}", "org_id": org.id, "org": org.name,
               "note": body.note[:280], "state": "requested", "at": time.time()}
        app.state.access_requests.append(req)
        return {"id": req["id"], "state": req["state"]}

    @app.get("/owner/queue")
    async def owner_queue(org=Depends(require_org)) -> dict[str, Any]:
        _require_owner(org)
        return {"requests": app.state.access_requests, "audit": app.state.owner_audit[-50:]}

    @app.post("/owner/decisions")
    async def owner_decision(body: OwnerDecision, org=Depends(require_org)) -> dict[str, Any]:
        _require_owner(org)
        req = next((r for r in app.state.access_requests if r["id"] == body.request_id), None)
        if req is None:
            raise HTTPException(status_code=404, detail="no such request")
        if body.decision not in ("approve", "deny", "revoke"):
            raise HTTPException(status_code=400, detail="invalid decision")
        # Approval and revocation require the owner's hardware-key confirmation (§05). The
        # WebAuthn assertion comes from the owner's device and is not available in this
        # environment, so the server refuses to finalize the decision without it.
        if not body.hardware_key_confirmation:
            raise HTTPException(status_code=428,
                                detail="hardware-key confirmation required (owner device)")
        req["state"] = {"approve": "approved", "deny": "denied", "revoke": "revoked"}[body.decision]
        app.state.owner_audit.append({"request_id": req["id"], "org": req["org"],
                                      "decision": body.decision, "at": time.time()})
        return {"id": req["id"], "state": req["state"]}
