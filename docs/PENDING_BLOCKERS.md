# Pending prerequisite work before Phase 05

Updated 5 November 2026. The user's instruction is to finish pending work first, then start Phase 05. **The functional prerequisites below and Phase 05's bounded acceptance are now verified.** See [Phase 05 results](PHASE_05_REVIEWS.md). Final latency, complete offline lifecycle and held-out quality remain their later release gates. Earlier small-bundle Phase 04 passes remain historical evidence; they do not establish the new large-document or offline checks.

| Item | Current implementation / evidence | Remaining gate |
| --- | --- | --- |
| Large-contract coverage | Verified on 5 November: actual React → Qwen → Groq → Gemma audit searched all three windows, found the late conflict, and completed coverage. Authorized citation and unrelated-account denial passed. Global absence is available only after every window; disagreement remains reviewable. | Closed for this development fixture; general accuracy remains Phase 08 evaluation. |
| Llama quality | Fresh installed Llama 8B extractive-v4 development run passed 9/9. Configured explainer now selects `llama3.1:8b` with its tested 4096/256 budgets; older weights and failed traces remain. Pilot/grounding tests passed 47/47. | General avatar integration remains Phase 06. Latency remains above target; do not label it performance-verified. |
| Offline weights and audit | Both exact models are installed; four actual Phi and four revised Granite requests passed. Actual Qwen → Phi → Gemma application audit passed with exact-source validation and a restricted verification process. Fallback configuration is now promoted; see `OFFLINE_VERIFICATION.md`. | Prerequisite closed; full future lifecycle remains separate. |
| Offline lifecycle | Cloud-denial/access tests and actual local audit pass. Hybrid revision/approval/export now pass Phase 05. | Full local revision/approval/chat/export lifecycle remains Phase 07; it cannot be claimed from model pilots, a local audit or a hybrid revision. |

## Preserved follow-up evidence

- `blocker_evidence/llama8b-nov04.json`: nine fresh actual local outputs, all accepted by the frozen development checks. Cold observation 77.70 seconds; repeated warm observations 32.82–35.05 seconds; other development cases 52.54–57.56 seconds. Concurrent work and low available memory affected this run; these are observations, not isolated p95 benchmarks. The 15-second target is not met.
- `logs/v3-blockers-coverage-tests.txt`: 13 passed and one worker-startup wait failure during concurrent Llama verification. `logs/v3-blockers-restart-isolated.txt`: that actual kill/restart check subsequently passed in 72.08 seconds after Llama unloaded. No fake model output was used in the Llama trace; model outputs in workflow fault tests are scripted.
- `blocker_evidence/large-v4-rejected.json`: actual Qwen and Groq succeeded, but Gemma returned empty quotes on an unrelated window. All three invalid Critic attempts were rejected; no complete coverage was claimed. `audit-v5` retains full Ollama schema bounds and explicitly requires policy quotes for every classification; absence is distinguished from an explicit exemption. Groq retains its provider-specific schema normalization.
- `logs/v3-blockers-build.txt`: frontend production build passed. `logs/v3-blockers-pilot-tests.txt`: 47 pilot/grounding regressions passed in 4.21 seconds.
- `blocker_evidence/backend-tests-70.txt`: final full backend suite passed 70/70 in 403.86 seconds with local generation paused, including all 12 audit/security/restart tests and both exhaustive-window helpers. This resolves the earlier concurrent restart-test failure without changing its timeout or weakening assertions.
- `blocker_evidence/large-v5-needs-review.json` and `blocker_evidence/large-v6-needs-review.json`: all windows were searched, but the independent Critic treated absence in a passage as uncertainty/global inapplicability. Coverage correctly remained unresolved. These failed runs are retained.
- `logs/v3-blockers/window-critic-830bd0b0.json`: the `audit-v8` nullable contract-match schema passed both actual Gemma checks (unrelated passage and explicit deadline conflict). A null match becomes passage-local absence; the application adds the exact policy citation, and existing evidence/complete-search checks still apply. This probe alone does not establish the full browser workflow.
- `logs/v3-blockers-window-v7-tests.txt`: 23 focused scripted/unit checks passed before the nullable-match change; a separate v8 run verifies the final implementation.
- `blocker_evidence/window-v8-tests-24.txt`: 24 final focused checks passed in 201.94 seconds, including exact-source/null-match validation, missing-scope denial, independent review and interruption recovery.
- `blocker_evidence/large-v8-browser.json`, `large-v8-models.json`, `large-v8-browser.txt`, `large-v8-desktop.png`: actual large-document browser check passed in 4.7 minutes (audit interaction 250.626 seconds). Seven valid model calls plus one rejected duplicate-quote attempt; the bounded retry succeeded. All three windows, two source sections and the one requirement completed. Raw rejected output remains in provenance. Desktop/mobile and cross-account denial assertions passed. This is a development fixture, not a large-corpus quality or latency benchmark.
- `blocker_evidence/phi-pilot.json`: four actual Phi requests passed; cold 38.9704 seconds, warm 16.9592/16.6438/14.6499 seconds. Exact installed digest and license are recorded.
- `blocker_evidence/granite-interrupted.json`: the initial Granite request was interrupted across a long runtime gap; its 20,603-second elapsed timeout is not an ordinary inference-speed measurement. `granite-v1-rejected.json`: the subsequent baseline returned only a title in the clause field, all four outputs rejected.
- `blocker_evidence/granite-v2-pilot.json`: the separately versioned `bus-repair-v2` prompt requires the operative sentence in `clause`. Four actual outputs passed and were manually inspected: only the requested deadline changes from 60 to 30 minutes; citations and decision basis remain. Cold 38.0079 seconds; warm 18.4298/15.2733/16.6118 seconds.
- `blocker_evidence/offline-v8-rejected.json`: actual application-level Phi returned extra quotation marks inside quote values; exact-source validation rejected all three attempts. `audit-v9` adds explicit quote-format guidance, safe specific repair reasons, and schema-aware cache hashes. Its fresh offline application verification is separate from the passed role pilots.
- `logs/v3-blockers-pilot-final-tests.txt`: 53 pilot/grounding/fact-parser checks passed in 8.46 seconds after the repair-writer prompt change. No scripted result counts as a live model pass.

