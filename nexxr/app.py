"""Composition root: assemble the whole NEXX-R system.

Wires the platform services (accounts, intake, sandbox), the engine-backed analysis
orchestrator, the report builder, the optional knowledge layer, and the HTTP API into
one `AssembledSystem`. The caller supplies role factories (which encapsulate the LLM
provider and, optionally, the ontology client), so the same assembly runs with fake
providers in tests and real providers in deployment.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .accounts import InMemoryAccountStore
from .api import create_app
from .intake import InMemoryArtifactIntake
from .ontology import InProcessOntologyClient, OntologyWorkspace
from .redteam import EngineAnalysisOrchestrator
from .reporting import ReportBuilder
from .sandbox import LocalSandboxProvider
from .scan import ScanRunner, ScanStore


@dataclass
class AssembledSystem:
    app: Any
    accounts: Any
    intake: Any
    sandbox_provider: Any
    orchestrator: EngineAnalysisOrchestrator
    report_builder: ReportBuilder
    ontology: InProcessOntologyClient | None
    scan_store: ScanStore
    scan_runner: ScanRunner


def assemble(
    *,
    blob_dir: str,
    planner_factory: Callable[[], Any],
    worker_factory: Callable[[], Any],
    ontology_workspace: OntologyWorkspace | None = None,
    sandbox_provider: Any | None = None,
    engine: Any | None = None,
    accounts: Any | None = None,
    intake: Any | None = None,
    demo: bool = True,
) -> AssembledSystem:
    accounts = accounts or InMemoryAccountStore()
    intake = intake or InMemoryArtifactIntake()
    sandbox_provider = sandbox_provider or LocalSandboxProvider()
    ontology = InProcessOntologyClient(ontology_workspace) if ontology_workspace is not None else None
    orchestrator = EngineAnalysisOrchestrator(
        planner_factory=planner_factory, worker_factory=worker_factory, engine=engine
    )
    report_builder = ReportBuilder(orchestrator.findings_for)
    scan_store = ScanStore()
    scan_runner = ScanRunner(scan_store)
    app = create_app(
        accounts=accounts, intake=intake, sandbox_provider=sandbox_provider,
        orchestrator=orchestrator, report_builder=report_builder, blob_dir=blob_dir,
        demo=demo, scan_store=scan_store, scan_runner=scan_runner,
    )
    return AssembledSystem(app, accounts, intake, sandbox_provider, orchestrator,
                           report_builder, ontology, scan_store, scan_runner)
