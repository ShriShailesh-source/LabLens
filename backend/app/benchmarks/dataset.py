"""Load the immutable, versioned, human-labelled synthetic benchmark."""
import json
from pathlib import Path
from typing import Any

DATASET_PATH = Path(__file__).with_name("data") / "lablens_benchmark_v1.json"


def load_benchmark() -> dict[str, Any]:
    with DATASET_PATH.open(encoding="utf-8") as source:
        return json.load(source)


BENCHMARK = load_benchmark()
