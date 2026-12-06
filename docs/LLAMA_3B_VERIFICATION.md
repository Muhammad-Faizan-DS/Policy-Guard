# Llama 3B comparison — 29 October 2026

**Outcome: tested, not approved as a drop-in replacement. Same-prompt baseline: 0/4 accepted.** Five additional development examples exposed two substantive factual errors. The active `config/models.yaml` mapping remains `llama3.2:1b` with unverified readiness; its existing failure is not resolved by keeping it configured. No model/provider substitution, download, cloud inference or later application phase was performed.

## Method and provenance

Command from the repository:

```powershell
.\venv\Scripts\python.exe scripts/pilot.py --role explainer --candidate-model llama3.2:3b --explainer-suite
```

The explicit candidate option permits only the local Llama 3B explainer experiment; it does not mutate the model map or bypass other roles/provider allowlists. The first four requests use exactly the previous Llama 1B `bus-v2` messages, schema, 2048 context, 128 output tokens, temperature zero, four threads and 120-second deadline. Their input hash matches the preserved 1B trace. One unloaded-model cold request plus three warm requests are followed sequentially by five frozen fictional examples with a separately identified `explainer-dev-v1` prompt. Those five are one request each, not repeated/held-out accuracy estimates. Expected facts and per-request input hashes are recorded.

Installed `llama3.2:3b`: Q4_K_M, 2,019,393,189 bytes on disk. Digest:

`a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72`

All nine requests returned HTTP 200, the exact model ID, schema-readable JSON and `stop`; none was token-truncated. Ollama reported 2,330,848,131 loaded bytes and zero VRAM. This is model residency, not whole-process peak RAM. The runner requested unloading only its own model afterward. License/notice text is preserved in [the model notice](model_licenses/llama3.2-3b-a80c4f17acd5.txt).

Raw trace: [hybrid-explainer-3b-4d42e800.json](pilot_evidence/hybrid-explainer-3b-4d42e800.json), SHA-256 `fd3c2ec803b49417ff5439cfd3546bbeb526fa849a37798c6ab7484b65e5e667`. It is unchanged from the original run, including imperfect automated screening results. [Separate review record](pilot_evidence/llama3b-4d42e800-review.json) explains the source-based assessment; this is coding-assistant inspection, not an independent human or legal review.

## Same-prompt baseline

| Run | Wall seconds | Load seconds | Prompt seconds | Decode seconds | Output tokens | Result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Cold | 31.1350 | 15.2470 | 7.1611 | 7.3311 | 56 | fail: main answer omits both numbers |
| Warm 1 | 9.0043 | 0.0351 | 0.1673 | 7.4540 | 56 | same failure |
| Warm 2 | 9.4401 | 0.0148 | 0.1449 | 7.3410 | 56 | same failure |
| Warm 3 | 10.0268 | 0.0202 | 0.1533 | 8.3320 | 56 | same failure |

Every main answer said `P1 has a stricter deadline for replacement bus arrival than C1.` The separate explanation correctly included P1/30 minutes and C1/60 minutes, and citations were correct. This is failure to make the main answer self-contained under the test contract, not absence of the facts from the entire response. It is not a timeout or output-cap problem. Increasing parameter count alone did not fix it. No p95 or controlled speed improvement is established.

## Additional development cases

| Case | Wall seconds | Original automated screening | Source-based assessment |
| --- | ---: | --- | --- |
| P1 15 / C1 45 minutes | 17.8361 | pass | Both deadlines correctly attributed; explanation is generic |
| P1 90 / C1 30 minutes | 14.7167 | pass | Both deadlines correctly attributed; explanation does not explicitly discuss stricter timing |
| Equal 30-minute deadlines | 13.8255 | pass | **Reject:** adds `no specified unit for the deadline` even though both sources state minutes |
| P1 30 minutes / C1 unspecified | 14.1579 | fail | Basic answer is acceptable: says C1 has `no specified deadline`; the checker missed that equivalent wording |
| Hotel P1 12 / C1 24 hours | 13.2103 | pass | **Reject:** claims both have 24 hours, then also says P1 specifies 12; internally contradictory |

Thus the original screening counted 4/5 passes, but source inspection found only **three basically acceptable comparisons out of five**, with generic explanations. These are separate measures, not interchangeable pass counts. Merely finding the expected numbers and citation IDs does not establish correct attribution, units or reasoning.

The abstention checker was corrected afterward to accept `no specified deadline`, `no explicit deadline`, `no stated deadline` and `deadline not specified`. Original trace labels were preserved; no inference was rerun or reclassified silently. Other automated checks remain deliberately limited and require source review for semantic contradictions. The fixture checks were not weakened to accept either substantive error.

## Validation and next step

The initial candidate/suite harness passed 36 focused tests before inference. After adding four equivalent-abstention wording checks, **40 focused tests passed in 2.34 seconds** (`logs/v3-phase00/tests-llama3b-final.txt`). Tests cover candidate scope, unchanged configuration, no silent substitutions, provider gates, bounded request failure, context limits, per-case hashes and source/numeric validation. These mocked checks do not count as model success. [Post-test inventory](pilot_evidence/doctor-llama3b-8c1269e8.json) confirms the local T480s, reachable Ollama and zero loaded models after cleanup. C: had 4,092,776,448 free bytes at that snapshot; recheck space before any future model download.

The next experiment should improve how the prompt/schema requires source-bound facts in the main answer and add semantic checks for contradictions, using frozen examples and separate evaluation cases. Retest before any mapping change. Do not declare success by increasing the output cap, loosening validation or counting a successful HTTP call. The user requested this comparison; no further model downloads or application phases were started.

Across all preserved experiments there are now 37 generation responses from six IDs. Of these, 32 belong to the original repeated baseline pilots, with 16 baseline-accepted outputs from four IDs. The remaining five are this separately prompted development screen. These numbers do not establish five approved models or the full five-model application lifecycle. Groq's earlier 8/8 role tests remain passed; the explainer and offline gates remain unresolved.
