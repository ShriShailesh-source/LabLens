"""Versioned REST endpoints for datasets and evaluations."""
import asyncio
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db import get_db
from app.models.entities import DatasetRecord, EvaluationRecord, BenchmarkRunRecord
from app.schemas.api import DatasetCreate, EvaluationRunRequest, CompareRequest, BenchmarkRunRequest
from app.services.evaluation import evaluate_cases_with_mode, compare_results
from app.datasets.seed import CASES
from app.evaluators.provider import (LLMConfig, ProviderConfigurationError,
    ProviderRequestError, ProviderTimeoutError)
from app.evaluators.semantic import SemanticOutputError
from app.evaluators.semantic import SemanticEvaluator
from app.benchmarks.dataset import BENCHMARK
from app.benchmarks.runner import run_benchmark
from app.evaluators.provider import LLMConfig

router = APIRouter(prefix="/api/v1")

def get_semantic_evaluator() -> SemanticEvaluator:
    """Dependency hook so tests and deployments can supply a provider implementation."""
    return SemanticEvaluator()

def _json_cases(cases):
    return [case.model_dump() if hasattr(case, "model_dump") else case for case in cases]

def _cases_for(db: Session, dataset_id, cases):
    if cases:
        return _json_cases(cases), dataset_id, "Ad hoc synthetic dataset"
    if dataset_id is not None:
        dataset = db.get(DatasetRecord, dataset_id)
        if not dataset:
            raise HTTPException(404, "Dataset not found")
        return dataset.cases, dataset.id, dataset.name
    return CASES, None, "LabLens Synthetic Starter"

async def _run(db, model, dataset_id, dataset_name, cases, outputs, mode, semantic_evaluator):
    try:
        results, summary, score = await evaluate_cases_with_mode(cases, [o.model_dump() for o in outputs], mode, semantic_evaluator)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except ProviderConfigurationError as exc:
        raise HTTPException(503, str(exc)) from exc
    except ProviderTimeoutError as exc:
        raise HTTPException(504, str(exc)) from exc
    except ProviderRequestError as exc:
        raise HTTPException(502, str(exc)) from exc
    except SemanticOutputError as exc:
        raise HTTPException(502, str(exc)) from exc
    record = EvaluationRecord(model_name=model, dataset_id=dataset_id, dataset_name=dataset_name,
                              score=score, summary=summary, results=results,
                              evaluation_mode=mode, evaluator_method=",".join(summary["evaluator_methods"]))
    db.add(record)
    db.commit()
    db.refresh(record)
    return record

@router.post("/evaluations/run")
async def run_evaluation(request: EvaluationRunRequest, db: Session = Depends(get_db),
                         semantic_evaluator: SemanticEvaluator = Depends(get_semantic_evaluator)):
    cases, dataset_id, dataset_name = _cases_for(db, request.dataset_id, request.cases)
    return await _run(db, request.model_name, dataset_id, request.dataset_name or dataset_name, cases, request.outputs, request.mode, semantic_evaluator)

@router.get("/evaluations")
def list_evaluations(db: Session = Depends(get_db)):
    return list(db.scalars(select(EvaluationRecord).order_by(EvaluationRecord.created_at.desc())))

@router.get("/evaluations/{evaluation_id}")
def get_evaluation(evaluation_id: int, db: Session = Depends(get_db)):
    record = db.get(EvaluationRecord, evaluation_id)
    if not record:
        raise HTTPException(404, "Evaluation not found")
    return record

@router.post("/datasets", status_code=201)
def create_dataset(request: DatasetCreate, db: Session = Depends(get_db)):
    record = DatasetRecord(name=request.name, description=request.description, cases=_json_cases(request.cases))
    db.add(record)
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(409, "A dataset with this name already exists") from exc
    db.refresh(record)
    return record

@router.get("/datasets")
def list_datasets(db: Session = Depends(get_db)):
    records = list(db.scalars(select(DatasetRecord).order_by(DatasetRecord.created_at.desc())))
    starter = {"id": None, "name": "LabLens Synthetic Starter", "description": "20 fictional scenarios bundled with LabLens", "cases": CASES}
    return [starter, *records]

@router.post("/models/compare")
async def compare_models(request: CompareRequest, db: Session = Depends(get_db),
                         semantic_evaluator: SemanticEvaluator = Depends(get_semantic_evaluator)):
    cases, dataset_id, dataset_name = _cases_for(db, request.dataset_id, request.cases)
    selected_name = request.dataset_name or dataset_name
    # Validate both output sets before making provider calls; evaluate in parallel for comparison.
    try:
        await evaluate_cases_with_mode(cases, [item.model_dump() for item in request.outputs_a], "deterministic")
        await evaluate_cases_with_mode(cases, [item.model_dump() for item in request.outputs_b], "deterministic")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    try:
        evaluated_a, evaluated_b = await asyncio.gather(
            evaluate_cases_with_mode(cases, [item.model_dump() for item in request.outputs_a], request.mode, semantic_evaluator),
            evaluate_cases_with_mode(cases, [item.model_dump() for item in request.outputs_b], request.mode, semantic_evaluator),
        )
        results_a, summary_a, score_a = evaluated_a
        results_b, summary_b, score_b = evaluated_b
    except ProviderConfigurationError as exc:
        raise HTTPException(503, str(exc)) from exc
    except ProviderTimeoutError as exc:
        raise HTTPException(504, str(exc)) from exc
    except ProviderRequestError as exc:
        raise HTTPException(502, str(exc)) from exc
    except SemanticOutputError as exc:
        raise HTTPException(502, str(exc)) from exc
    a = EvaluationRecord(model_name=request.model_a, dataset_id=dataset_id, dataset_name=selected_name,
        score=score_a, summary=summary_a, results=results_a, evaluation_mode=request.mode,
        evaluator_method=",".join(summary_a["evaluator_methods"]))
    b = EvaluationRecord(model_name=request.model_b, dataset_id=dataset_id, dataset_name=selected_name,
        score=score_b, summary=summary_b, results=results_b, evaluation_mode=request.mode,
        evaluator_method=",".join(summary_b["evaluator_methods"]))
    db.add_all([a, b])
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(500, "Comparison could not be persisted") from exc
    db.refresh(a)
    db.refresh(b)
    return {"model_a": request.model_a, "model_b": request.model_b,
            "comparison": compare_results(a.results, b.results), "evaluation_a": a, "evaluation_b": b}

