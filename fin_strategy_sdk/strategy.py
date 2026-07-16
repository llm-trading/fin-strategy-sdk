"""Strategy base class. Implementations subclass this and are served by `create_app`.

The same class powers both direct execution (tests) and the HTTP service. A strategy contains
NO transport/adapter code — that is the platform's and the SDK's job.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from fin_strategy_sdk.protocol import RunContext, StrategyManifest, StrategyResult


class Strategy(ABC):
    @abstractmethod
    def manifest(self) -> StrategyManifest:
        """Static description of this strategy: identity, version, capabilities, council context."""

    @abstractmethod
    def run(self, context: RunContext) -> StrategyResult:
        """Execute for `context.date` under `context.mode`. Emit signals + trace + artifacts.

        Must NOT send notifications, place trades, or touch a portfolio — a strategy only emits.
        """
