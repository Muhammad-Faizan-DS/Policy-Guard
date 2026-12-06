# PolicyGuard AI — Codex Build Pack

Prepared 22 October 2026. This pack contains architecture and implementation instructions; it is not the implemented application.

## Use it in this order

1. Extract this pack into your project folder as `policyguard_build_pack/`. Open that project in your chosen Codex environment. If you already have a repository, use it rather than starting over.
2. Open `ARCHITECTURE.md` first. Its hybrid Groq Free + Ollama decision supersedes the older Ollama-only proposal runtime. School is the main demo; the system supports other B2B organizations too.
3. Paste the complete contents of `CODEX_MASTER_PROMPT.txt`. Codex should inspect the repo and record the project contract.
4. Paste `prompts/PHASE_00.txt`. Let it finish and read the results. Address any actual setup blocker before claiming that phase is verified.
5. Continue with Phase 01 through Phase 08, one prompt at a time. Each phase builds on saved code and project state. The combined `CODEX_PHASE_PROMPTS.md` contains the same prompts if you prefer one file.
6. For a new chat/session, use `RESUME_PROMPT.txt`. For an error, use `REPAIR_PROMPT.txt` and add the exact error without secrets.

Do not paste all phase prompts together. A phase can need several iterations. Run the reported checks and keep the code/state files. These instructions constrain implementation, but no prompt can guarantee a correct application without executing and checking it.

## What to configure locally

- Ollama and the tested model weights on the actual demo laptop.
- Python/Node versions and dependencies selected during Phase 00/01.
- A Groq Free account and an API key placed only in the backend's ignored `.env` file when hybrid mode is enabled. Confirm the account remains Free in the provider console. Do not add a paid plan to complete a phase.
- Offline fallback weights before the offline demo. The app cannot use weights that have not been downloaded.

If Codex runs in a cloud container, its `localhost` is that container. It cannot automatically call Ollama on your laptop. The prompts require laptop diagnostic scripts and separate target-machine results. Run the completed frontend, API, worker and Ollama together locally for the semester demo.

## Phase checklist

| Prompt | Expected visible result |
| --- | --- |
| Master | Agreed requirements and persistent project-state files |
| 00 | Hardware/provider report and real model pilot |
| 01 | App starts; frontend, API, database and worker communicate |
| 02 | Both parties log in; company profiles and contract avatars work |
| 03 | Uploaded evidence has valid, permission-checked citations |
| 04 | Real three-model audit with findings and coverage |
| 05 | Negotiated revision, re-audit and both-party approval |
| 06 | Complete interface and live cited avatar chat |
| 07 | Measured speed, failure recovery and offline evidence |
| 08 | Evaluation, reproducible setup and final demo readiness |

Hybrid uses five distinct models across four families. Initial audit invokes three; revision and explanation invoke the remaining two. Normal chat does not run all five. Fast database lookups avoid model calls. Actual T480s generation speed must be measured; the pack contains targets, not performance guarantees.
