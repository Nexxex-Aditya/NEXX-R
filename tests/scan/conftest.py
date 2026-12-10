"""Shared fixtures for the scan-workflow tests: a fresh in-process system plus helpers that
drive the real HTTP API. Workspaces are approved out of band (as the deployment bootstrap
would), because signing up only creates an access request."""

from __future__ import annotations

import base64
import io
import zipfile
from dataclasses import dataclass
from typing import Any

import pytest
from starlette.testclient import TestClient

from nexxr.app import assemble

VULN = 'import subprocess\nPASSWORD = "hunter2"\n\n\ndef run(cmd):\n    subprocess.call(cmd, shell=True)\n'
CLEAN = "def add(a, b):\n    return a + b\n"
BROKEN = "import subprocess\n\n\ndef run(cmd)\n    subprocess.call(cmd, shell=True)\n"   # missing ':'


def zip_b64(files: dict[str, str]) -> str:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for path, content in files.items():
            zf.writestr(path, content)
    return base64.b64encode(buf.getvalue()).decode()


@dataclass
class ScanEnv:
    system: Any
    client: TestClient

    @property
    def access(self):
        return self.system.app.state.access

    def org(self, name: str = "acme", *, approve: bool = True) -> dict[str, Any]:
        oid = self.client.post("/orgs", json={"name": name}).json()["id"]
        key = self.client.post(f"/orgs/{oid}/keys").json()["key"]
        if approve:
            self.access.bootstrap_approve(oid, name)
        return {"id": oid, "name": name, "headers": {"Authorization": f"Bearer {key}"}}

    def owner(self, name: str = "owner") -> dict[str, Any]:
        org = self.org(name, approve=False)
        self.access.bootstrap_owner(org["id"], name)
        return org

    def build(self, headers: dict, files: dict[str, str], project: str | None = None) -> tuple[str, dict]:
        pid = project or self.client.post("/projects", json={"name": "svc"}, headers=headers).json()["id"]
        build = self.client.post(f"/projects/{pid}/builds",
                                 json={"filename": "b.zip", "content_b64": zip_b64(files)},
                                 headers=headers).json()
        return pid, build

    def scan(self, headers: dict, files: dict[str, str], project: str | None = None, **body) -> tuple[str, dict]:
        pid, build = self.build(headers, files, project)
        run = self.client.post(f"/projects/{pid}/runs", json={"build_id": build["id"], **body},
                               headers=headers).json()
        return pid, run


@pytest.fixture
def env(tmp_path) -> ScanEnv:
    system = assemble(blob_dir=str(tmp_path), planner_factory=lambda: None, worker_factory=lambda: None)
    return ScanEnv(system, TestClient(system.app))
