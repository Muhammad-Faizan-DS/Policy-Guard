# PolicyGuard — Simple Guide

PolicyGuard is a **local-first React + FastAPI + SQLite** web app with two main sections:

1. **Students (SSA At-Risk Agent)** — Checks a 60-student roster for **Behaviour**, **Attendance**, and **CGPA** risks using fixed rules, drafts respectful emails locally with Ollama (or templates), lets Madam review/edit/approve before sending, and tracks sent history with duplicate protection.
2. **Contracts (Compliance Workspace)** — Compares contracts against organization policies, tracks findings, revisions, and two-party approvals.

---

## Run it locally (3 commands)

```powershell
# 1. Create/update the local SQLite database
.\.venv-v3\Scripts\python.exe -m backend.app.manage migrate

# 2. Seed fictional test accounts (first time only)
$env:PG_DEV_MODE = "true"
.\.venv-v3\Scripts\python.exe -m backend.app.manage seed

# 3. Start Backend API (8765) + Background Worker + React Frontend (5173)
.\scripts\dev_v3.ps1 -Development
```

Open **http://127.0.0.1:5173** and sign in with the fictional `demo-school@example.test` account printed in `.runtime-v3/development.json`.

---

## Where everything lives (only the folders you need)

| Path | What it does |
| --- | --- |
| `frontend/src/DashboardOverview.tsx` | Main **Overview** Admin Dashboard (metrics + 1-click daily check) |
| `frontend/src/AtRiskStudents.tsx` | **Students** section (At-risk list, Draft review, Sent history, Settings) |
| `frontend/src/Workspace.tsx` | Sidebar layout, login screen, and navigation |
| `backend/app/at_risk/` | Rules engine, portal adapter, local Ollama drafter, email sender, API routes |
| `data/at_risk_fixture/students.json` | 60 made-up test students (`@students.example.test`) |
| `backend/tests/test_at_risk.py` | Acceptance tests for all 6 requirements |
| `docs/AT_RISK_STUDENTS.md` | Full At-Risk setup, env password names, and open questions for Madam |

> **Note on older files:** Root files like `app.py`, `agent.py`, `api/`, `ui/`, and `rag/` belong to an archived Streamlit prototype and are **not** used by the active React + FastAPI app.

---

## Run tests

```powershell
.\.venv-v3\Scripts\python.exe -m pytest backend/tests/test_at_risk.py backend/tests/test_foundation.py backend/tests/test_business.py backend/tests/test_policy_impact.py
```
