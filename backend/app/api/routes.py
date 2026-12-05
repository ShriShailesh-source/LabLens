"""Versioned REST endpoints for datasets and evaluations."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db import get_db
from app.models.entities import DatasetRecord, EvaluationRecord
from app.schemas.api import DatasetCreate, EvaluationRunRequest, CompareRequest
from app.services.evaluation import evaluate_cases, compare_results
from app.datasets.seed import CASES

router = APIRouter(prefix="/api/v1")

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

def _run(db, model, dataset_id, dataset_name, cases, outputs):
    try:
        results, summary, score = evaluate_cases(cases, [o.model_dump() for o in outputs])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    record = EvaluationRecord(model_name=model, dataset_id=dataset_id, dataset_name=dataset_name,
                              score=score, summary=summary, results=results)
    db.add(record)
    db.commit()
    db.refresh(record)
    return record

@router.post("/evaluations/run")
def run_evaluation(request: EvaluationRunRequest, db: Session = Depends(get_db)):
    cases, dataset_id, dataset_name = _cases_for(db, request.dataset_id, request.cases)
    return _run(db, request.model_name, dataset_id, request.dataset_name or dataset_name, cases, request.outputs)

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
def compare_models(request: CompareRequest, db: Session = Depends(get_db)):
    cases, dataset_id, dataset_name = _cases_for(db, request.dataset_id, request.cases)
    try:
        results_a, summary_a, score_a = evaluate_cases(cases, [item.model_dump() for item in request.outputs_a])
        results_b, summary_b, score_b = evaluate_cases(cases, [item.model_dump() for item in request.outputs_b])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    selected_name = request.dataset_name or dataset_name
    a = EvaluationRecord(model_name=request.model_a, dataset_id=dataset_id, dataset_name=selected_name,
        score=score_a, summary=summary_a, results=results_a)
    b = EvaluationRecord(model_name=request.model_b, dataset_id=dataset_id, dataset_name=selected_name,
        score=score_b, summary=summary_b, results=results_b)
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
