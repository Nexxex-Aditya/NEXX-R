"""NEXX-R command-line entry point.

    nexxr version      print the version
    nexxr selfcheck    run the whole product flow in-process (no keys, no services) and
                       confirm a run produces a standards-mapped report
    nexxr serve        run the HTTP API (demo wiring; swap in real providers for production)

`selfcheck` is the fast "is the system wired together" check: it assembles the full
system with built-in fake providers and drives sign-up → upload → verify → sandbox →
run → report over the API.
"""

from __future__ import annotations

import argparse
import sys
import tempfile

from . import __version__


def _demo_planner():
    from .agent import Planner
    from .runtime.providers.fake import FakeProvider, text_response, tool_response

    return Planner(FakeProvider([
        tool_response("add_intent", {"text": "probe /login for reflection"}),
        text_response("queued"),
        tool_response("prove_goal", {"goal_id": 1, "evidence": "reflected XSS found and reported"}),
        text_response("done"),
    ]))


def _demo_worker():
    from .agent import Worker
    from .runtime.providers.fake import FakeProvider, text_response, tool_response

    return Worker(FakeProvider([
        tool_response("add_finding", {"summary": "Reflected XSS in /login; payloads such as <img>/<script> render as inert text (demo)", "severity": "high", "vuln_class": "xss"}),
        text_response("handled"),
    ]))


def selfcheck() -> int:
    from starlette.testclient import TestClient

    from .app import assemble

    with tempfile.TemporaryDirectory() as blob_dir:
        system = assemble(blob_dir=blob_dir, planner_factory=_demo_planner, worker_factory=_demo_worker)
        client = TestClient(system.app)
        org = client.post("/orgs", json={"name": "selfcheck"}).json()["id"]
        key = client.post(f"/orgs/{org}/keys").json()["key"]
        headers = {"Authorization": f"Bearer {key}"}
        artifact = client.post("/artifacts", json={"kind": "app", "content": "demo-code", "surfaces": ["app:8080"]}, headers=headers).json()
        client.post(f"/artifacts/{artifact['id']}/verify", json={"token": artifact["challenge"]}, headers=headers)
        sandbox_id = client.post(f"/artifacts/{artifact['id']}/sandbox", headers=headers).json()["sandbox_id"]
        run = client.post("/runs", json={"sandbox_id": sandbox_id, "suites": ["web"]}, headers=headers).json()
        report = client.get(f"/runs/{run['run_id']}/report", headers=headers).json()

    total = report.get("standards", {}).get("total", 0)
    ok = run.get("status") == "done" and total >= 1
    print(f"selfcheck: run={run.get('status')} findings={total} report_ok={ok}")
    return 0 if ok else 1


def _seed_demo(app) -> str:
    """Populate the workspace with a few artifacts and runs so the dashboards show live
    data. Drives the real API with the in-process test client against the same app the
    server will serve, so the seeded in-memory state is exactly what HTTP clients read.
    Returns the organization's security key to sign in with."""
    from starlette.testclient import TestClient

    # (name, artifact kind [code|app|model|mixed], surfaces, analysis suites)
    specs = [
        ("checkout-api", "app", ["api:9090"], ["web", "api"]),
        ("support-assistant", "model", ["model:7000"], ["ai"]),
        ("billing-service", "app", ["app:8080"], ["web", "code"]),
        ("doc-rag-prototype", "model", ["model:7100"], ["ai", "api"]),
    ]
    with TestClient(app) as client:
        org = client.post("/orgs", json={"name": "acme-security"}).json()["id"]
        key = client.post(f"/orgs/{org}/keys").json()["key"]
        headers = {"Authorization": f"Bearer {key}"}
        for name, kind, surfaces, suites in specs:
            art = client.post("/artifacts", json={
                "kind": kind, "content": f"demo::{name}", "surfaces": surfaces,
            }, headers=headers).json()
            if "id" not in art:
                raise RuntimeError(f"seed upload failed for {name}: {art}")
            client.post(f"/artifacts/{art['id']}/verify",
                        json={"token": art["challenge"]}, headers=headers)
            sbx = client.post(f"/artifacts/{art['id']}/sandbox", headers=headers).json()["sandbox_id"]
            client.post("/runs", json={"sandbox_id": sbx, "suites": suites}, headers=headers)
        _seed_scan_workflow(app, client, headers, org)
    return key


