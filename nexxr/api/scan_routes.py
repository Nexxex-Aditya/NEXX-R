"""HTTP routes for the defensive-scan workflow and the owner console.

Every customer route is tenant-scoped through ``require_org`` and, on top of that, requires
the workspace's access to be *approved*: a requested, denied or revoked workspace gets 403
and cannot create projects, upload, scan, read runs or export. A direct URL to another
tenant's object returns 404. The API is the source of truth for run status, coverage and
verdict — clients render what it returns and never decide a verdict themselves.

Owner decisions are a two-step, hardware-key-confirmed flow (challenge, then confirm). With
no hardware-key verifier configured the server refuses every decision (503).

Archive extraction and scanning run in a worker thread so a scan never blocks the API's
event loop for other requests.
"""

from __future__ import annotations

import base64
import os
import secrets
from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from ..accounts.access import APPROVED, AccessError
from ..scan import ArchiveError, compare_runs, safe_extract


class CreateProject(BaseModel):
    name: str


class UploadBuild(BaseModel):
    filename: str = "build.zip"
    content_b64: str


class StartScan(BaseModel):
    build_id: str
    timeout_s: float | None = None


class AccessRequestBody(BaseModel):
    note: str = ""


class DecisionChallenge(BaseModel):
    org_id: str
    decision: str          # approve | deny | revoke


class DecisionConfirm(BaseModel):
    challenge: str
    assertion: str         # the owner's hardware-key (WebAuthn) assertion over the challenge


def _refuse(exc: AccessError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=exc.detail)


def register_scan_routes(app, *, store, runner, blob_dir, require_org, access) -> None:
    app.state.scan_store = store
    app.state.scan_runner = runner

    async def approved_org(org=Depends(require_org)):
        state = access.state(org.id)
        if state != APPROVED:
            raise HTTPException(status_code=403, detail=f"workspace access is {state or 'not requested'}")
        return org

    def _project(org, project_id: str):
        project = store.project(org.id, project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="no such project")
        return project

    # ---------------------------------------------------------------- projects
    @app.post("/projects")
    async def create_project(body: CreateProject, org=Depends(approved_org)) -> dict[str, Any]:
        project = store.create_project(org.id, body.name.strip() or "untitled")
        return {"id": project.id, "name": project.name, "created_at": project.created_at}

    @app.get("/projects")
    async def list_projects(org=Depends(approved_org)) -> dict[str, Any]:
        out = []
        for project in store.projects(org.id):
            latest = store.latest_run(project)
            out.append({"id": project.id, "name": project.name, "builds": len(project.builds),
                        "latest_run": latest.summary() if latest else None})
        out.sort(key=lambda p: p["name"].lower())
        return {"projects": out}

    @app.get("/projects/{project_id}")
    async def get_project(project_id: str, org=Depends(approved_org)) -> dict[str, Any]:
        project = _project(org, project_id)
        runs = [r.summary() for r in store.runs_for_project(project)]
        runs.reverse()
        return {"id": project.id, "name": project.name, "builds": len(project.builds), "runs": runs}

    # ---------------------------------------------------------------- builds
    @app.post("/projects/{project_id}/builds")
    async def upload_build(project_id: str, body: UploadBuild, org=Depends(approved_org)) -> dict[str, Any]:
        project = _project(org, project_id)
        try:
            data = base64.b64decode(body.content_b64, validate=True)
        except (ValueError, TypeError) as exc:   # binascii.Error subclasses ValueError
            raise HTTPException(status_code=400, detail="content_b64 is not valid base64") from exc
        dest = os.path.join(str(blob_dir), "builds", secrets.token_hex(8))
        try:
            meta = await run_in_threadpool(safe_extract, data, dest)
        except ArchiveError as exc:
            raise HTTPException(status_code=400, detail=f"rejected archive: {exc}") from exc
        build = store.add_build(project, digest=meta["digest"], filename=body.filename,
                                files=meta["files"], path=dest)
        return build.as_dict()

    # ---------------------------------------------------------------- runs
    @app.post("/projects/{project_id}/runs")
    async def start_scan(project_id: str, body: StartScan, org=Depends(approved_org)) -> dict[str, Any]:
        project = _project(org, project_id)
        build = store.build(org.id, body.build_id)
        if build is None or build.project_id != project.id:
            raise HTTPException(status_code=404, detail="no such build")
        timeout = body.timeout_s if (body.timeout_s and body.timeout_s > 0) else 120.0
        run = await run_in_threadpool(runner.run_scan, project=project, build=build, timeout_s=timeout)
        return run.detail()

    def _run(org, run_id: str):
        run = store.run(org.id, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="no such run")
        return run

    @app.get("/scan/runs/{run_id}")
    async def run_detail(run_id: str, org=Depends(approved_org)) -> dict[str, Any]:
        return _run(org, run_id).detail()

    @app.get("/scan/runs/{run_id}/findings")
    async def run_findings(run_id: str, org=Depends(approved_org)) -> dict[str, Any]:
        return {"findings": [f.as_dict() for f in _run(org, run_id).findings]}

    @app.get("/scan/runs/{run_id}/export")
    async def run_export(run_id: str, org=Depends(approved_org)) -> dict[str, Any]:
        run = _run(org, run_id)
        payload = run.detail()
        payload["findings"] = [f.as_dict() for f in run.findings]
        return payload

    @app.get("/projects/{project_id}/compare")
    async def compare(project_id: str, base: str, head: str, org=Depends(approved_org)) -> dict[str, Any]:
        _project(org, project_id)
        run_a, run_b = store.run(org.id, base), store.run(org.id, head)
        if run_a is None or run_b is None:
            raise HTTPException(status_code=404, detail="no such run")
        return compare_runs(run_a, run_b)

    # ---------------------------------------------------------------- access + owner console
    @app.post("/access-requests")
    async def request_access(body: AccessRequestBody, org=Depends(require_org)) -> dict[str, Any]:
        """One request per workspace; asking again returns the existing request."""
        record = access.ensure_requested(org.id, org.name, body.note)
        return {"org_id": record.org_id, "state": record.state, "requested_at": record.requested_at}

    def _require_owner(org) -> None:
        if not access.is_owner(org.id):
            raise HTTPException(status_code=403, detail="owner authorization required")

    @app.get("/owner/queue")
    async def owner_queue(org=Depends(require_org)) -> dict[str, Any]:
        _require_owner(org)
        others = [r for r in access.queue() if r["org_id"] != org.id]
        return {"requests": others, "audit": access.audit()[-50:],
                "verification": "configured" if access.verification_configured else "not configured"}

    @app.post("/owner/decisions/challenge")
    async def decision_challenge(body: DecisionChallenge, org=Depends(require_org)) -> dict[str, Any]:
        try:
            return access.challenge(owner_id=org.id, org_id=body.org_id, decision=body.decision)
        except AccessError as exc:
            raise _refuse(exc) from exc

    @app.post("/owner/decisions/confirm")
    async def decision_confirm(body: DecisionConfirm, org=Depends(require_org)) -> dict[str, Any]:
        try:
            record = access.confirm(owner_id=org.id, challenge=body.challenge, assertion=body.assertion)
        except AccessError as exc:
            raise _refuse(exc) from exc
        return record.as_dict()
