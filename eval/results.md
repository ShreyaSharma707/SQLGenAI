# SQLGenAI Evaluation Results

**Status: Not run.** This environment does not have `GROQ_API_KEY` configured, so generated-query accuracy and latency have not been measured. No accuracy or latency figures are reported.

Fixture check: all 30 gold SQL statements executed successfully against the sample database. This is not a measurement of generated-query accuracy.

| Group | Execution accuracy | Validation pass rate | Average request latency | Cache-hit latency |
|---|---:|---:|---:|---:|
| Overall | Not measured | Not measured | Not measured | Not measured |
| Easy | Not measured | Not measured | Not measured | Not measured |
| Medium | Not measured | Not measured | Not measured | Not measured |
| Hard | Not measured | Not measured | Not measured | Not measured |

Set your key locally (do not commit it), then start the service:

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

The evaluator writes measured overall and per-difficulty results to this file.
