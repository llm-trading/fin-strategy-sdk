"""Contract round-trip + validation + trace recorder behavior."""

from datetime import date

import pytest
from pydantic import ValidationError

from fin_strategy_sdk import (
    Direction,
    Mode,
    RunContext,
    RunInfo,
    Signal,
    StrategyRef,
    StrategyResult,
    TraceRecorder,
    strength_for,
)


def test_runcontext_defaults():
    ctx = RunContext(run_id="r1", date=date(2026, 7, 10))
    assert ctx.mode is Mode.LIVE
    assert ctx.market == "US"


def test_signal_confidence_bounds():
    with pytest.raises(ValidationError):
        Signal(ticker="AAA", direction=Direction.BULLISH, confidence=1.5)


def test_strength_for():
    assert strength_for(Direction.NEUTRAL) == 0.0
    assert strength_for(Direction.STRONG_BULLISH) == 1.0
    assert strength_for(Direction.WEAK_BEARISH) == pytest.approx(1 / 3)


def test_result_round_trip():
    result = StrategyResult(
        strategy=StrategyRef(id="insider", version="1.0.0"),
        run=RunInfo(mode=Mode.LIVE, date=date(2026, 7, 10)),
        signals=[
            Signal(
                ticker="WBX",
                direction=Direction.BULLISH,
                confidence=0.82,
                reasoning="cluster of officer buys",
                dedupe_key="insider:WBX:2026-07-10",
            )
        ],
    )
    dumped = result.model_dump_json()
    restored = StrategyResult.model_validate_json(dumped)
    assert restored.signals[0].ticker == "WBX"
    assert restored.strategy.id == "insider"


def test_trace_recorder_nesting_and_artifacts():
    rec = TraceRecorder()
    with rec.step("Fetch") as s:
        rec.metric("rows", 182)
        rec.artifact("html", "<table/>", step=s)
        with rec.step("Parse"):
            rec.decision("Rejected ABC", reason="purchase too small")
    steps, artifacts, metrics = rec.build()
    names = [s.name for s in steps]
    assert names == ["Fetch", "Parse"]
    parse = next(s for s in steps if s.name == "Parse")
    fetch = next(s for s in steps if s.name == "Fetch")
    assert parse.parent_step_id == fetch.step_id
    assert metrics["rows"] == 182
    assert any(a.type == "decision" for a in artifacts)
    assert all(a.hash and a.hash.startswith("sha256:") for a in artifacts)


def test_trace_records_error_status():
    rec = TraceRecorder()
    with pytest.raises(RuntimeError):
        with rec.step("Boom"):
            raise RuntimeError("kaboom")
    steps, _, _ = rec.build()
    assert steps[0].status == "error"
    assert "kaboom" in steps[0].error


def test_llm_call_recorded_as_artifacts():
    rec = TraceRecorder()
    with rec.step("Verdict") as s:
        rec.llm_call(prompt="p", response="BULLISH", model="nemotron", tokens=12, cached=True, step=s)
    _, artifacts, _ = rec.build()
    types = {a.type for a in artifacts}
    assert types == {"prompt", "llm_response"}
