"""Evaluator extension point; semantic evaluators must report limitations."""
from abc import ABC, abstractmethod
from typing import Any

class Evaluator(ABC):
    """Interface implemented by deterministic or semantic evaluation methods."""
    method: str
    @abstractmethod
    def evaluate(self, case: dict[str, Any], response: str) -> dict[str, Any]:
        """Return findings; never imply clinical validation."""
