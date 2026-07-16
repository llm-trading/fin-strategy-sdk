"""FIN Strategy Protocol — versioned JSON contract (RunContext -> StrategyResult).

This is the canonical Python reference implementation of the contract described in
FIN_Architecture.md §4. Both the FIN platform and every strategy service validate against
these models. Treat this module as a public API: additive changes only within a major
`PROTOCOL_VERSION`; breaking changes bump the major.
"""

from __future__ import annotations

from datetime import date as _date
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator

PROTOCOL_VERSION = "1.0"


class Mode(str, Enum):
    LIVE = "live"
    BACKTEST = "backtest"
    PAPER = "paper"


class Direction(str, Enum):
    """Canonical 7-level direction. Every strategy maps onto this, no exceptions."""

    STRONG_BEARISH = "STRONG_BEARISH"
    BEARISH = "BEARISH"
    WEAK_BEARISH = "WEAK_BEARISH"
    NEUTRAL = "NEUTRAL"
    WEAK_BULLISH = "WEAK_BULLISH"
    BULLISH = "BULLISH"
    STRONG_BULLISH = "STRONG_BULLISH"


# direction -> signed score -3..+3 (strength = |score|/3)
DIRECTION_SCORE: dict[Direction, int] = {
    Direction.STRONG_BEARISH: -3,
    Direction.BEARISH: -2,
    Direction.WEAK_BEARISH: -1,
    Direction.NEUTRAL: 0,
    Direction.WEAK_BULLISH: 1,
    Direction.BULLISH: 2,
    Direction.STRONG_BULLISH: 3,
}


def strength_for(direction: Direction) -> float:
    return abs(DIRECTION_SCORE[direction]) / 3.0


# ── input ────────────────────────────────────────────────────────────────────


class RunContext(BaseModel):
    """Everything a strategy needs to run — free of any FIN-internal concepts.

    A strategy reads `date` as its notion of "today" and never calls datetime.now();
    that is what makes backtesting free (FIN_Architecture §11).
    """

    protocol_version: str = PROTOCOL_VERSION
    run_id: str
    mode: Mode = Mode.LIVE
    date: _date
    timezone: str = "America/New_York"
    market: str = "US"
    configuration: dict[str, Any] = Field(default_factory=dict)
    secrets: dict[str, str] = Field(default_factory=dict)
    limits: dict[str, Any] = Field(default_factory=dict)  # budget / quotas
    previous_run: dict[str, Any] | None = None
    user_context: dict[str, Any] | None = None


# ── trace + artifacts (DAG: Run -> Step -> Artifact -> Signal) ─────────────────


class Artifact(BaseModel):
    """Typed, immutable evidence produced by a step. Inline small payloads; large
    payloads are uploaded by the strategy and referenced by uri (FIN_Architecture §6, §9.2)."""

    id: str
    step_id: str | None = None
    type: str  # html | json | csv | markdown | prompt | llm_response | factor_table | ...
    storage: str = "inline"  # inline | reference
    data: Any | None = None  # present when storage == inline
    uri: str | None = None  # present when storage == reference
    hash: str | None = None
    size: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime | None = None


class TraceStep(BaseModel):
    """One node in the execution DAG. inputs/outputs reference artifact ids."""

    step_id: str
    seq: int = 0
    name: str
    parent_step_id: str | None = None
    status: str = "ok"  # ok | error
    inputs: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration_ms: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


# ── output ─────────────────────────────────────────────────────────────────────


class Signal(BaseModel):
    """Canonical signal — the one schema every strategy emits."""

    ticker: str
    direction: Direction
    confidence: float = Field(ge=0.0, le=1.0)
    strength: float | None = None  # defaults to strength_for(direction) if omitted
    reasoning: str = ""
    supporting_artifacts: list[str] = Field(default_factory=list)
    source_refs: dict[str, Any] = Field(default_factory=dict)
    market: str = "US"
    generated_at: datetime | None = None
    dedupe_key: str | None = None  # strategy fills as "{strategy_id}:..."; platform enforces prefix

    @field_validator("strength", mode="before")
    @classmethod
    def _default_strength(cls, v, info):
        return v


class StrategyRef(BaseModel):
    id: str
    version: str  # semver, human-facing
    fingerprint: str | None = None  # machine-facing drift detection


class RunInfo(BaseModel):
    mode: Mode
    date: _date


class StrategyResult(BaseModel):
    """The complete output of a run. FIN validates, then records verbatim."""

    protocol_version: str = PROTOCOL_VERSION
    strategy: StrategyRef
    run: RunInfo
    signals: list[Signal] = Field(default_factory=list)
    trace: list[TraceStep] = Field(default_factory=list)
    artifacts: list[Artifact] = Field(default_factory=list)
    statistics: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)


# ── discovery ──────────────────────────────────────────────────────────────────


class Capabilities(BaseModel):
    supports_live: bool = True
    supports_backtest: bool = False
    supports_paper: bool = False
    version_pinning: bool = False
    labels_emitted: list[Direction] = Field(default_factory=list)


class CouncilContext(BaseModel):
    """How the strategy works — consumed by the future Council agent at zero per-run cost."""

    methodology: str = ""
    signal_semantics: str = ""
    known_limitations: str = ""


class StrategyManifest(BaseModel):
    protocol_version: str = PROTOCOL_VERSION
    id: str
    name: str
    kind: str = "deterministic"  # deterministic | llm | hybrid | ml
    description: str = ""
    council_context: CouncilContext = Field(default_factory=CouncilContext)
    current_version: str
    versions_available: list[str] = Field(default_factory=list)
    capabilities: Capabilities = Field(default_factory=Capabilities)
    param_schema: dict[str, Any] = Field(default_factory=dict)
