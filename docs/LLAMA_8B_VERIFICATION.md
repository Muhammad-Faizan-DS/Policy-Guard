# Llama explainer follow-up — 30 October 2026

**4–5 November update:** a fresh extractive-v4 run passed 9/9 (`blocker_evidence/llama8b-nov04.json`). The configured explainer now selects `llama3.1:8b`, 4096 context / 256 output tokens. Quality is verified only for these development examples. The new run remains slower than the target; see `PENDING_BLOCKERS.md`. The original report and measurements below remain historical and are not overwritten.

The installed `llama3.1:8b` candidate passed **4/4 unchanged bus-v2 baseline requests** and **9/9 requests in the separately developed extractive-v4 suite**. This resolves the small-fixture quality comparison in favor of 8B, not general chat reliability or final system readiness. No production model mapping has changed yet.

## Preserved experiments

| Model / prompt | Accepted requests | Evidence |
| --- | ---: | --- |
| Llama 3B / extractive-v1 | 2/9 | `pilot_evidence/explainer-grounding-335be429.json` |
| Llama 3B / extractive-v2 | 0/9 | `pilot_evidence/explainer-grounding-ced45123.json` |
| Llama 3B / extractive-v3 | 0/9 | `pilot_evidence/explainer-grounding-fee812df.json` |
| Llama 3B / extractive-v4 | 8/9 | `pilot_evidence/explainer-grounding-284d1f23.json` |
| Llama 8B / extractive-v4 | 9/9 | `pilot_evidence/explainer-grounding-0743da56.json` |
| Llama 8B / unchanged bus-v2 | 4/4 | `pilot_evidence/hybrid-explainer-8b-431b5ebd.json` |

An initial attempt made zero inference requests because Ollama was stopped; that failure is preserved separately in `explainer-grounding-d7ad3bc4.json`. Previous 1B/3B baseline traces remain unchanged.

Extractive-v1 asked for quotes and a relationship, but 3B incorrectly chose unspecified for explicit deadlines. V2 defined labels, exposing reversed comparisons and overly strict metadata-prefix matching. V3 used plain longer/shorter labels and accepted either the whole source or its complete substantive text, including every qualification; 3B then invented citation labels. V4 restricts citation IDs to the actual authorized source list. It does not constrain or inject expected numeric values/relationships. The independent validator still checks source binding, complete quoted clauses and the comparison. 3B's remaining error reverses the 90-minute policy / 30-minute contract comparison. 8B passed those checks and its recorded quotes/relationships agree with the supplied fictional sources.

The suite repeats the original bus example four times, then tests five distinct development examples: different deadlines, reversed strictness, equal deadlines, an absent contract deadline and hotel hours. It is not held-out evaluation. Extractive output is source quotation plus a relationship label; it is not evidence that arbitrary fluent explanations are correct. Runtime authorization and broader citation-support validation remain required.

## Actual model and timing

Actual model: `llama3.1:8b`; installed digest `46e0c10c039e019119339687c3c1757cc81b9da49709a3b3924863ba87ca666e`. The baseline recorded a loaded size of 5,313,983,937 bytes. License notice was retained by the existing pilot runner under `docs/model_licenses/`.

The unchanged 2,048-context / 128-output-token baseline took 60.41 seconds cold and 17.44, 16.53, 16.51 seconds warm. The extractive-v4 4,096-context / 256-output-token experiment took 72.88 seconds cold, 24.38–25.20 seconds for repeated warm bus requests, and 37.05–55.85 seconds for the five additional cases. These observations exceed the proposed 15-second short-answer target. They were collected during development, sometimes alongside tests/dependency work; they are not the required isolated performance benchmark or a p95 estimate. Quality improved at a material CPU latency/memory cost.

The later read-only inventory at 15:37 PKT found Ollama unavailable and the previous home embedding cache absent, with approximately 25 GB free on C:. Earlier successful traces remain valid historical measurements; they do not prove a service is currently online. Startup/readiness checks must reflect the current state.

## Reproduce

```powershell
.\venv\Scripts\python.exe scripts/pilot_explainer_grounding.py --model llama3.1:8b
.\venv\Scripts\python.exe scripts/pilot.py --role explainer --candidate-model llama3.1:8b
```

Each writes a new trace and unloads only its own model. No Groq calls, paid provider or model download is involved. The source-grounding validator regressions plus existing pilot tooling were rerun after the 8B CLI extension: **47 passed**, 4.10 seconds (`logs/v3-phase00/followup-tooling-tests.txt`). Full offline workflow, adversarial chat evaluation and the actual five-model application lifecycle remain unverified.
