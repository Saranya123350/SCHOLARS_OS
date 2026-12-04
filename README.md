# SCHOLARS OS — School Operations Automation Platform

A local FastAPI + SQLite assessment prototype for the Dean Technologies School Operations Automation Platform brief. The app has four selectable human portals: School Admin, Teacher, Student and Guardian. The AI Agent is modelled as a controlled capability, not a fifth login role.

## Run on Windows PowerShell

Extract the ZIP, open PowerShell in the folder containing `app.py`, then run:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app:app --reload
```

Open http://127.0.0.1:8000/login. The login page lets you select a portal and fills the local demo account credentials. Start with School Admin and click **Load sample data**. Demo teacher/student/guardian accounts and example records are created by this explicit action, not silently seeded on startup. The action returns to the Admin overview and shows a confirmation; it preserves existing records and inserts missing demo records.

## Demo accounts (local only)

| Portal | Email | Password |
|---|---|---|
| School Admin | admin@scholars.local | Scholars@123 |
| Teacher | teacher@scholars.local | Teacher@123 |
| Student | student@scholars.local | Student@123 |
| Guardian | guardian@scholars.local | Guardian@123 |

## Portal navigation

- **Admin:** Overview, Students, Assignments, Assessments, Documents, Submissions & feedback, Reminders, Workflow & requirements, Audit timeline.
- **Teacher:** Overview, Assignments, Assessments, Review & results, Workflow guide.
- **Student:** My learning, My assignments.
- **Guardian:** Overview, Academic progress.

## Suggested demo sequence

1. Sign in as Admin and load sample data.
2. Open Workflow & requirements and use the flowchart as the runbook.
3. Sign out and sign in as Teacher. Create an assignment, approve it, and create an assessment with questions.
4. Sign in as Student to view class work and attempt a published assessment during its configured window.
5. Sign in as Teacher to review submissions and results.
6. Sign in as Guardian to view linked-child progress.
7. Return to Admin and inspect the audit timeline.

## Run automated tests

```powershell
pytest
```

The included suite covers application health, portal selection, role login redirects, invalid login, unauthenticated redirects, role-denied access, deterministic intent classification, safe unknown-intent fallback, missing-field detection in assignment text, and Admin-only sample-data loading. Run `python -m py_compile app.py` for a syntax check.

## Technology

Python 3.10+, FastAPI, Uvicorn, Jinja2, SQLite, Bootstrap/CSS/JavaScript and PyMuPDF for text-based PDF extraction.

## Important scope and limitations

This is a local evaluation prototype, not a production-ready multi-school product. Do not use real student data.

- Login is role-based, but complete school registration, tenant isolation, scoped expiring invite redemption and full fine-grained resource authorization are not implemented.
- The demo Teacher account is assigned to Grade 8; class-scoped teacher views and create/approve checks are applied to core assignment/assessment workflows, but this is not a complete authorization policy for every route.
- The document parser supports text-based PDF and TXT assignment briefs. It does not implement OCR, DOCX parsing, roster spreadsheet import, policy parsing, or a complete ambiguity-resolution workflow.
- Intent detection is deterministic and rule-based. There is no connected LLM, Telegram or WhatsApp bot, and no external action tools.
- Reminders are stored and processed in a local queue with a quiet-hours check. No email/SMS/chat delivery provider or durable background scheduler is configured.
- The current dashboards refresh on page load; WebSocket/SSE live updates are not implemented.
- Assessment scheduling, MCQ publishing and scoring are demo capabilities. A live countdown and automatic timeout submission are not implemented.
- The tests are focused automated checks, not a complete end-to-end acceptance suite for the eight-step live scenario in the assignment.
- Before deployment, configure a strong `SESSION_SECRET`, secure cookie settings, HTTPS, rate limits, structured logs/correlation IDs, safe upload scanning, backups, and a production database.

## Architecture notes

- `app.py`: FastAPI routes, SQLite access, role checks, parsing and intent functions.
- `templates/`: role portals and workflow pages.
- `static/`: shared styles and browser scripts.
- `uploads/`: locally stored uploaded source documents.
- `tests/`: automated smoke, access and parsing/intent tests.

The workflow page intentionally distinguishes implemented demo paths from requirements that remain incomplete. This is to avoid presenting a visual flowchart as proof that an integration is already working.