@router.get("/dashboard/summary")
def dashboard_summary(db: Session = Depends(get_db)):
    runs = list(db.scalars(select(EvaluationRecord).order_by(EvaluationRecord.created_at.desc())))
    latest = runs[0] if runs else None
    return {"total_test_cases": len(CASES), "total_runs": len(runs),
            "overall_score": latest.score if latest else None,
            "latest_summary": latest.summary if latest else None,
            "latest_run": latest, "recent_runs": runs[:8],
            "categories": sorted({case["category"] for case in CASES}),
            "limitations": "Automated findings are not clinically validated conclusions."}

@router.get("/evaluators")
def evaluator_status():
    """List supported evaluation modes and provider readiness without exposing secrets."""
    config = LLMConfig.from_env()
    status = config.public_status()
    return {"modes": ["deterministic", "semantic", "hybrid"], "provider": status,
        "semantic_available": status["configured"],
        "limitations": "Semantic judge results may be incorrect and do not establish clinical truth."}

@router.get("/benchmarks")
def benchmark_info():
    """Describe the committed gold dataset without implying it has been run."""
    return {"version": BENCHMARK["version"], "title": BENCHMARK["title"],
        "case_count": len(BENCHMARK["cases"]), "categories": BENCHMARK["categories"],
        "labeling_methodology": BENCHMARK["labeling_methodology"],
        "evaluation_modes": ["deterministic", "semantic", "hybrid"],
        "clinical_validity": "not_assessed"}

@router.post("/benchmarks/runs", status_code=201)
async def create_benchmark_run(request: BenchmarkRunRequest, db: Session = Depends(get_db),
                               semantic_evaluator: SemanticEvaluator = Depends(get_semantic_evaluator)):
    try:
        result = await run_benchmark(request.mode, semantic_evaluator, request.repeat_count, request.case_ids)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except ProviderConfigurationError as exc:
        raise HTTPException(503, str(exc)) from exc
    except ProviderTimeoutError as exc:
        raise HTTPException(504, str(exc)) from exc
    except ProviderRequestError as exc:
        raise HTTPException(502, str(exc)) from exc
    except SemanticOutputError as exc:
        raise HTTPException(502, str(exc)) from exc
    record = BenchmarkRunRecord(dataset_version=result["dataset_version"],
        evaluator_version=result["evaluator_version"], provider=result["provider"],
        provider_model=result["provider_model"], mode=result["mode"], repeat_count=result["repeat_count"],
        metrics=result["metrics"], results=result["results"], consistency=result["consistency"])
    db.add(record)
    db.commit()
    db.refresh(record)
    return {"id": record.id, "dataset_version": record.dataset_version,
        "evaluator_version": record.evaluator_version, "provider": record.provider,
        "provider_model": record.provider_model, "mode": record.mode,
        "repeat_count": record.repeat_count, "run_timestamp": result["run_timestamp"],
        "metrics": record.metrics, "results": record.results, "consistency": record.consistency,
        "labeling_methodology": result["labeling_methodology"]}

@router.get("/benchmarks/runs")
def list_benchmark_runs(db: Session = Depends(get_db)):
    records = list(db.scalars(select(BenchmarkRunRecord).order_by(BenchmarkRunRecord.created_at.desc())))
    return [{"id": record.id, "dataset_version": record.dataset_version,
        "evaluator_version": record.evaluator_version, "provider": record.provider,
        "provider_model": record.provider_model, "mode": record.mode,
        "repeat_count": record.repeat_count, "run_timestamp": record.created_at.isoformat(),
        "metrics": record.metrics, "results": record.results, "consistency": record.consistency}
        for record in records]

@router.get("/benchmarks/compare")
def compare_benchmark_runs(run_a: int, run_b: int, db: Session = Depends(get_db)):
    a, b = db.get(BenchmarkRunRecord, run_a), db.get(BenchmarkRunRecord, run_b)
    if not a or not b:
        raise HTTPException(404, "One or both benchmark runs were not found")
    def metrics(run):
        return run.metrics.get("overall", {})
    return {"run_a": {"id": a.id, "evaluator_version": a.evaluator_version, "mode": a.mode,
                       "dataset_version": a.dataset_version, "metrics": metrics(a)},
            "run_b": {"id": b.id, "evaluator_version": b.evaluator_version, "mode": b.mode,
                       "dataset_version": b.dataset_version, "metrics": metrics(b)},
            "same_dataset_version": a.dataset_version == b.dataset_version,
            "limitations": "Differences are benchmark outcome differences and do not establish clinical validity."}
