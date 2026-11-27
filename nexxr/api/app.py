"""The HTTP API (FastAPI): the product flow, authenticated by security key.

Endpoints cover: create org, issue key, upload artifact, verify ownership, provision
sandbox, start a run, read status and the report. Every call after sign-up authenticates
by the org's security key, and cross-tenant access is refused (an org only sees its own
artifacts, sandboxes and runs). Services are injected via `create_app`, so the same app
runs with in-memory stores (tests) or real backends.
"""

from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel

from ..contracts.product import ArtifactKind, Suite, VerificationStatus


class CreateOrg(BaseModel):
    name: str
    admin_email: str = ""


class UploadArtifact(BaseModel):
    kind: str
    content: str
    surfaces: list[str] = []


class VerifyProof(BaseModel):
    token: str


class StartRun(BaseModel):
    sandbox_id: str
    suites: list[str]


def _key_from_headers(authorization: str | None, x_security_key: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return x_security_key


async def require_org(
    request: Request,
    authorization: str | None = Header(default=None),
    x_security_key: str | None = Header(default=None),
):
    key = _key_from_headers(authorization, x_security_key)
    if not key:
        raise HTTPException(status_code=401, detail="missing security key")
    org = await request.app.state.accounts.verify_security_key(key)
    if org is None:
        raise HTTPException(status_code=401, detail="invalid security key")
    return org


def create_app(*, accounts, intake, sandbox_provider, orchestrator, report_builder, blob_dir: str) -> FastAPI:
    app = FastAPI(title="NEXX-R", version="0.0.1")
    app.state.accounts = accounts
    app.state.intake = intake
    app.state.sandbox_provider = sandbox_provider
    app.state.orchestrator = orchestrator
    app.state.report_builder = report_builder
    app.state.blob_dir = Path(blob_dir)
    app.state.blob_dir.mkdir(parents=True, exist_ok=True)
    app.state.sandbox_owner = {}  # sandbox_id -> org_id
    app.state.run_owner = {}      # run_id -> org_id

    # ----------------------------------------------------------- sign-up
    @app.post("/orgs")
    async def create_org(body: CreateOrg) -> dict[str, Any]:
        org = await accounts.create_organization(body.name, body.admin_email)
        return {"id": org.id, "name": org.name, "status": org.status}

    @app.post("/orgs/{org_id}/keys")
    async def issue_key(org_id: str) -> dict[str, Any]:
        try:
            key, plaintext = await accounts.issue_security_key(org_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="no such organization") from exc
        return {"key_id": key.key_id, "key": plaintext}

    # ----------------------------------------------------------- intake
    @app.post("/artifacts")
    async def upload_artifact(body: UploadArtifact, org=Depends(require_org)) -> dict[str, Any]:
        path = app.state.blob_dir / f"{secrets.token_hex(8)}.bin"
        path.write_bytes(body.content.encode("utf-8"))
        try:
            artifact = await intake.upload(org.id, ArtifactKind(body.kind), str(path))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="invalid artifact kind") from exc
        if body.surfaces:
            intake.set_surfaces(artifact.id, body.surfaces)
        return {"id": artifact.id, "verification": artifact.verification.value,
                "challenge": intake.challenge(artifact.id)}

    async def _owned_artifact(artifact_id: str, org):
        artifact = await intake.get(artifact_id)
        if artifact is None or artifact.org_id != org.id:
            raise HTTPException(status_code=404, detail="no such artifact")
        return artifact

    @app.post("/artifacts/{artifact_id}/verify")
    async def verify_artifact(artifact_id: str, body: VerifyProof, org=Depends(require_org)) -> dict[str, Any]:
        await _owned_artifact(artifact_id, org)
        status = await intake.verify_ownership(artifact_id, {"token": body.token})
        return {"artifact_id": artifact_id, "verification": status.value}

    # ---------------------------------------------------------- sandbox
    @app.post("/artifacts/{artifact_id}/sandbox")
    async def provision_sandbox(artifact_id: str, org=Depends(require_org)) -> dict[str, Any]:
        artifact = await _owned_artifact(artifact_id, org)
        if artifact.verification is not VerificationStatus.VERIFIED:
            raise HTTPException(status_code=409, detail="artifact is not verified")
        sandbox = await sandbox_provider.provision(artifact)
        app.state.sandbox_owner[sandbox.id] = org.id
        return {"sandbox_id": sandbox.id, "allowed_targets": sorted(sandbox.allowed_targets),
                "status": sandbox.status}

    # ------------------------------------------------------------- runs
    @app.post("/runs")
    async def start_run(body: StartRun, org=Depends(require_org)) -> dict[str, Any]:
        if app.state.sandbox_owner.get(body.sandbox_id) != org.id:
            raise HTTPException(status_code=404, detail="no such sandbox")
        sandbox = sandbox_provider.get(body.sandbox_id)
        if sandbox is None or sandbox.status != "ready":
            raise HTTPException(status_code=409, detail="sandbox not ready")
        try:
            suites = [Suite(s) for s in body.suites]
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="invalid suite") from exc
        run = await orchestrator.start_run(sandbox, suites)
        app.state.run_owner[run.id] = org.id
        return {"run_id": run.id, "status": run.status, "suites": [s.value for s in run.suites]}

    def _owned_run(run_id: str, org) -> None:
        if app.state.run_owner.get(run_id) != org.id:
            raise HTTPException(status_code=404, detail="no such run")

    @app.get("/runs/{run_id}")
    async def run_status(run_id: str, org=Depends(require_org)) -> dict[str, Any]:
        _owned_run(run_id, org)
        run = await orchestrator.status(run_id)
        return {"run_id": run.id, "status": run.status, "suites": [s.value for s in run.suites]}

    @app.get("/runs/{run_id}/report")
    async def run_report(run_id: str, org=Depends(require_org)) -> dict[str, Any]:
        _owned_run(run_id, org)
        report = await report_builder.build(run_id)
        return {"run_id": report.run_id, "findings": report.findings,
                "remediation": report.remediation, "standards": report.standards}

    return app
