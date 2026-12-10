"""FastAPI entry point. For now it only proves that the app refuses to start with a bad policy."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from core.policies import load_policies

POLICY_DIR = Path(__file__).parent.parent / "data" / "policies"


def create_app(policy_dir: Path = POLICY_DIR) -> FastAPI:
    """Build the app. Tests pass their own policy folder."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # An exception here stops the server before it accepts a single request (fail-closed).
        app.state.policies = load_policies(policy_dir)
        yield

    app = FastAPI(title="ClearAuth", description="Synthetic data only.", lifespan=lifespan)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        """Liveness only: "the process is running". Readiness arrives with the ledger in M6."""
        return {"status": "ok"}

    return app


app = create_app()
