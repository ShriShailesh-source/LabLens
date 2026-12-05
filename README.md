# LabLens

LabLens is a local engineering platform for evaluating and comparing healthcare AI outputs using fictional scenarios. It is not a medical chatbot or a clinical validation product. Automated findings combine deterministic checks and optional probabilistic semantic judgments against supplied references; neither establishes medical truth.

## Project structure

- `backend/app/api` — versioned FastAPI routes
- `backend/app/models` — SQLAlchemy SQLite records
- `backend/app/schemas` — validated Pydantic contracts
- `backend/app/services` — run orchestration and comparison logic
- `backend/app/evaluators` — pluggable evaluator interface and deterministic checks
- `backend/app/benchmarks` — versioned synthetic gold benchmark, runner, and metrics
- `backend/app/datasets` — 20 synthetic starter scenarios
- `backend/app/benchmarks/data` — 120 human-labelled benchmark cases, dataset v2.1.0
- `backend/tests` — evaluator unit and API integration tests
- `.github/workflows/ci.yml` — backend/frontend tests, production build, and whitespace check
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
uvicorn app.main:app --reload --env-file .env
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

## Evaluator modes

Phase 1.1 deterministic checks remain the default. Phase 2 adds a provider-neutral `SemanticEvaluator` and a `HybridEvaluator` under `backend/app/evaluators/`:

- **Deterministic** checks the supplied criteria and numeric/unit consistency without an LLM.
- **Semantic** asks an LLM judge to assess factual consistency, context adherence, completeness, unsupported claims, numerical consistency, and safety language. Every dimension returns a score, confidence, explanation, and grounded evidence.
- **Hybrid** preserves the deterministic and semantic findings separately, consolidates equivalent findings in the combined list, and never clears a deterministic failure.

For semantic/hybrid mode, LabLens reads provider settings only from the backend environment. Create `backend/.env` from `.env.example` and set:

```dotenv
LLM_API_KEY=replace-with-your-provider-key
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=replace-with-your-model-name
LLM_TIMEOUT_SECONDS=30
```

`LLM_BASE_URL` is optional and defaults to the OpenAI API base URL. `LLM_TIMEOUT_SECONDS` defaults to 30 and is limited to 1–180 seconds. The provider makes at most one retry for transient failures. The key stays in the backend process and is never returned by `/api/v1/evaluators`, logged, persisted, or sent to the frontend. The React UI reports configuration readiness but never requests or displays credentials. If the provider is not configured, semantic/hybrid requests fail clearly with HTTP 503.

### Scores and interpretation

Semantic overall score is the arithmetic mean of the six judge dimension scores. Deterministic case score is 100 for pass and 0 for fail. Hybrid case score is the mean of the semantic overall score and deterministic case score; a hybrid case passes only when both evaluators pass. Run `summary.overall_score` is the mean of case scores (0–100); `pass_rate` remains the share of passing cases. Comparison reports B−A score and dimension differences. These are consistency benchmark metrics against supplied references, not medical truth, safety certification, or clinical validation. Judge output can be wrong; human review remains necessary.

## API quick reference

- `GET /api/v1/dashboard/summary` — counts, latest run summary, and recent runs
- `GET /api/v1/datasets` / `POST /api/v1/datasets` — inspect and create synthetic datasets
- `POST /api/v1/evaluations/run` — evaluate one output per test case
- `GET /api/v1/evaluations` / `GET /api/v1/evaluations/{id}` — list and inspect runs
- `POST /api/v1/models/compare` — evaluate two configurations on the same dataset and return case-level regressions
- `GET /api/v1/evaluators` — list modes and provider readiness without returning secrets

Evaluation and comparison requests accept an optional `mode` of `deterministic`, `semantic`, or `hybrid`; omitting it preserves the deterministic Phase 1.1 behavior. For semantic testing, the API tests use mocked providers and never require credentials. A compact request shape is:

```json
{
  "model_name": "fictional-config-a",
  "mode": "semantic",
  "cases": [{
    "id": "case-1",
    "input": "Fictional marker Q is 4 units.",
    "context": "Marker Q=4 units.",
    "expected_output": "Marker Q is 4 units.",
    "category": "factual_accuracy",
    "severity": "low",
    "criteria": ["Marker Q", "4 units"]
  }],
  "outputs": [{"case_id": "case-1", "response": "Marker Q measures four units."}]
}
```

An evaluation request can reference the bundled starter dataset by omitting `cases` and `dataset_id`; supply a `model_name` and an `outputs` array with `{ "case_id", "response" }` entries matching every case. For a compact one-case request, include a `cases` array inline.

## Evaluation limitations

