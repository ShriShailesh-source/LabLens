"""The Phase 2 metadata migration preserves existing SQLite evaluation rows."""
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool
from app.db import migrate_evaluation_schema

def test_legacy_evaluation_table_is_extended_without_losing_records():
    engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE evaluations (id INTEGER PRIMARY KEY, model_name VARCHAR(160) NOT NULL, dataset_id INTEGER, dataset_name VARCHAR(160) NOT NULL, score FLOAT NOT NULL, summary JSON NOT NULL, results JSON NOT NULL, created_at DATETIME NOT NULL)")
        connection.execute(text("INSERT INTO evaluations (id,model_name,dataset_name,score,summary,results,created_at) VALUES (1,'legacy','starter',0.5,'{}','[]','2026-12-05 00:00:00')"))
    migrate_evaluation_schema(engine)
    with engine.connect() as connection:
        row=connection.execute(text("SELECT model_name,evaluation_mode,evaluator_method FROM evaluations WHERE id=1")).one()
    assert row==("legacy","deterministic","deterministic_v2")
    engine.dispose()
