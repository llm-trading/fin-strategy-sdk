"""FastAPI service scaffold — turn any Strategy into a protocol-compliant HTTP service.

Exposes exactly:
  GET  /manifest  -> StrategyManifest
  POST /run       -> StrategyResult   (body: RunContext)
  GET  /health    -> {"status": "ok"}

Bearer auth: if env STRATEGY_API_TOKEN is set, /manifest and /run require
`Authorization: Bearer <token>`. Dev runs with no token are unauthenticated.
"""

from __future__ import annotations

import os

from fastapi import Depends, FastAPI, Header, HTTPException

from fin_strategy_sdk.protocol import RunContext, StrategyManifest, StrategyResult
from fin_strategy_sdk.strategy import Strategy


def _auth(authorization: str | None = Header(default=None)) -> None:
    token = os.environ.get("STRATEGY_API_TOKEN")
    if not token:
        return  # dev / unauthenticated
    expected = f"Bearer {token}"
    if authorization != expected:
        raise HTTPException(status_code=401, detail="invalid or missing bearer token")


def create_app(strategy: Strategy) -> FastAPI:
    app = FastAPI(title=f"fin-strategy:{strategy.manifest().id}")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/manifest", response_model=StrategyManifest)
    def manifest(_: None = Depends(_auth)) -> StrategyManifest:
        return strategy.manifest()

    @app.post("/run", response_model=StrategyResult)
    def run(context: RunContext, _: None = Depends(_auth)) -> StrategyResult:
        return strategy.run(context)

    return app
