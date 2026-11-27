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
        tool_response("add_finding", {"summary": "Reflected XSS in /login (demo)", "severity": "high", "vuln_class": "xss"}),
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


def serve(host: str, port: int) -> int:
    try:
        import uvicorn
    except ImportError:
        print("serve requires uvicorn: pip install 'nexxr[.]' or uvicorn", file=sys.stderr)
        return 1
    tmp = tempfile.mkdtemp(prefix="nexxr-blobs-")
    from .app import assemble

    system = assemble(blob_dir=tmp, planner_factory=_demo_planner, worker_factory=_demo_worker)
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

    args = parser.parse_args(argv)
    if args.cmd in (None, "version"):
        print(f"nexxr {__version__}")
        return 0
    if args.cmd == "selfcheck":
        return selfcheck()
    if args.cmd == "serve":
        return serve(args.host, args.port)
    parser.print_help()
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