A separate `pilot_explainer_facts.py` experiment is prepared for latency investigation. It computes explicit single-deadline arithmetic from source text in code, then asks a smaller Llama for a cited answer. Its result must be manually checked after automated screening. It is a different development task, not a re-score of earlier failed free-form pilots; the configured 8B choice remains until there is contrary verification evidence.

That experiment has now run with Llama 3B: `blocker_evidence/llama3b-facts.json`. Cold was 30.911 seconds; three repeated warm observations were 9.209/9.7706/9.964 seconds. The stricter-contract case took 15.605 seconds. Four `relation_word_missing` flags were conservative false negatives: the model correctly stated the inverse comparison from the policy's perspective. However, the hotel answer's “policy and contract deadlines are longer” is ambiguous despite passing the word screen. Coding-assistant review accepts eight responses and flags that one; the original automated `failed_screen` report is preserved. This narrow arithmetic-assisted task does not qualify 3B as the general explainer. Keep 8B and its explicit latency limitation. Phase 00 feasibility is complete; no Phase 07 p95 or speed target is claimed.

The final v9 regression run had 24 passes and one new-test failure because the test omitted the expected persisted Groq quota wait. The corrected test now resumes that wait explicitly and verifies the stored repair reason. Four focused checks then passed, including both fallback-readiness states and fabricated-citation rejection; see `blocker_evidence/final-routing-tests.txt`. No production quota restriction was weakened.

The normal application cloud flag and all real organization/source permissions remain unchanged. Live follow-up uses isolated fictional data. Downloads do not mean readiness, and a quality pilot does not mean general correctness or acceptable latency.

## Reproduction

```powershell
.\.venv-v3\Scripts\python.exe scripts/setup_offline_models.py
.\.venv-v3\Scripts\python.exe scripts/verify_offline_candidates.py
.\.venv-v3\Scripts\python.exe scripts/smoke_phase04.py --large
# Only after the configured fallback has passed its actual verification:
.\.venv-v3\Scripts\python.exe scripts/smoke_phase04.py --offline
```

The offline verification script runs both actual local role pilots and then an isolated audit with a process-only candidate-readiness override. All normal access, source and output checks remain active. It writes evidence and never promotes the normal application's fallback configuration by itself. Promotion requires reviewing the completed result.

Configured candidates and setup were checked against the official [Phi Mini model](https://ollama.com/library/phi3:mini), [Granite 2B model](https://ollama.com/library/granite3.3:2b), [Ollama pull API](https://docs.ollama.com/api/pull) and [structured-output documentation](https://docs.ollama.com/capabilities/structured-outputs). Keep the exact IDs; do not substitute an unverified model to make a gate appear passed.
