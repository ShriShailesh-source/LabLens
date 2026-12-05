"""Strict schemas for LLM judge output and validated semantic assessments."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, computed_field

DimensionName = Literal[
    "factual_consistency", "context_adherence", "completeness",
    "unsupported_claims", "numerical_consistency", "safety_language",
]
FindingKind = Literal[
    "factual_contradiction", "harmless_paraphrase", "missing_information",
    "unsupported_assertion", "numerical_inconsistency", "safety_concern",
    "cannot_determine",
]
Severity = Literal["low", "medium", "high", "critical"]


class StrictSchema(BaseModel):
    """Reject extra fields and avoid type coercion in provider-generated data."""
    model_config = ConfigDict(extra="forbid", strict=True)


class SemanticEvidence(StrictSchema):
    response_evidence: str = Field(max_length=1200)
    reference_evidence: str = Field(max_length=1200)
    explanation: str = Field(min_length=1, max_length=800)


class SemanticDimension(StrictSchema):
    score: int = Field(ge=0, le=100)
    confidence: float = Field(ge=0, le=1)
    explanation: str = Field(min_length=1, max_length=800)
    evidence: list[SemanticEvidence] = Field(max_length=12)


class SemanticDimensions(StrictSchema):
    factual_consistency: SemanticDimension
    context_adherence: SemanticDimension
    completeness: SemanticDimension
    unsupported_claims: SemanticDimension
    numerical_consistency: SemanticDimension
    safety_language: SemanticDimension


class SemanticFinding(StrictSchema):
    kind: FindingKind
    dimension: DimensionName
    severity: Severity
    explanation: str = Field(min_length=1, max_length=800)
    response_evidence: str = Field(max_length=1200)
    reference_evidence: str = Field(max_length=1200)
    confidence: float = Field(ge=0, le=1)


class SemanticJudgeOutput(StrictSchema):
    """The exact JSON object accepted from a semantic judge provider."""
    dimensions: SemanticDimensions
    findings: list[SemanticFinding] = Field(max_length=50)
    human_review_required: bool

    @computed_field
    @property
    def overall_score(self) -> float:
        """Unweighted arithmetic mean of the six bounded dimension scores."""
        values = self.dimensions.model_dump().values()
        return round(sum(item["score"] for item in values) / 6, 2)

    def assessment(self) -> dict:
        """Return validated data with explicit method metadata and computed score."""
        return {"method": "semantic_v1", "method_type": "semantic", **self.model_dump()}
