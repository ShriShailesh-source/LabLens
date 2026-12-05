"""LabLens FastAPI entry point."""
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.db import Base, engine, migrate_evaluation_schema
from app.api.routes import router

Base.metadata.create_all(bind=engine)
migrate_evaluation_schema(engine)
app = FastAPI(title="LabLens Evaluation API", version="0.1.0",
              description="Synthetic healthcare AI reliability evaluation. Automated results do not establish medical truth.")
origins = os.getenv("LABLENS_CORS_ORIGINS", "http://localhost:5173").split(",")
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(router)

@app.get("/health")
def health():
    """Liveness endpoint."""
    return {"status": "ok", "service": "LabLens"}
