"""Evaluator extension point; semantic evaluators must report limitations."""
from abc import ABC, abstractmethod
from collections.abc import Awaitable
from typing import Any

class Evaluator(ABC):
    """Interface implemented by deterministic or semantic evaluation methods."""
    method: str
    @abstractmethod
    def evaluate(self, case: dict[str, Any], response: str) -> dict[str, Any] | Awaitable[dict[str, Any]]:
        """Return or asynchronously produce findings; never imply clinical validation."""
