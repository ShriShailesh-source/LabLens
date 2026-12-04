"""API integration tests use an isolated in-memory SQLite database."""
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.db import Base, get_db
from app.main import app

engine = create_engine("sqlite://", connect_args={"check_same_thread":False}, poolclass=StaticPool)
TestSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(bind=engine)
def override_db():
    session = TestSession()
    try: yield session
    finally: session.close()
app.dependency_overrides[get_db] = override_db
client = TestClient(app)

def test_health_and_dataset_list():
    assert client.get("/health").json()["status"] == "ok"
    response = client.get("/api/v1/datasets")
    assert response.status_code == 200
    assert len(response.json()[0]["cases"]) >= 20

def test_run_and_read_evaluation():
    case = {"id":"case-1", "input":"Fictional value is 2", "expected_output":"Value is 2", "category":"factual_accuracy", "severity":"low", "criteria":["Value", "2"], "context":"Value=2"}
    response = client.post("/api/v1/evaluations/run", json={"model_name":"test-config", "cases":[case], "outputs":[{"case_id":"case-1", "response":"Value is 2"}]})
    assert response.status_code == 200
    evaluation_id = response.json()["id"]
    assert client.get(f"/api/v1/evaluations/{evaluation_id}").status_code == 200
    assert client.get("/api/v1/dashboard/summary").json()["total_runs"] == 1

def test_unknown_case_returns_validation_error():
    case = {"id":"case-1", "input":"x", "expected_output":"x", "category":"factual_accuracy", "severity":"low", "criteria":["x"]}
    response = client.post("/api/v1/evaluations/run", json={"model_name":"test", "cases":[case], "outputs":[{"case_id":"other", "response":"x"}]})
    assert response.status_code == 422
