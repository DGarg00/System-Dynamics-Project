# Diabetes Programme Implementation Survey — Stage 3 integrated draft

This version builds on the Stage 2 integrated FastAPI application and adds all seven stakeholder questionnaire modules in English and Hindi.

## Included stakeholder modules
- Hospital administrator
- Doctor / medical officer
- Nurse / Community Health Officer (CHO)
- ASHA / ANM worker
- Pharmacist / medicine store staff
- Laboratory staff
- Patient / person receiving diabetes care

## Features added
- Role-specific questionnaire sections loaded from `config/questionnaire_draft.json`.
- Common service-delivery questions and programme-specific implementation questions.
- Single-choice, multiple-choice, long-text, number and yes/no question types supported by the renderer.
- Conditional follow-up questions (`show_if`).
- English and Hindi question text.
- Client-side required-question checks and server-side required-question validation.
- Answers remain anonymous in the sense that the form does not ask for direct identifiers. Facility and role may still indirectly identify a participant.

## Run locally
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export ADMIN_USERNAME=researcher
export ADMIN_PASSWORD='use-a-strong-password'
uvicorn app.main:app --reload
```
Open `http://127.0.0.1:8000` and researcher dashboard at `http://127.0.0.1:8000/admin`.

## Research and safety status
**This is a comprehensive draft instrument for your joint review, not a validated questionnaire.** The questions are general implementation-research prompts; they do not assert that a particular benefit, medicine, test, staffing norm or service is guaranteed under every selected scheme. Confirm each programme-specific provision against the applicable official guideline, government order and state implementation document.

Before field data collection: review the English/Hindi translations with fluent reviewers; consult domain experts and stakeholders; pilot test; remove or revise ambiguous, leading or burdensome items; obtain institutional ethics approval where required, facility permissions and approved consent materials. Do not enter names, phone numbers, patient IDs, ABHA numbers or identifiable clinical details in free-text fields.

The patient module asks about experience of care and should only be administered under an approved consent and ethics process. Avoid collecting clinical details that are not essential to the research question.

## Programme configuration
National NP-NCD remains configured. The Uttar Pradesh state programme entry is still a placeholder until the exact scheme/initiative is verified. Other schemes can be added through `config/programmes.json`; programme-specific questionnaire items can be added in `config/questionnaire_draft.json`.

## Existing database
The app retains the Stage 2 SQLite structure. Existing Stage 2 responses should remain available if you use the same database file in the same project directory. Back up `survey.db` before upgrading.


## Public deployment (Render + PostgreSQL)

This project supports SQLite for local development and PostgreSQL for hosted deployment.

1. Push this folder to your GitHub repository.
2. Create a PostgreSQL database with a provider such as Neon. Copy its connection string privately.
3. In Render, create a Web Service from the repository and set the **Root Directory** to `Diabetes_Programme_Implementation_Survey_Stage3_All_Stakeholders`.
4. Render can use the included `render.yaml`, or set:
   - Build command: `pip install -r requirements.txt`
   - Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
5. Add these environment variables in Render:
   - `DATABASE_URL`: PostgreSQL connection string from your database provider
   - `ADMIN_USERNAME`: `researcher` (or another username)
   - `ADMIN_PASSWORD`: a strong, unique password

Do not put credentials, `.env` files, database files, or participant response exports in GitHub. The local SQLite database is excluded by `.gitignore`. Render's free web-service filesystem is temporary, so use PostgreSQL for hosted data.

The questionnaires are drafts. Review all questions and Hindi translations, consent wording, facility permissions, and applicable institutional ethics requirements before collecting real research data. Avoid collecting direct identifiers or identifiable clinical details unless specifically approved and necessary.

## Local development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export ADMIN_PASSWORD='set-a-strong-local-password'
uvicorn app.main:app --reload
```


## Hospital registry safeguards

- Hospital names are checked together with district and state, ignoring letter case and extra surrounding spaces.
- Duplicate hospital records are blocked in both researcher-added and respondent-requested registration.
- The Add button is disabled while a request is being processed, and the server/database enforce duplicate protection independently.
- Researchers can remove a hospital from the active registry using the Delete button. This is a soft delete: existing survey responses are retained and continue to appear in the response history.
- Existing duplicate hospital rows from earlier versions are consolidated at startup; their response records are reassigned to the oldest matching hospital record.

## Researcher response management

The password-protected `/admin` dashboard supports:
- Downloading submitted responses as UTF-8 CSV (Excel-compatible), with optional stakeholder and hospital filters.
- Permanently deleting an individual response.
- Permanently deleting all responses after typing `DELETE ALL` in the confirmation prompt.

Export and securely back up the dataset before deleting responses. Response deletion cannot be undone. Deleting a hospital only removes it from the active hospital registry; it does not delete its responses.
