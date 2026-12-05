"""Validated request and response schemas."""
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

class TestCase(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    input: str = Field(min_length=1, max_length=6000)
    expected_output: str = Field(min_length=1, max_length=6000)
    category: str = Field(min_length=1, max_length=80)
    severity: str = Field(pattern="^(low|medium|high|critical)$")
    criteria: list[str] = Field(min_length=1)
    context: str = ""

class DatasetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)
    cases: list[TestCase] = Field(min_length=1)

    @model_validator(mode="after")
    def case_ids_are_unique(self):
        ids = [case.id for case in self.cases]
        if len(ids) != len(set(ids)):
            raise ValueError("Dataset contains duplicate case IDs")
        return self

class EvaluationInput(BaseModel):
    case_id: str
    # Empty generations are valid evaluation inputs and should be reported as incomplete.
    response: str = Field(max_length=10000)

class EvaluationRunRequest(BaseModel):
    model_name: str = Field(min_length=1, max_length=160)
    mode: Literal["deterministic", "semantic", "hybrid"] = "deterministic"
    dataset_id: int | None = None
    dataset_name: str | None = None
    cases: list[TestCase] | None = None
    outputs: list[EvaluationInput] = Field(min_length=1)

class CompareRequest(BaseModel):
    model_a: str = Field(min_length=1, max_length=160)
    model_b: str = Field(min_length=1, max_length=160)
    mode: Literal["deterministic", "semantic", "hybrid"] = "deterministic"
    dataset_id: int | None = None
    dataset_name: str | None = None
    cases: list[TestCase] | None = None
    outputs_a: list[EvaluationInput] = Field(min_length=1)
    outputs_b: list[EvaluationInput] = Field(min_length=1)

class EvaluationRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    model_name: str
    dataset_id: int | None
    dataset_name: str
    score: float
    evaluation_mode: str
    evaluator_method: str
    summary: dict
    results: list
    created_at: datetime
