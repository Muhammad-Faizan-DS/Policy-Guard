# Evaluation dataset v1

Thirty author-written fictional cases are split by whole document bundle. D01–D04 (12 scenarios) are development data. H05–H10 (18 scenarios) are held out. A bundle's policy and contract always remain in the same split. Domains include school and non-school transport, school and hotel security, school/hotel/manufacturing maintenance, hotel cleaning, warehouse transport and hotel events.

Labels and expected evidence are intended for review. No independent human reviewer has verified them. `labels_are_model_independent=false` records that these are author-created labels rather than independently audited ground truth. Do not tune prompts/models on H05–H10. Held-out inference is guarded by the runner and only unlocks after all 12 development IDs have terminal results, all three variants and scores, and the frozen dataset hash. Example final-only invocation:

```powershell
.\.venv-v3\Scripts\python.exe scripts\run_evaluation_v1.py --scenario-id H05-S01 --profile hybrid --allow-groq-free --final-heldout
```

Each scenario has a question, one target policy requirement, expected classification or abstention, source-grounded quote labels and an optional proposed-revision requirement. Real model outputs must still be checked by a human; this corpus is fictional, compact and not representative of legal or operational risk.

Use the same command and output directory to resume an interrupted held-out case. Saved stages, including failed outputs, retain their original records. A second invocation for a scored held-out case makes no model calls. Both the development gate and the summary match the dataset hash and profile.

To summarize local evidence without calling any model, run the following from the repository root.

```powershell
foreach ($split in 'development', 'heldout') {
    .\.venv-v3\Scripts\python.exe scripts/summarize_evaluation_v1.py --split $split --output "logs/v3-phase08/summary-$split-final.json" --evidence-dir docs/phase08_evidence
}
```
