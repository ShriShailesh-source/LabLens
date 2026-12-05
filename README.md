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

### Run an evaluation from the UI

Choose **New evaluation**, select a dataset, enter a model/configuration name, and enter one output per case. **Populate expected outputs** fills each field with the reference text so you can smoke-test the workflow without an external model API; edit outputs to simulate different model behavior. Submitting shows field-level results immediately and saves the run to SQLite.

### Compare configurations from the UI

Choose **Model comparison**, select one shared dataset, name configurations A and B, then supply each output in the paired fields. The expected-output and copy actions make local smoke checks easier. Submitting persists both runs and shows pass rates, regressions, improvements, and case-level differences.

## API quick reference

- `GET /api/v1/dashboard/summary` — counts, latest run summary, and recent runs
- `GET /api/v1/datasets` / `POST /api/v1/datasets` — inspect and create synthetic datasets
- `POST /api/v1/evaluations/run` — evaluate one output per test case
- `GET /api/v1/evaluations` / `GET /api/v1/evaluations/{id}` — list and inspect runs
- `POST /api/v1/models/compare` — evaluate two configurations on the same dataset and return case-level regressions

An evaluation request can reference the bundled starter dataset by omitting `cases` and `dataset_id`; supply a `model_name` and an `outputs` array with `{ "case_id", "response" }` entries matching every case. For a compact one-case request, include a `cases` array inline.

## Evaluation limitations

The deterministic evaluator checks required wording, expected numeric values, common measurement units, unsupported measurement-like claims, and a narrow set of recommendation phrases. Decimal formatting is normalized; unit changes, missing values, and likely context contradictions are surfaced with evidence. These checks can miss paraphrases and may flag wording changes. `human_review_required` is conservative and is not a safety certification. Findings are deterministic checks, not semantic judgments. There is an abstract evaluator interface for future semantic evaluators, but no LLM judge is configured. Human clinical review remains separate from automated findings. Dataset cases are fictional and must not contain real patient information.

## Tests

```powershell
python -m pytest
```

The suite covers the bundled dataset, numeric value and unit edge cases, case ID validation, regression counting, and API persistence routes. `npm test` runs the TypeScript check and production Vite build.