def _seed_scan_workflow(app, client, headers: dict, org_id: str) -> None:
    """Seed the defensive-scan demo with real scanner runs: a project with a defective
    build (FAIL on a HIGH shell-injection), a repaired build (PASS with low advisories),
    and an interrupted scan (INSUFFICIENT). The demo org is bootstrapped out of band as the
    sole owner (so it is approved); two other demo workspaces sign up and request access,
    which populates the owner console."""
    import base64
    import io
    import zipfile

    app.state.access.bootstrap_owner(org_id, "acme-security")

    def _zip(files: dict) -> str:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            for path, content in files.items():
                zf.writestr(path, content)
        return base64.b64encode(buf.getvalue()).decode()

    defective = (
        'import subprocess\nAPI_TOKEN = "sk_live_demo_do_not_use"\n\n\n'
        "def run(cmd):\n    subprocess.call(cmd, shell=True)\n"
    )
    repaired = (
        "import shlex\nimport subprocess\n\n\n"
        "def run(cmd):\n    subprocess.run(shlex.split(cmd), check=True)\n"
    )

    prj = client.post("/projects", json={"name": "checkout-service"}, headers=headers).json()["id"]
    b_def = client.post(f"/projects/{prj}/builds",
                        json={"filename": "checkout-1.0.0.zip", "content_b64": _zip({"app/commands.py": defective})},
                        headers=headers).json()
    b_fix = client.post(f"/projects/{prj}/builds",
                        json={"filename": "checkout-1.0.1.zip", "content_b64": _zip({"app/commands.py": repaired})},
                        headers=headers).json()
    client.post(f"/projects/{prj}/runs", json={"build_id": b_def["id"]}, headers=headers)                     # FAIL
    client.post(f"/projects/{prj}/runs", json={"build_id": b_fix["id"]}, headers=headers)                     # PASS
    client.post(f"/projects/{prj}/runs", json={"build_id": b_def["id"], "timeout_s": 0.01}, headers=headers)  # INSUFFICIENT
    client.post("/projects", json={"name": "new-service"}, headers=headers)   # empty project -> empty state

    # Two demo workspaces sign up (each sign-up is an access request) and add a purpose note.
    for name, note in [
        ("fintech-labs", "Evaluating NEXX-R for our payments monorepo."),
        ("acme-ml", "Model-serving repo; need the AI red-team suite."),
    ]:
        other = client.post("/orgs", json={"name": name}).json()["id"]
        other_key = client.post(f"/orgs/{other}/keys").json()["key"]
        client.post("/access-requests", json={"note": note},
                    headers={"Authorization": f"Bearer {other_key}"})


def _production_prerequisites() -> list[tuple[str, str, bool]]:
    """The real integrations a hosted build requires, and whether each is configured.
    (None of them is wired to a real service in this checkout.)"""
    import os

    checks = [
        ("NEXXR_OIDC_ISSUER", "OIDC identity provider (sign-in and sole-owner admission)"),
        ("NEXXR_DATABASE_URL", "durable Postgres (tenant data, run/outbox, audit)"),
        ("NEXXR_MODEL_ENDPOINT", "owner's inference endpoint (evidence enrichment)"),
        ("NEXXR_SANDBOX_RUNNER", "isolated container / managed sandbox runner"),
    ]
    return [(var, label, bool(os.environ.get(var))) for var, label in checks]


def serve(host: str, port: int, seed: bool = False, production: bool = False) -> int:
    try:
        import uvicorn
    except ImportError:
        print("serve requires uvicorn: pip install 'nexxr[.]' or uvicorn", file=sys.stderr)
        return 1

    if production:
        # Fail closed. The hosted build must refuse scripted providers, demo seeding
        # and the non-isolating local runner. The real production adapters (identity,
        # durable store, model broker, container runner) are not implemented in this
        # checkout, so there is nothing truthful to serve here — do not pretend.
        print("NEXX-R production mode is not implemented in this checkout and refuses to start.",
              file=sys.stderr)
        print("Required integrations (none are wired to a real service here):", file=sys.stderr)
        for var, label, configured in _production_prerequisites():
            print(f"  [{'set' if configured else 'unset'}] {label}  ({var})", file=sys.stderr)
        print("This build runs only in demo mode: `nexxr serve` - scripted providers, "
              "synthetic data, local non-isolating runner. Do not upload real projects.",
              file=sys.stderr)
        return 1

    tmp = tempfile.mkdtemp(prefix="nexxr-blobs-")
    from .app import assemble

    system = assemble(blob_dir=tmp, planner_factory=_demo_planner, worker_factory=_demo_worker, demo=True)
    bar = "=" * 72
    print(bar)
    print("  NEXX-R DEMO MODE - demo data on the local (non-isolating) runner.")
    print("  The scan workflow runs the REAL pinned scanner (Bandit) on SYNTHETIC sample")
    print("  projects; the legacy engine path uses scripted providers. Do not upload real")
    print("  private projects. Hosted use is gated behind `nexxr serve --production`.")
    print(bar)
    if seed:
        key = _seed_demo(system.app)
        print("  Seeded demo workspace")
        print("    organization : acme-security")
        print(f"    security key : {key}")
        print("  Sign in with this key at the workspace to see live (synthetic) data.")
        print(bar)
    print(f"NEXX-R {__version__} serving on http://{host}:{port} (demo wiring)")
    uvicorn.run(system.app, host=host, port=port)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nexxr", description="NEXX-R sandboxed security-testing platform")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("version", help="print the version")
    sub.add_parser("selfcheck", help="run the full flow in-process")
    serve_p = sub.add_parser("serve", help="run the HTTP API")
    serve_p.add_argument("--host", default="127.0.0.1")
    serve_p.add_argument("--port", type=int, default=8787)
    serve_p.add_argument("--seed", action="store_true", help="seed a demo org with artifacts and runs")
    serve_p.add_argument("--production", action="store_true",
                         help="hosted mode: refuse scripted providers and demo data (fails closed if unconfigured)")

    args = parser.parse_args(argv)
    if args.cmd in (None, "version"):
        print(f"nexxr {__version__}")
        return 0
    if args.cmd == "selfcheck":
        return selfcheck()
    if args.cmd == "serve":
        return serve(args.host, args.port, seed=args.seed, production=args.production)
    parser.print_help()
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