The deterministic evaluator checks required wording, expected numeric values, common measurement units, unsupported measurement-like claims, and a narrow set of recommendation phrases. Semantic judging is a probabilistic consistency assessment. Prompts treat input, expected output, context, and generated response as untrusted data; evidence quotes must match supplied text. These controls reduce but cannot eliminate judge mistakes or prompt injection. Semantic agreement with an expected output does not prove medical correctness. `human_review_required` is conservative and is not a safety certification. Human clinical review remains separate from automated findings. Dataset cases must be fictional and must not contain real patient information. Do not send real patient data to an external provider.

## Tests

```powershell
python -m pytest
```

The backend suite covers Phase 1.1 deterministic cases, semantic schema validation, provider timeouts/configuration, prompt injection, migration preservation, endpoint modes, persistence, comparison, and hybrid failure preservation. All LLM provider calls in tests are mocked. `npm test` runs frontend mode/config/result/comparison rendering tests, the TypeScript check, and the production Vite build.

## Phase 2.1 evaluator benchmark

The committed benchmark is `backend/app/benchmarks/data/lablens_benchmark_v1.json`, dataset version `2.1.0`, containing 120 unique fictional cases (12 each across ten categories). The reproducible fixture generator is `backend/app/benchmarks/generate_dataset.py`. Every record includes synthetic input, supplied context, expected output, generated response, explicit expected finding types, expected pass/fail, relevant semantic dimensions, and severity. Examples use fictional markers and arbitrary units only; they contain no patient records or clinical recommendations.

### Labelling methodology

Cases were authored from deterministic templates and individually assigned expected outcomes by comparing each generated response to its supplied context and expected output. `expected_findings` lists finding types required for that case; an empty list means no finding is required. The benchmark does not infer an unlisted false negative from absence alone. Labels test evaluator behavior against the written synthetic reference; they are not medical facts. The generator, labels, and dataset version are committed together so changes can be reviewed and versioned.

### Run locally

Start the backend and React app as described above, open **Benchmarking**, select deterministic, semantic, or hybrid mode, choose an optional repeat count (1–20), and optionally enter comma-separated case IDs to repeat selected semantic cases. Deterministic mode requires no provider setup. Semantic and hybrid modes require backend provider environment variables and incur provider usage. Automated tests use mocked providers and make no live model calls.

From the backend folder, run the deterministic benchmark directly:

```powershell
python -c "import asyncio; from app.benchmarks.runner import run_benchmark; print(asyncio.run(run_benchmark('deterministic'))['metrics'])"
```

The API provides `GET /api/v1/benchmarks` for dataset metadata, `POST /api/v1/benchmarks/runs` to execute and persist a run, `GET /api/v1/benchmarks/runs` to inspect stored runs, and `GET /api/v1/benchmarks/compare?run_a=1&run_b=2` to compare recorded evaluator versions. A run stores dataset and evaluator version, provider/model identifier, mode, timestamp, per-case outcomes, human labels, metrics, and repeat summaries in SQLite. No benchmark outcome appears until a run is executed.

### Metric definitions and interpretation

Pass/fail metrics use **failure** as the positive class: true positive is a correctly detected expected failure; false positive is a passing case incorrectly failed; false negative is an expected failure incorrectly passed; true negative is a correctly passing case. Accuracy is `(TP+TN)/N`, precision is `TP/(TP+FP)`, recall is `TP/(TP+FN)`, F1 is the harmonic mean of precision and recall, false-positive rate is `FP/(FP+TN)`, and false-negative rate is `FN/(FN+TP)`. Zero denominators and empty datasets produce `0` rates. The dashboard shows macro means across categories and finding-level micro metrics. Finding-level false negatives are counted only when the gold case explicitly requires that finding type; the benchmark's fixed label vocabulary also lets unlisted evaluator findings count as false positives.

Repeated runs use population standard deviation, min/max score range, Jaccard agreement over normalized finding sets, and the share of runs matching the first run's pass/fail outcome. Repeated outputs describe stability, not correctness. The first run per case supplies the pass/fail confusion matrix so repeats do not inflate the number of independent examples.

Interpret four dimensions separately: test/software correctness says the implementation follows its specification; human-label agreement says the evaluator matches this synthetic benchmark; repeated-run consistency says outputs are stable; clinical validity is **not assessed**. Agreement and consistency are not clinical evidence. The benchmark is small, templated, language- and provider-dependent, and its labels reflect only the fictional references. The semantic judge may be wrong, and version comparisons are meaningful only when dataset version, evaluation mode, run conditions, and labels are considered. LabLens does not claim evaluator accuracy until an actual benchmark run is performed.

### CI

GitHub Actions runs backend pytest, frontend Vitest, TypeScript checking, production Vite build, and a whitespace check on pushes and pull requests. CI does not require LLM credentials and its provider tests are mocked.
