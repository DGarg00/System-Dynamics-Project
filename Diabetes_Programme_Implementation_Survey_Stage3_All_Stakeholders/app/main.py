import os, io, csv, json, sqlite3, secrets
from pathlib import Path
from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPBasic, HTTPBasicCredentials
import qrcode

BASE = Path(__file__).resolve().parent
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
DB = Path(os.getenv("DATABASE_PATH", BASE.parent / "survey.db"))
USE_POSTGRES = DATABASE_URL.startswith(("postgres://", "postgresql://"))
CONFIG = BASE.parent / "config"
USER = os.getenv("ADMIN_USERNAME", "researcher")
PASSWORD = os.getenv("ADMIN_PASSWORD", "")
app = FastAPI(title="Diabetes Programme Implementation Survey")
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
auth = HTTPBasic()

def connect():
    if USE_POSTGRES:
        import psycopg
        from psycopg.rows import dict_row
        return psycopg.connect(DATABASE_URL, row_factory=dict_row)
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c

def execute(c, sql, params=()):
    if USE_POSTGRES:
        sql = sql.replace("?", "%s")
    return c.execute(sql, params)

def load_json(name):
    return json.loads((CONFIG / name).read_text(encoding="utf-8"))

def init():
    programme_config = load_json("programmes.json")
    with connect() as c:
        if USE_POSTGRES:
            execute(c, """CREATE TABLE IF NOT EXISTS hospitals(
                id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, district TEXT NOT NULL,
                state TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
                submitted_by TEXT NOT NULL DEFAULT 'respondent',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
            execute(c, """CREATE TABLE IF NOT EXISTS responses(
                id BIGSERIAL PRIMARY KEY, hospital_id BIGINT NOT NULL, stakeholder TEXT NOT NULL,
                survey_mode TEXT NOT NULL, language TEXT NOT NULL, consent INTEGER NOT NULL,
                answers_json TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                programme_codes TEXT NOT NULL DEFAULT '[]', other_programme TEXT NOT NULL DEFAULT '',
                FOREIGN KEY(hospital_id) REFERENCES hospitals(id))""")
            execute(c, """CREATE TABLE IF NOT EXISTS programmes(
                id BIGSERIAL PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
                level TEXT NOT NULL, state_code TEXT, status TEXT NOT NULL,
                description TEXT)""")
            cols = {r["column_name"] for r in execute(c, """SELECT column_name FROM information_schema.columns
                WHERE table_schema=current_schema() AND table_name='responses'""").fetchall()}
        else:
            execute(c, """CREATE TABLE IF NOT EXISTS hospitals(
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, district TEXT NOT NULL,
                state TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
                submitted_by TEXT NOT NULL DEFAULT 'respondent',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
            execute(c, """CREATE TABLE IF NOT EXISTS responses(
                id INTEGER PRIMARY KEY, hospital_id INTEGER NOT NULL, stakeholder TEXT NOT NULL,
                survey_mode TEXT NOT NULL, language TEXT NOT NULL, consent INTEGER NOT NULL,
                answers_json TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(hospital_id) REFERENCES hospitals(id))""")
            execute(c, """CREATE TABLE IF NOT EXISTS programmes(
                id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
                level TEXT NOT NULL, state_code TEXT, status TEXT NOT NULL,
                description TEXT)""")
            cols = {r["name"] for r in execute(c, "PRAGMA table_info(responses)").fetchall()}
        if "programme_codes" not in cols:
            execute(c, "ALTER TABLE responses ADD COLUMN programme_codes TEXT NOT NULL DEFAULT '[]'")
        if "other_programme" not in cols:
            execute(c, "ALTER TABLE responses ADD COLUMN other_programme TEXT NOT NULL DEFAULT ''")
        # Consolidate duplicate hospitals from earlier repeated clicks.
        # Preserve the oldest ID and reassign any submitted responses to it.
        hospital_rows = execute(c, "SELECT id,name,district,state,status FROM hospitals ORDER BY id").fetchall()
        grouped = {}
        for row in hospital_rows:
            key = tuple(str(row[k] or "").strip().casefold() for k in ("name", "district", "state"))
            grouped.setdefault(key, []).append(dict(row))
        for duplicates in grouped.values():
            if len(duplicates) < 2:
                continue
            keep_id = duplicates[0]["id"]
            if any(row["status"] == "approved" for row in duplicates):
                execute(c, "UPDATE hospitals SET status='approved' WHERE id=?", (keep_id,))
            for duplicate in duplicates[1:]:
                execute(c, "UPDATE responses SET hospital_id=? WHERE hospital_id=?", (keep_id, duplicate["id"]))
                execute(c, "DELETE FROM hospitals WHERE id=?", (duplicate["id"],))

        # Enforce uniqueness in the database, including simultaneous requests.
        execute(c, """CREATE UNIQUE INDEX IF NOT EXISTS uq_hospitals_name_district_state
            ON hospitals(lower(trim(name)), lower(trim(district)), lower(trim(state)))""")

        for item in programme_config["programmes"]:
            execute(c, """INSERT INTO programmes(code,name,level,state_code,status,description)
                VALUES(?,?,?,?,?,?) ON CONFLICT(code) DO UPDATE SET
                name=excluded.name, level=excluded.level, state_code=excluded.state_code,
                status=excluded.status, description=excluded.description""",
                (item["code"], item["name"], item["level"], item.get("state_code"),
                 item["status"], item.get("description","")))

init()

def admin(credentials: HTTPBasicCredentials = Depends(auth)):
    if not PASSWORD:
        raise HTTPException(503, "Researcher dashboard is not configured. Set ADMIN_PASSWORD.")
    if not (secrets.compare_digest(credentials.username, USER) and secrets.compare_digest(credentials.password, PASSWORD)):
        raise HTTPException(401, "Researcher login required", headers={"WWW-Authenticate":"Basic"})
    return credentials.username

@app.get("/", response_class=HTMLResponse)
def home():
    return (BASE/"static/index.html").read_text(encoding="utf-8")

@app.get("/api/config")
def public_config():
    with connect() as c:
        programmes = [dict(x) for x in execute(c, 
            "SELECT code,name,level,state_code,description FROM programmes WHERE status='active' ORDER BY level,name")]
    return {"programmes": programmes, "questionnaire": load_json("questionnaire_draft.json")}

@app.get("/api/hospitals")
def hospitals():
    with connect() as c:
        return [dict(x) for x in execute(c, "SELECT id,name,district,state FROM hospitals WHERE status='approved' ORDER BY name")]

@app.post("/api/register-hospital")
def register(p: dict):
    vals = [str(p.get(k,"")).strip() for k in ("name","district","state")]
    if not all(vals): raise HTTPException(400,"Hospital name, district and state are required.")
    with connect() as c:
        existing = execute(c, """SELECT id FROM hospitals
            WHERE lower(trim(name))=lower(trim(?))
              AND lower(trim(district))=lower(trim(?))
              AND lower(trim(state))=lower(trim(?))""", vals).fetchone()
        if existing:
            raise HTTPException(409, "This hospital is already registered in the same district and state.")
        try:
            cur=execute(c, "INSERT INTO hospitals(name,district,state,status,submitted_by) VALUES(?,?,?,'pending','respondent') RETURNING id", vals)
        except Exception as exc:
            if "unique" in str(exc).lower():
                raise HTTPException(409, "This hospital is already registered in the same district and state.")
            raise
        return {"ok":True,"hospital_id":cur.fetchone()["id"]}

@app.post("/api/submit")
def submit(p: dict):
    try: hid=int(p.get("hospital_id"))
    except (TypeError,ValueError): raise HTTPException(400,"Select a hospital.")
    mode=p.get("survey_mode"); lang=p.get("language","en"); role=str(p.get("stakeholder","")).strip()
    codes = p.get("programme_codes", [])
    if not isinstance(codes, list): raise HTTPException(400,"Invalid programme selection.")
    if p.get("consent") is not True: raise HTTPException(400,"Consent is required.")
    if mode not in ("self","interviewer") or lang not in ("en","hi") or not role:
        raise HTTPException(400,"Complete the required fields.")
    with connect() as c:
        if not execute(c, "SELECT id FROM hospitals WHERE id=? AND status='approved'",(hid,)).fetchone():
            raise HTTPException(400,"Hospital is not approved.")
        valid = {r["code"] for r in execute(c, 
            f"SELECT code FROM programmes WHERE status='active' AND code IN ({','.join('?' for _ in codes)})", codes)} if codes else set()
        if valid != set(codes): raise HTTPException(400,"One or more selected programmes are unavailable.")
        answers = p.get("answers", {})
        if not isinstance(answers, dict): raise HTTPException(400,"Invalid answers.")
        questionnaire = load_json("questionnaire_draft.json")
        if role not in questionnaire.get("stakeholder_categories", []):
            raise HTTPException(400,"Select a valid stakeholder category.")
        selected_programmes = bool(codes or str(p.get("other_programme","")).strip())
        for section in questionnaire.get("sections", []):
            if role not in section.get("applies_to", []):
                continue
            if section.get("programme_scope") == "selected_programmes" and not selected_programmes:
                continue
            for question in section.get("questions", []):
                if not question.get("required"):
                    continue
                condition = question.get("show_if")
                if condition:
                    previous = answers.get(condition.get("question"))
                    if isinstance(previous, list):
                        if condition.get("equals") not in previous: continue
                    elif previous != condition.get("equals"):
                        continue
                value = answers.get(question["code"])
                if value is None or value == "" or value == []:
                    raise HTTPException(400, f"Required question unanswered: {question['code']}")
        execute(c, """INSERT INTO responses(hospital_id,stakeholder,survey_mode,language,consent,
        answers_json,programme_codes,other_programme) VALUES(?,?,?,?,1,?,?,?)""",
        (hid,role,mode,lang,json.dumps(answers,ensure_ascii=False),
         json.dumps(codes,ensure_ascii=False),str(p.get("other_programme","")).strip()))
    return {"ok":True}

@app.get("/admin", response_class=HTMLResponse)
def admin_page(_:str=Depends(admin)):
    return (BASE/"static/admin.html").read_text(encoding="utf-8")

@app.get("/api/admin/summary")
def summary(_:str=Depends(admin)):
    with connect() as c:
        hs=[dict(x) for x in execute(c, "SELECT * FROM hospitals WHERE status <> 'deleted' ORDER BY created_at DESC")]
        rs=[dict(x) for x in execute(c, """SELECT r.id,r.hospital_id,h.name hospital,r.stakeholder,r.survey_mode,r.language,
        r.programme_codes,r.other_programme,r.created_at,r.answers_json
        FROM responses r JOIN hospitals h ON h.id=r.hospital_id ORDER BY r.created_at DESC""")]
        ps=[dict(x) for x in execute(c, "SELECT * FROM programmes ORDER BY level,name")]
    return {"hospitals":hs,"responses":rs,"programmes":ps}

@app.post("/api/admin/hospital/{hid}/{decision}")
def decide(hid:int,decision:str,_:str=Depends(admin)):
    if decision not in ("approve","reject"): raise HTTPException(400,"Invalid decision.")
    with connect() as c:
        cur=execute(c, "UPDATE hospitals SET status=? WHERE id=?",("approved" if decision=="approve" else "rejected",hid))
        if not cur.rowcount: raise HTTPException(404,"Hospital not found.")
    return {"ok":True}

@app.post("/api/admin/hospital")
def add_hospital(p:dict,_:str=Depends(admin)):
    vals=[str(p.get(k,"")).strip() for k in ("name","district","state")]
    if not all(vals): raise HTTPException(400,"Complete all fields.")
    with connect() as c:
        existing = execute(c, """SELECT id FROM hospitals
            WHERE lower(trim(name))=lower(trim(?))
              AND lower(trim(district))=lower(trim(?))
              AND lower(trim(state))=lower(trim(?))
              AND status <> 'deleted'""", vals).fetchone()
        if existing:
            raise HTTPException(409, "This hospital is already registered in the same district and state.")
        try:
            cur=execute(c, "INSERT INTO hospitals(name,district,state,status,submitted_by) VALUES(?,?,?,'approved','researcher') RETURNING id",vals)
        except Exception as exc:
            if "unique" in str(exc).lower():
                raise HTTPException(409, "This hospital is already registered in the same district and state.")
            raise
        return {"ok":True,"hospital_id":cur.fetchone()["id"]}

@app.delete("/api/admin/hospital/{hid}")
def delete_hospital(hid:int,_:str=Depends(admin)):
    with connect() as c:
        cur = execute(c, "UPDATE hospitals SET status='deleted' WHERE id=? AND status <> 'deleted'", (hid,))
        if not cur.rowcount:
            raise HTTPException(404, "Hospital not found or already deleted.")
    return {"ok":True,"message":"Hospital removed from the registry. Existing survey responses have been retained."}

@app.get("/api/admin/responses.csv")
def export_responses(stakeholder:str|None=None, hospital_id:int|None=None, _ :str=Depends(admin)):
    sql = """SELECT r.id, h.name AS hospital, h.district, h.state, r.stakeholder,
        r.survey_mode, r.language, r.consent, r.programme_codes, r.other_programme,
        r.created_at, r.answers_json
        FROM responses r JOIN hospitals h ON h.id=r.hospital_id WHERE 1=1"""
    params=[]
    if stakeholder:
        sql += " AND r.stakeholder=?"
        params.append(stakeholder)
    if hospital_id is not None:
        sql += " AND r.hospital_id=?"
        params.append(hospital_id)
    sql += " ORDER BY r.created_at DESC, r.id DESC"
    with connect() as c:
        rows=execute(c, sql, params).fetchall()
    output=io.StringIO(newline="")
    writer=csv.writer(output)
    writer.writerow(["Response ID","Hospital","District","State","Stakeholder","Survey mode","Language","Consent","Programme codes","Other programme","Submitted at","Answers (JSON)"])
    for row in rows:
        writer.writerow([row[k] for k in ("id","hospital","district","state","stakeholder","survey_mode","language","consent","programme_codes","other_programme","created_at","answers_json")])
    content=io.BytesIO(output.getvalue().encode("utf-8-sig"))
    return StreamingResponse(content, media_type="text/csv; charset=utf-8", headers={"Content-Disposition":"attachment; filename=diabetes_survey_responses.csv"})

@app.delete("/api/admin/response/{rid}")
def delete_response(rid:int,_:str=Depends(admin)):
    with connect() as c:
        cur=execute(c, "DELETE FROM responses WHERE id=?", (rid,))
        if not cur.rowcount:
            raise HTTPException(404, "Response not found or already deleted.")
    return {"ok":True,"message":"Response deleted."}

@app.delete("/api/admin/responses")
def delete_all_responses(_ :str=Depends(admin)):
    with connect() as c:
        cur=execute(c, "DELETE FROM responses")
        deleted=cur.rowcount
    return {"ok":True,"deleted":deleted,"message":f"Deleted {deleted} submitted response(s)."}

@app.get("/api/admin/hospital/{hid}/qr")
def qr(hid:int,_:str=Depends(admin)):
    with connect() as c:
        if not execute(c, "SELECT id FROM hospitals WHERE id=? AND status='approved'",(hid,)).fetchone():
            raise HTTPException(404,"Approved hospital not found.")
    base_url = os.getenv("PUBLIC_BASE_URL") or os.getenv("RENDER_EXTERNAL_URL") or "http://127.0.0.1:8000"
    url=f"{base_url.rstrip('/')}/?hospital={hid}"
    img=qrcode.make(url); b=io.BytesIO(); img.save(b,format="PNG"); b.seek(0)
    return StreamingResponse(b,media_type="image/png")
