# Phase 08 evaluation report

**All 30 fictional scenarios were scored on 24 November 2026.** The frozen held-out Auditor matched the author label on 15/17 findings, the Critic on 12/17 and the single-model baseline on 1/17. One further held-out scenario tested an unsupported operational question. The comparison covers 12 development cases in four bundles and 18 held-out cases in six bundles. The labels have no independent human review. These results describe this corpus only.

The frozen runner in `scripts/run_evaluation_v1.py` compares three variants on the same selected fictional bundle evidence and per-role budgets. There are three scenarios per bundle, so per-case observations within one bundle are correlated and are not 30 independent document samples. No confidence intervals or population-level generalization are claimed.

- `five_model`: configured extractor, auditor, critic, optional repair writer, and explainer roles.
- `single_model_baseline` uses local `llama3.1:8b` with the Auditor prompt and budget on classification cases. On unsupported operational questions it uses the Explainer prompt and budget. Extraction, critique and repair are outside this baseline's scope.
- `no_critic_ablation`: the five-role flow without the Critic generation; other role prompts, evidence and budgets are held fixed.

## Metric definitions

- **Finding classification:** exact match to the author label, with one-versus-rest TP/FP/FN, precision and recall reported for each class. Invalid or absent classifications count as incorrect in the applicable denominator.
- **Extraction:** mean per-run exact-quote precision and recall against the policy requirements in that document bundle. This measures exact text matches, not legal completeness.
- **Citation support** is the share of quotes in validated answers that match their cited source exactly. The validator rejects invented spans before scoring. Read this measure alongside invalid-stage counts and expected-quote recall. A matching span by itself cannot establish that the answer's conclusion follows from the evidence.
- **Abstention** compares the validated answer's `insufficient` flag with the scenario label. Each split's evidence lists how many answers were attempted, scored and correct. Invalid or missing answers reduce coverage. Only unsupported operational questions request an answer from the single-model baseline.
- **Revision:** a required revision must cite an exact original contract span and include the expected replacement term. Cases without a required revision, or variants without a repair stage, are not scored for revision quality.
- **Latency:** per-generation-call p50/p95 and full variant wall-time p95. Call time excludes model-catalog lookup and configured provider pacing; wall time includes the complete variant stages and waits. It is not a Phase 07 benchmark.

Invalid schema/evidence results, provider errors and missing outputs remain in raw per-case files and count as failures; they are not silently removed. Exact model IDs, prompt/input hashes, budgets, token usage, timing, validated output/raw model output and error codes are recorded locally under ignored `logs/v3-phase08/`. Those raw synthetic traces are reproducible review evidence, not project source assets.

## Frozen-run results

### Development split — 12/12 cases

These are development results, not final test results. `classification_cases=11` because one scenario asks for an unsupported operational fact and has no finding-class label. Labels were author-written and not independently human-reviewed.

| Variant | Finding accuracy | Critic accuracy | Extraction exact P/R | Citation support | Abstention | Revision quality | Model-call p50/p95 | Scenario wall p95 | Invalid stages |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Five-role, Critic prompt v3 | 10/11 (90.9%) | 8/11 (72.7%) | 91.7% / 100% (12 cases) | 63/63 (100%, 11 cases) | 12/12 (100%) | 5/5 (100%) | 37.37 / 64.53 s | 160.11 s | 0 |
| Single-model Llama 3.1 8B audit | 2/11 (18.2%) | N/A | N/A | 10/10 (100%, 10 cases) | 0/1 | N/A | 63.21 / 69.88 s | 69.89 s | 2 |
| No-Critic ablation | 10/11 (90.9%) | N/A | 91.7% / 100% (12 cases) | 42/42 (100%, 12 cases) | 11/12 (91.7%) | 5/5 (100%) | 36.39 / 80.24 s | 133.79 s | 0 |

