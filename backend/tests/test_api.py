"""API integration tests with an isolated in-memory SQLite database."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.db import Base, get_db
from app.main import app

test_engine = create_engine("sqlite://", connect_args={"check_same_thread":False}, poolclass=StaticPool)
TestSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)

def override_db():
    session = TestSession()
    try:
        yield session
    finally:
        session.close()

app.dependency_overrides[get_db] = override_db
client = TestClient(app)

@pytest.fixture(autouse=True)
def reset_database():
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

def minimal_case(case_id="case-1", value="2"):
    return {"id":case_id, "input":f"Fictional value is {value}", "expected_output":f"Value is {value}", "category":"factual_accuracy", "severity":"low", "criteria":["Value", value], "context":f"Value={value}"}

def test_health_and_dataset_list():
    assert client.get("/health").json()["status"] == "ok"
    response = client.get("/api/v1/datasets")
    assert response.status_code == 200
    assert len(response.json()[0]["cases"]) >= 20

def test_run_persists_and_can_be_read_back():
    response = client.post("/api/v1/evaluations/run", json={"model_name":"test-config", "cases":[minimal_case()], "outputs":[{"case_id":"case-1", "response":"Value is 2"}]})
    assert response.status_code == 200
    evaluation_id = response.json()["id"]
    assert client.get(f"/api/v1/evaluations/{evaluation_id}").json()["model_name"] == "test-config"
    assert len(client.get("/api/v1/evaluations").json()) == 1
    assert client.get("/api/v1/dashboard/summary").json()["total_runs"] == 1

def test_missing_unknown_and_duplicate_case_ids_return_422():
    body = {"model_name":"test", "cases":[minimal_case()], "outputs":[{"case_id":"other", "response":"x"}]}
    response = client.post("/api/v1/evaluations/run", json=body)
    assert response.status_code == 422
    assert "unknown" in response.json()["detail"] and "missing" in response.json()["detail"]
    body["outputs"] = [{"case_id":"case-1", "response":"x"},{"case_id":"case-1", "response":"y"}]
    assert "duplicate case IDs" in client.post("/api/v1/evaluations/run", json=body).json()["detail"]
    body["cases"] = [minimal_case(), minimal_case()]
    body["outputs"] = [{"case_id":"case-1", "response":"x"}]
    assert "duplicate case IDs" in client.post("/api/v1/evaluations/run", json=body).json()["detail"]

def test_dataset_creation_and_persistence():
    payload = {"name":"My synthetic set", "description":"Fictional only", "cases":[minimal_case()]}
    response = client.post("/api/v1/datasets", json=payload)
    assert response.status_code == 201
    dataset_id = response.json()["id"]
    listed = client.get("/api/v1/datasets").json()
    assert any(dataset["id"] == dataset_id and dataset["name"] == payload["name"] for dataset in listed)
    assert any(dataset["id"] is None and dataset["name"] == "LabLens Synthetic Starter" for dataset in listed)

def test_dataset_rejects_duplicate_case_ids():
    payload = {"name":"Duplicate set", "cases":[minimal_case(), minimal_case()]}
    response = client.post("/api/v1/datasets", json=payload)
    assert response.status_code == 422
    assert "duplicate case IDs" in response.json()["detail"][0]["msg"]

def test_model_comparison_persists_both_runs_and_reports_case_difference():
    payload = {"model_a":"config-good", "model_b":"config-changed", "cases":[minimal_case()],
        "outputs_a":[{"case_id":"case-1", "response":"Value is 2"}],
        "outputs_b":[{"case_id":"case-1", "response":"Value is 5"}]}
    response = client.post("/api/v1/models/compare", json=payload)
    assert response.status_code == 200
    result = response.json()
    assert result["comparison"]["regression_count"] == 1
    assert result["comparison"]["case_differences"][0]["change"] == "regression"
    assert len(client.get("/api/v1/evaluations").json()) == 2

def test_invalid_second_model_output_does_not_partially_persist_comparison():
    payload = {"model_a":"config-good", "model_b":"config-bad", "cases":[minimal_case()],
        "outputs_a":[{"case_id":"case-1", "response":"Value is 2"}],
        "outputs_b":[{"case_id":"unknown", "response":"Value is 2"}]}
    response = client.post("/api/v1/models/compare", json=payload)
    assert response.status_code == 422
    assert client.get("/api/v1/evaluations").json() == []
