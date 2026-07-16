# fin-strategy-sdk

Reference implementation of the **FIN Strategy Protocol** (`RunContext` → `StrategyResult`) plus a
`TraceRecorder` and a FastAPI service scaffold. Every FIN strategy depends on this package; the FIN
platform validates strategy output against the same models.

Design record: `FIN_INTEGRATION/FIN_Architecture.md` §4 (protocol), §9 (observability).

## What you get

- `fin_strategy_sdk.protocol` — pydantic models: `RunContext`, `StrategyResult`, `Signal`,
  `Direction` (7-level enum), `TraceStep`, `Artifact`, `StrategyManifest`, `Capabilities`,
  `CouncilContext`. `PROTOCOL_VERSION`.
- `fin_strategy_sdk.trace.TraceRecorder` — build trace/artifacts with `step()`, `artifact()`,
  `metric()`, `decision()`, `llm_call()`. 64KB inline cap; larger payloads flagged for reference storage.
- `fin_strategy_sdk.strategy.Strategy` — ABC: `manifest()` + `run(context)`.
- `fin_strategy_sdk.service.create_app(strategy)` — FastAPI app: `GET /manifest`, `POST /run`,
  `GET /health`, optional bearer auth via `STRATEGY_API_TOKEN`.

## Write a strategy

```python
from fin_strategy_sdk import Strategy, StrategyManifest, StrategyResult, RunContext, create_app

class MyStrategy(Strategy):
    def manifest(self) -> StrategyManifest: ...
    def run(self, context: RunContext) -> StrategyResult: ...

app = create_app(MyStrategy())   # uvicorn api:app
```

## Dev

```bash
pip install -e ".[dev]"
pytest -q
ruff check .
```

## Install into a strategy repo

Until published, install from path (dev) or git:

```bash
pip install -e ../fin-strategy-sdk          # local dev
# or, in Docker: pip install "fin-strategy-sdk @ git+https://.../fin-strategy-sdk.git"
```
