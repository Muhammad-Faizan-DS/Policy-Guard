@echo off
REM One-click launcher for the Compliance Auditor demo recording.
cd /d "%~dp0"
call venv\Scripts\activate.bat
echo Starting Compliance Auditor on http://localhost:8501 ...
streamlit run app.py --server.port 8501 --server.headless true
pause
