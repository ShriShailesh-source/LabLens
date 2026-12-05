"""Database setup for local SQLite storage."""
import os
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = os.getenv("LABLENS_DATABASE_URL", "sqlite:///./lablens.db")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

class Base(DeclarativeBase):
    """Base for persisted entities."""

def get_db():
    """Yield a database session and always close it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def migrate_evaluation_schema(target_engine=engine) -> None:
    """Add Phase 2 metadata columns to existing SQLite databases without dropping rows."""
    inspector = inspect(target_engine)
    if "evaluations" not in inspector.get_table_names():
        return
    existing = {column["name"] for column in inspector.get_columns("evaluations")}
    additions = {
        "evaluation_mode": "VARCHAR(20) NOT NULL DEFAULT 'deterministic'",
        "evaluator_method": "VARCHAR(80) NOT NULL DEFAULT 'deterministic_v2'",
    }
    with target_engine.begin() as connection:
        for name, definition in additions.items():
            if name not in existing:
                connection.exec_driver_sql(f"ALTER TABLE evaluations ADD COLUMN {name} {definition}")
