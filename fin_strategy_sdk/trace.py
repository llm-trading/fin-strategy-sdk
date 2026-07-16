"""TraceRecorder — build the trace/artifacts sections with almost no boilerplate.

Turns observability from "remember to log things" into "the framework captures everything"
(FIN_Architecture §9.5). A strategy wraps work in `rec.step(...)` context managers and calls
`rec.artifact(...)`, `rec.metric(...)`, `rec.decision(...)`; at the end `rec.build()` returns the
`(trace, artifacts, statistics)` tuple to attach to a StrategyResult.

LLM calls are recorded as artifacts (prompt + response) at zero extra cost — the strategy already
made the call; the recorder just captures what happened.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from fin_strategy_sdk.protocol import Artifact, TraceStep

_MAX_INLINE_BYTES = 64 * 1024


def _hash(data: Any) -> tuple[str, int]:
    raw = json.dumps(data, default=str, sort_keys=True).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest(), len(raw)


class TraceRecorder:
    def __init__(self) -> None:
        self._steps: list[TraceStep] = []
        self._artifacts: list[Artifact] = []
        self._metrics: dict[str, Any] = {}
        self._seq = 0
        self._stack: list[str] = []

    # ── steps ──────────────────────────────────────────────────────────────
    @contextmanager
    def step(self, name: str, **metadata: Any):
        step_id = f"{name.lower().replace(' ', '_')}:{self._seq}"
        self._seq += 1
        parent = self._stack[-1] if self._stack else None
        started = datetime.now(UTC)
        step = TraceStep(
            step_id=step_id,
            seq=self._seq,
            name=name,
            parent_step_id=parent,
            started_at=started,
            metadata=dict(metadata),
        )
        self._steps.append(step)
        self._stack.append(step_id)
        try:
            yield step
            step.status = "ok"
        except Exception as exc:  # noqa: BLE001 — record then re-raise
            step.status = "error"
            step.error = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            step.finished_at = datetime.now(UTC)
            step.duration_ms = int((step.finished_at - started).total_seconds() * 1000)
            self._stack.pop()

    # ── artifacts ──────────────────────────────────────────────────────────
    def artifact(
        self, type: str, data: Any, *, step: TraceStep | None = None, **metadata: Any
    ) -> str:
        art_id = f"artifact-{uuid.uuid4().hex[:12]}"
        digest, size = _hash(data)
        step_obj = step or (self._current_step())
        storage = "inline" if size <= _MAX_INLINE_BYTES else "reference"
        art = Artifact(
            id=art_id,
            step_id=step_obj.step_id if step_obj else None,
            type=type,
            storage=storage,
            data=data if storage == "inline" else None,
            uri=None,  # a reference-storage strategy fills this after upload
            hash=digest,
            size=size,
            metadata=dict(metadata) | ({"_truncated": True} if storage == "reference" else {}),
            created_at=datetime.now(UTC),
        )
        self._artifacts.append(art)
        if step_obj is not None:
            step_obj.outputs.append(art_id)
        return art_id

    def llm_call(
        self,
        *,
        prompt: str,
        response: str,
        model: str,
        tokens: int | None = None,
        cached: bool = False,
        step: TraceStep | None = None,
    ) -> tuple[str, str]:
        """Record an LLM call as prompt + response artifacts. Zero extra API cost."""
        p = self.artifact("prompt", prompt, step=step, model=model)
        r = self.artifact(
            "llm_response", response, step=step, model=model, tokens=tokens, cached=cached
        )
        return p, r

    def metric(self, key: str, value: Any) -> None:
        self._metrics[key] = value

    def decision(self, what: str, *, reason: str, step: TraceStep | None = None) -> str:
        """Record a rejection/decision — save the losers (FIN_Architecture §9.4)."""
        return self.artifact("decision", {"what": what, "reason": reason}, step=step)

    def _current_step(self) -> TraceStep | None:
        if not self._stack:
            return None
        return next((s for s in reversed(self._steps) if s.step_id == self._stack[-1]), None)

    # ── finalize ───────────────────────────────────────────────────────────
    def build(self) -> tuple[list[TraceStep], list[Artifact], dict[str, Any]]:
        return self._steps, self._artifacts, dict(self._metrics)
