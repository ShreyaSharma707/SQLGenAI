# SQLGenAI

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://python.org)
[![Flask](https://img.shields.io/badge/Flask-3.0+-white.svg)](https://flask.palletsprojects.com)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

![SQLGenAI Cover](./assets/Screenshot_19-4-2026_202659_127.0.0.1.jpeg)

SQLGenAI converts natural-language questions into SQL using the Groq API. It validates generated queries with sqlglot and can optionally execute them, read-only, against a small sample SQLite database.

## Features

- Generate SQL for PostgreSQL, MySQL, and SQLite.
- Add the user's schema and selected dialect to the model prompt.
- Parse and reject invalid, multi-statement, and non-SELECT SQL.
- Retry generation once with validation or sample-execution errors as feedback.
- Optionally preview up to 100 rows from a read-only sample SQLite database.
- Cache successful responses; apply Flask-Limiter request limits.
- Evaluate result-set accuracy on 30 curated questions.
- Run locally, with Docker, or from the included Render blueprint.

## Tech stack

- **Backend:** Flask, Groq SDK, Pydantic, Flask-Limiter
- **SQL validation and execution:** sqlglot, SQLite
- **Caching:** Redis when configured; otherwise in-process cache
- **Frontend:** Vanilla JavaScript and CSS
- **Model:** `GROQ_MODEL`, default `llama-3.1-8b-instant`
- **CI:** GitHub Actions with an 80% backend coverage threshold

## Project structure

```text
SQLGenAI/
├── app.py
├── assets/
│   └── Screenshot_19-4-2026_202659_127.0.0.1.jpeg
├── backend/
│   ├── app.py
│   ├── middleware/
│   │   ├── auth.py
│   │   └── rate_limit.py
│   ├── models/schemas.py
│   ├── routes/generate.py
│   ├── services/
│   │   ├── ai_service.py
│   │   ├── cache.py
│   │   ├── execution.py
│   │   ├── prompts.py
│   │   ├── sample_db.py
│   │   └── sql_validator.py
│   └── utils/logger.py
├── eval/
│   ├── dataset.json
│   ├── sample.db
│   ├── results.md
│   └── run_eval.py
├── tests/
│   ├── test_ai_service.py
│   ├── test_api.py
│   ├── test_auth.py
│   ├── test_cache.py
│   ├── test_eval.py
│   ├── test_execution.py
│   ├── test_schemas.py
│   └── test_sql_validator.py
├── templates/index.html
├── .github/workflows/ci.yml
├── .env.example
├── .gitignore
├── .dockerignore
├── LICENSE
├── README.md
├── render.yaml
├── Dockerfile
├── docker-compose.yml
├── pytest.ini
├── requirements.txt
└── kubernetes/deployment.yaml (experimental, unvalidated)
```

## Quick start

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Configure `GROQ_API_KEY` in the server environment or local `.env` file. It is never
entered in or sent from the web UI. The local app is public by default.

```powershell
python app.py
```

The service listens on `http://127.0.0.1:5000`.

### Docker

```powershell
docker build -t sqlgenai .
docker-compose up
```

### Render

The repository includes [`render.yaml`](./render.yaml). Create a Render Blueprint from the repository, review the proposed `sqlgenai-demo` web service, and configure `GROQ_API_KEY` as a secret environment variable. The blueprint sets `REQUIRE_AUTH=false` for the public demo and includes `/health` as its health-check path. Configure a managed Redis service and `REDIS_URL` if shared cache persistence is needed.

## Configuration

| Variable | Description | Default |
|---|---|---|
| `GROQ_API_KEY` | Groq API credential | Required |
| `GROQ_MODEL` | Groq chat model | `llama-3.1-8b-instant` |
| `REDIS_URL` | Redis connection URL | `simple://localhost` |
| `REQUIRE_AUTH` | Require the `X-API-Key` header | `true` |
| `API_KEY` | Single accepted API key when auth is enabled | Configure it |

## API

### `POST /api/v1/generate`

Request:

```json
{
  "question": "Which customers spent the most?",
  "schema": "customers(id, name), orders(id, customer_id, total)",
  "dialect": "sqlite",
  "execute": false
}
```

`question` is required. `schema` is optional. `dialect` must be `postgresql`, `mysql`, or `sqlite`. Set `execute` to `true` to run a query against the bundled sample database.

Response:

```json
{
  "success": true,
  "data": {
    "sql": "SELECT name FROM customers",
    "explanation": [],
    "tables_used": [],
    "complexity": "unknown",
    "warnings": []
  },
  "validation": {
    "valid": true,
    "errors": []
  },
  "cached": false
}
```

When `execute` is true, the response also includes `execution` with `success`, result `columns` and `rows`, the applied `row_limit`, and `truncated` status (or an error). Execution is limited to two seconds and 100 rows. Validation failures also appear in `validation.errors`; SQL validation or requested execution failures trigger one correction attempt.

Other routes: `GET /` serves the UI and `GET /health` reports application status and whether AI/cache configuration is present; it does not probe upstream service reachability.

When `REQUIRE_AUTH=true`, send `X-API-Key: <API_KEY>`. Query-string API keys are not accepted. Setting `REQUIRE_AUTH=false` intentionally makes the endpoint public; a supplied incorrect key is still rejected.

## Evaluation

The 30-question benchmark in [`eval/dataset.json`](./eval/dataset.json) spans easy, medium, and hard queries and includes joins, grouping, subqueries, and date filters. It compares generated and gold query result sets, rather than SQL strings, on the sample database. The harness reports execution accuracy overall and by difficulty, validation pass rate, average request latency (including generation and optional execution), and confirmed cache-hit latency.

**No benchmark measurements are claimed yet.** The current environment did not have `GROQ_API_KEY` configured, so generated-query accuracy and latency could not be measured. See [`eval/results.md`](./eval/results.md) for the status and exact commands. The table shows the current unmeasured status:

| Group | Execution accuracy | Validation pass rate | Average request latency | Cache-hit latency |
|---|---:|---:|---:|---:|
| Overall | Not measured | Not measured | Not measured | Not measured |
| Easy | Not measured | Not measured | Not measured | Not measured |
| Medium | Not measured | Not measured | Not measured | Not measured |
| Hard | Not measured | Not measured | Not measured | Not measured |

```powershell
$env:GROQ_API_KEY = "your-groq-api-key"
$env:API_KEY = "local-eval-key"
$env:REQUIRE_AUTH = "true"
python -m backend.services.sample_db
python app.py
```

In another terminal:

```powershell
$env:API_KEY = "local-eval-key"
python eval/run_eval.py --url http://127.0.0.1:5000
```

The evaluator overwrites `eval/results.md` with measured figures when the run completes.

### Failure analysis

Pending a live model evaluation. The evaluator will group failed cases as API errors, validation rejections, execution errors, or result mismatches, and include each failed question, generated SQL, gold SQL, and reason. No model failure counts are claimed until that run completes.

## Architecture

```mermaid
flowchart LR
    Client --> FlaskAPI[Flask API]
    FlaskAPI --> Cache[Redis or local cache]
    FlaskAPI --> Prompt[Prompt builder]
    Prompt --> Groq[Groq API]
    Groq --> Validator[sqlglot validator]
    Validator -->|optional execution| SQLite[Read-only sample SQLite DB]
    Validator --> Response[JSON response with validation]
    SQLite --> Response
```

## Limitations

- SQL parsing validates syntax and statement type, not whether a query answers the question correctly or respects every user-provided schema constraint.
- Optional execution targets only the bundled SQLite sample database; it does not connect to user databases or execute against PostgreSQL/MySQL.
- Timeout and row limits bound the preview, but results on this small dataset do not predict production performance.
- Model output and measured accuracy may vary with the configured Groq model and API behavior.
- System instructions and SQL validation reduce prompt-injection risk but cannot guarantee that a model will follow instructions. Never execute generated SQL against a sensitive database without additional controls.
- Rate limits use an in-memory per-IP store and are not shared across Gunicorn workers or service instances.
- The curated 30-question benchmark is a starting point, not a substitute for a representative domain-specific evaluation set.
- The Kubernetes manifest is experimental and has not been validated against a live cluster.

## Tests and CI

Run tests and enforce the backend coverage threshold locally:

```powershell
pytest --cov=backend --cov-report=term --cov-fail-under=80
```

Latest clean pinned-environment audit run: **64 tests passed; 93% backend coverage**. No tests were skipped. All 30 gold SQL statements also executed successfully against the sample database; this validates the benchmark fixtures, not generated-query accuracy. GitHub Actions is configured to run tests and build the Docker image without requiring Docker Hub credentials on pull requests.

## License

MIT
