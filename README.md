# LabLens

LabLens is a local engineering platform for evaluating and comparing healthcare AI outputs using fictional scenarios. It is not a medical chatbot or a clinical validation product. All automated findings are limited to deterministic text and numeric checks against supplied criteria.

## Project structure

- `backend/app/api` — versioned FastAPI routes
- `backend/app/models` — SQLAlchemy SQLite records
- `backend/app/schemas` — validated Pydantic contracts
- `backend/app/services` — run orchestration and comparison logic
- `backend/app/evaluators` — pluggable evaluator interface and deterministic checks
- `backend/app/datasets` — 20 synthetic starter scenarios
- `backend/tests` — evaluator unit and API integration tests
- `src` — React, TypeScript and Recharts engineering dashboard

## Run locally

### Backend

Requires Python 3.12.

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

Open API docs at `http://localhost:8000/docs`. SQLite database is created at `backend/lablens.db` by default. To use a different location set `LABLENS_DATABASE_URL`.

### Frontend

In another terminal from the repository root:

```powershell
npm install
npm run dev
```

Open `http://localhost:5173`. Set `VITE_API_URL` to change the API base URL (default `http://localhost:8000`).

## API quick reference

- `GET /api/v1/dashboard/summary` — counts, latest run summary, and recent runs
- `GET /api/v1/datasets` / `POST /api/v1/datasets` — inspect and create synthetic datasets
- `POST /api/v1/evaluations/run` — evaluate one output per test case
- `GET /api/v1/evaluations` / `GET /api/v1/evaluations/{id}` — list and inspect runs
- `POST /api/v1/models/compare` — evaluate two configurations on the same dataset and return case-level regressions

An evaluation request can reference the bundled starter dataset by omitting `cases` and `dataset_id`; supply a `model_name` and an `outputs` array with `{ "case_id", "response" }` entries matching every case. For a compact one-case request, include a `cases` array inline.

## Evaluation limitations

The deterministic evaluator checks literal required criteria, expected numeric values, and a narrow set of recommendation phrases. These checks can miss paraphrases and flag benign wording changes. `human_review_required` is conservative and is not a safety certification. There is an abstract evaluator interface for future semantic evaluators, but no LLM judge is configured. Human clinical review remains separate from automated findings. Dataset cases are fictional and must not contain real patient information.

## Tests

```powershell
cd backend
py -3.12 -m pytest
```

The suite covers the bundled dataset, numeric findings, case matching, regression counting, and API persistence routes.
