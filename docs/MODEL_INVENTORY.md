# Model inventory and license notes

Updated 13 November 2026. v3 inference is through the local Ollama API or the explicitly authorized Groq Free profile. Credentials stay in ignored `.env`; they are never part of these records. A configured model ID or installed tag alone does not prove access, accuracy or a billing tier.

## Current v3 mappings

| Role | Hybrid | Offline | Local size / installed digest | License notes |
| --- | --- | --- | --- | --- |
| Extractor | Ollama `qwen2.5:3b` | Same | ~1.93 GB; `357c53fb659c…` | Qwen Research License for this 3B variant; do not call it Apache-2.0 |
| Auditor | Groq `openai/gpt-oss-120b` | Ollama `phi3:mini` | Phi ~2.18 GB; `4f2222927938…` | Groq hosted model uses upstream Apache-2.0; Phi-3 Mini MIT |
| Critic | Ollama `gemma3:4b` | Same | ~3.35 GB; `68ceab7e468a…` | Gemma Terms of Use |
| Repair Writer | Groq `openai/gpt-oss-20b` | Ollama `granite3.3:2b` | Granite ~1.55 GB; `07bd1f170855…` | Groq hosted model uses upstream Apache-2.0; Granite 3.3 Apache-2.0 |
| Explainer | Ollama `llama3.1:8b` | Same | ~4.92 GB; `46e0c10c039e…` | Llama 3.1 Community License and Acceptable Use Policy |

Sizes and digests above were recorded from the target laptop's installed catalog during Phase 07. Exact values and model parameters are in `logs/v3-phase07/offline-8d8d3e81/report.json`. Use the complete digest in that report when comparing installations. The source handoff includes the saved license notices. Generation weights and Ollama's runtime manifests stay on the host.

## Pilot-only candidates and exclusions

- `llama3.2:1b` was the original design candidate. The Phase 00 multi-case pilot failed the answer-quality gate, so it is not the active explainer mapping.
- `llama3.2:3b` was tested as a candidate and failed the stricter semantic answer screen. It remains installed but is not mapped.
- `llama3.1:8b` passed the bounded Phase 00 development quality screen and later produced validated cited answers, but misses the measured ≤15-second completion target on this laptop.
- `qwen2.5:0.5b`, `gemma4:latest`, and other installed models are not approved replacements and do not count toward the configured five-model lifecycle.

Exact license text for selected locally installed models is preserved under [`model_licenses/`](model_licenses/). Review the upstream license and the Ollama tag's package contents before redistribution. No model weights or hosted model code are included in the project source bundle.

## Legacy model providers

The older Streamlit entry point still contains optional Gemini support. It is not used by the v3 application and is not an approved v3 inference or fallback path. The active v3 `.env.example` keeps legacy settings blank and labels them accordingly.
