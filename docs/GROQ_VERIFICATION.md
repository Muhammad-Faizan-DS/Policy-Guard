# Groq verification — 29 October 2026

**Live key/model access and both fictional role pilots passed.** The user confirmed their account is on the Free plan. This records the user's confirmation; the API response does not independently establish billing tier. No plan upgrade, paid fallback or account setting change was made.

The key is in the ignored local `.env`, and `GROQ_FREE_PLAN_CONFIRMED=true` records the user's confirmation. Real credentials were removed from `.env.example`. Pilot cloud/organization/contract/document permissions were enabled only in the test process for the bundled fictional P1/C1/D1 fixture. Persistent application cloud permissions remain unchanged, so normal diagnostics may still correctly report cloud disabled. Business-data cloud routing is Phase 04 work.

| Check | Actual result |
| --- | --- |
| Authenticated catalog | Both exact required model IDs available |
| Auditor `openai/gpt-oss-120b` | 4/4 HTTP 200; exact model ID, valid schema, `conflicting`, P1/C1 citations; no truncation |
| Repair writer `openai/gpt-oss-20b` | 4/4 HTTP 200; exact model ID, valid schema, proposed 30-minute clause, P1/C1/D1 citations; no truncation |
| Auditor request times | 1.8273, 1.5326, 1.7602, 1.8115 seconds |
| Repair request times | 1.5457, 2.5044, 1.6884, 1.8408 seconds |
| Request bounds | Four per role, at least ten seconds apart, 512 completion-token cap, 120-second timeout, zero retries |
| Secret handling | Key absent from copied artifacts; no headers, error bodies, private documents or reasoning text persisted |

Commands: `venv/Scripts/python.exe scripts/pilot.py --role auditor` and `--role repair_writer`, with the fixture-only permission environment set for that process. Both exited 0. Earlier blocked traces remain intact.

Evidence: [auditor](pilot_evidence/hybrid-auditor-d76b7f54.json), [repair writer](pilot_evidence/hybrid-repair_writer-aa31add9.json), [fresh inventory](pilot_evidence/doctor-groq-oct29-44f7f650.json). These are eight repetitions of small development fixtures, not a full application audit or an accuracy benchmark. Cloud requests are first/repeat measurements, not controlled cold/warm server measurements.

## What remains

- **Llama quality:** the subsequent [3B comparison](LLAMA_3B_VERIFICATION.md) is complete and not approved: baseline 0/4 accepted; additional examples exposed unit/contradiction errors. Prompt/schema and source-grounding work remains before any mapping change. No new API key is needed.
- **Application development:** Phase 01 is verified. Phase 02 adds login, profiles, contracts and authorization. Production audit routing arrives in Phase 04; cloud pilot success does not implement these features.
- **Offline lifecycle:** `phi3:mini` and `granite3.3:2b` remain absent. Their downloads/tests belong to offline verification; they are not prerequisites for these completed Groq tests.
- **User setup:** Keep the existing Groq key local, internet available for cloud tests, and Ollama running for local tests. No additional package installation or paid upgrade is needed for prompt experiments with installed models. Real documents and organization permissions will be configured through the later application flow.

The Groq access blocker is resolved. Phase 00 remains blocked by Llama quality and incomplete offline verification; release readiness and the five-successful-model lifecycle remain unverified. At this Groq checkpoint there were 28 real generation responses from five IDs, 16 fixture-accepted outputs from four IDs. The subsequent [Llama 3B report](LLAMA_3B_VERIFICATION.md) records nine more candidate responses separately. A responding model is not automatically a passing model.

Official references checked today: [strict structured outputs](https://console.groq.com/docs/structured-outputs), [models](https://console.groq.com/docs/models), [rate limits](https://console.groq.com/docs/rate-limits). Account-specific limits may differ; quota failures must remain bounded rather than trigger a paid fallback.
