"""FastAPI entry point. The server refuses to start with an invalid policy.

Run it with: uv run --env-file .env uvicorn backend.app:app
"""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from backend.api import Process, router
from backend.store import Store
from core.pipeline import PipelineResult
from core.policies import load_policies

ROOT = Path(__file__).parent.parent
POLICY_DIR = ROOT / "data" / "policies"
DASHBOARD = ROOT / "frontend" / "dist"


def run_agents(cpt: str, note: str) -> PipelineResult:
    """Process a case with Neuro SAN. Imported on first use, because loading it takes seconds."""
    from backend.neuro_san_adapter import run_case

    return run_case(cpt, note).result


def create_app(
    policy_dir: Path = POLICY_DIR, database_url: str | None = None, process: Process = run_agents
) -> FastAPI:
    """Build the app. Tests pass their own policies, database and processing function."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # An exception here stops the server before it accepts a single request (fail-closed).
        app.state.policies = load_policies(policy_dir)
        app.state.store = Store(database_url or os.environ.get("DATABASE_URL", "sqlite:///clearauth.db"))
        app.state.store.prepare()
        app.state.process = process
        yield

    app = FastAPI(title="ClearAuth", description="Synthetic data only.", lifespan=lifespan)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        """Liveness: "the process is running". A damaged ledger must not cause endless restarts."""
        return {"status": "ok"}

    @app.get("/api/ready")
    def ready() -> dict[str, str]:
        """Readiness: policies are loaded (or the server would not run) and the ledger is intact."""
        check = app.state.store.check_ledger()
        if not check.valid:
            raise HTTPException(503, f"the audit ledger is damaged: {check.problem}")
        return {"status": "ready"}

    app.include_router(router)
    if DASHBOARD.exists():
        # Last, because it answers every path that nothing above has claimed.
        app.mount("/", StaticFiles(directory=DASHBOARD, html=True))
    return app


app = create_app()