The Critic's development precision and recall were 83.3% and 100% for aligned findings, and 60% and 100% for conflicts. It missed both missing-deadline cases and the one unclear case. The Auditor scored 10/11 in both variants. In this harness the Auditor and Critic independently classify the supplied target requirement against a fixed contract. The Writer receives the fixture's review decision. The ablation measures the cost and independent judgment of the extra stage. Retrieval errors, finding reconciliation, human approval and adopted revisions are exercised in the separate browser lifecycle.

The five-role development wall p95 of 160.11 seconds combines the original runs with the measured replacement Critic times. The original full runs had wall p95 of 161.24 seconds. The held-out variants use elapsed wall times from their own runs. These host observations include other verification work and are separate from the controlled Phase 07 performance measurements.

After the initial development run showed 3/11 Critic agreement, a decision-order clarification was applied only to the development prompt and Critic was rerun on 11 classifiable development cases. The final development candidate is prompt v3. Earlier v1/v2 attempts and harness failures remain in the ignored raw log directory; the summary selects the latest terminal per-case result. No held-out case was used for these changes. Exact per-class TP/FP/FN counts, actual model IDs and call totals are in `logs/v3-phase08/summary-development-final.json` and the per-case raw JSON files.

### Held-out split — 18/18 cases

Each of the 18 cases has a score for all three variants. Seventeen cases passed all stage validations. On H07-S02 the no-Critic Explainer supplied an invalid source or quote. That response was rejected and the case recorded as partial. No held-out failure was rerun to improve a score.

| Variant | Finding accuracy | Critic accuracy | Extraction exact P/R | Supported emitted quotes | Expected quotes found | Abstention correct / attempted | Model-call p50 / p95 | Variant wall p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Configured multi-role flow | 15/17 (88.2%) | 12/17 (70.6%) | 94.4% / 100% | 98/98 | 33/33 | 18/18 | 32.78 / 76.82 s | 179.27 s |
| Single-model Llama 3.1 8B | 1/17 (5.9%) | — | — | 17/17 | 17/33 | 1/1 | 56.83 / 85.14 s | 86.89 s |
| No-Critic ablation | 15/17 (88.2%) | — | 94.4% / 100% | 63/63 | 33/33 | 17/18 | 29.29 / 73.33 s | 142.77 s |

Both variants with an Extractor returned the entire labelled requirement set exactly in 15/18 held-out cases and 9/12 development cases. The no-Critic Explainer had 17 correct flags among its 17 validated answers and one rejected answer. The three held-out variants recorded 70, 18 and 53 stage calls respectively. The single-model baseline labelled all 17 findings missing. On this corpus the extra Critic stage did not change the Auditor's classification accuracy.

| Held-out label | Labelled cases | Auditor precision / recall | Critic precision / recall | Single-model precision / recall |
| --- | ---: | ---: | ---: | ---: |
| Aligned | 10 | 100% / 100% | 90% / 90% | — / 0% |
| Conflicting | 4 | 75% / 75% | 42.9% / 75% | — / 0% |
| Missing | 1 | 50% / 100% | — / 0% | 5.9% / 100% |
| Unclear | 2 | 100% / 50% | — / 0% | — / 0% |
| Not applicable | 0 | — / — | — / — | — / — |

A dash denotes a zero denominator. The two Auditor variants have identical per-class counts. There were no required revisions in the six held-out bundles, so the hybrid Writer had no held-out calls and held-out revision quality is unmeasured. Its 5/5 development score and the separate real browser revision are the available evidence. Each split has one unsupported operational question, limiting conclusions about abstention.

The frozen evaluation covers bundles H05–H10. The first terminal attempt for each scenario counts even when a stage fails. An interrupted process resumed H06-S01 after its five-role variant had completed. The saved variant and its timing were reused. The local evaluator locks the run directory while a case executes and checkpoints each stage. The selected run IDs, observed failures, expected-quote counts and synthetic raw model responses are available for [development](phase08_evidence/development.json) and [held-out cases](phase08_evidence/heldout.json).

The Groq Free designation is based on the user's account confirmation and local `GROQ_FREE_PLAN_CONFIRMED` setting; an API response does not independently prove billing tier or account quota. No paid fallback is configured.
