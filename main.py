import os, json, secrets, hashlib, hmac, csv, io
from datetime import datetime, timezone
from urllib.parse import urlparse
from fastapi import FastAPI, Request, UploadFile, File, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from dotenv import load_dotenv
from groq import Groq
import psycopg
from psycopg.rows import dict_row

load_dotenv()
app=FastAPI(title="OutreachOS Mobile")
app.add_middleware(SessionMiddleware, secret_key=os.getenv("SESSION_SECRET","change-this-session-secret"), https_only=os.getenv("COOKIE_SECURE","true").lower()=="true", same_site="lax")
app.mount("/static",StaticFiles(directory="static"),name="static")

def conn():
    dsn=os.getenv("DATABASE_URL","").strip()
    if not dsn: raise HTTPException(503,"Database not configured. Add DATABASE_URL in hosting environment.")
    return psycopg.connect(dsn, row_factory=dict_row)

def init_db():
    try:
        with conn() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS leads(
            id BIGSERIAL PRIMARY KEY, name TEXT DEFAULT '', company TEXT DEFAULT '', email TEXT DEFAULT '',
            phone TEXT DEFAULT '', mc_dot TEXT DEFAULT '', equipment TEXT DEFAULT '', status TEXT DEFAULT 'New',
            notes TEXT DEFAULT '', created_at TIMESTAMPTZ DEFAULT NOW())""")
            c.execute("""CREATE TABLE IF NOT EXISTS activity(
            id BIGSERIAL PRIMARY KEY, event TEXT NOT NULL, detail TEXT DEFAULT '', created_at TIMESTAMPTZ DEFAULT NOW())""")
    except Exception as e: print("Database init:",str(e)[:300])

@app.on_event("startup")
def startup(): init_db()

def is_logged(request): return request.session.get("logged_in") is True
def require_login(request):
    if not is_logged(request): raise HTTPException(401,"Please log in again.")

def add_log(event,detail=""):
    with conn() as c: c.execute("INSERT INTO activity(event,detail) VALUES(%s,%s)",(event,detail[:1000]))

def groq():
    key=os.getenv("GROQ_API_KEY","").strip()
    if not key: raise HTTPException(503,"Groq API key is not configured on server.")
    return Groq(api_key=key)

@app.get("/",response_class=HTMLResponse)
def home(request:Request):
    if not is_logged(request): return RedirectResponse("/login",status_code=303)
    return open("static/index.html",encoding="utf-8").read()

@app.get("/login",response_class=HTMLResponse)
def login_page():
    return open("static/login.html",encoding="utf-8").read()

@app.post("/login")
def login(request:Request,password:str=Form(...)):
    expected=os.getenv("ADMIN_PASSWORD","")
    if not expected: raise HTTPException(503,"Set ADMIN_PASSWORD in hosting environment.")
    if not hmac.compare_digest(password,expected): raise HTTPException(401,"Incorrect password.")
    request.session.clear(); request.session["logged_in"]=True
    return RedirectResponse("/",status_code=303)

@app.post("/logout")
def logout(request:Request):
    request.session.clear()
    return RedirectResponse("/login",status_code=303)

@app.get("/api/health")
def health(request:Request):
    require_login(request)
    return {"ok":True,"groq":bool(os.getenv("GROQ_API_KEY","")),"database":bool(os.getenv("DATABASE_URL",""))}

@app.get("/api/leads")
def get_leads(request:Request):
    require_login(request)
    with conn() as c: rows=c.execute("SELECT * FROM leads ORDER BY id DESC LIMIT 500").fetchall()
    return [dict(x) for x in rows]

@app.post("/api/leads/import")
async def import_csv(request:Request,file:UploadFile=File(...)):
    require_login(request)
    if not file.filename.lower().endswith(".csv"): raise HTTPException(400,"CSV file required.")
    raw=(await file.read()).decode("utf-8-sig",errors="replace")
    reader=csv.DictReader(io.StringIO(raw))
    if not reader.fieldnames: raise HTTPException(400,"CSV header row missing.")
    headers={h.strip().lower():h for h in reader.fieldnames}
    def val(row,*keys):
        for k in keys:
            col=headers.get(k)
            if col and row.get(col): return str(row[col]).strip()
        return ""
    added=dups=0
    with conn() as c:
        for row in reader:
            email=val(row,"email","email address").lower()
            phone=val(row,"phone","phone number")
            mc=val(row,"mc","mc number","dot","dot number","mc/dot")
            if not any([email,phone,mc]): continue
            found=c.execute("""SELECT id FROM leads WHERE
            (%s<>'' AND lower(email)=%s) OR (%s<>'' AND phone=%s) OR (%s<>'' AND mc_dot=%s) LIMIT 1""",
            (email,email,phone,phone,mc,mc)).fetchone()
            if found: dups+=1; continue
            c.execute("""INSERT INTO leads(name,company,email,phone,mc_dot,equipment,notes)
            VALUES(%s,%s,%s,%s,%s,%s,%s)""",(val(row,"name","contact","contact name"),val(row,"company","carrier"),email,phone,mc,val(row,"equipment","trailer"),val(row,"notes")))
            added+=1
        c.execute("INSERT INTO activity(event,detail) VALUES(%s,%s)",("CSV import",f"Added {added}; duplicates skipped {dups}"))
    return {"added":added,"duplicates":dups}

@app.post("/api/agent")
async def agent(request:Request):
    require_login(request)
    body=await request.json()
    message=str(body.get("message","")).strip()
    if not message: raise HTTPException(400,"Write a message.")
    with conn() as c:
        leads=c.execute("SELECT name,company,email,phone,mc_dot,equipment,status,notes FROM leads ORDER BY id DESC LIMIT 100").fetchall()
        activity=c.execute("SELECT event,detail,created_at FROM activity ORDER BY id DESC LIMIT 8").fetchall()
    system="""You are OutreachOS AI, the mobile operations copilot for S2S Trading INC, a US truck-dispatch sales business. Help analyze only supplied lead data, identify missing information, draft professional truthful cold outreach, create subject/body variations, plan follow-ups and explain reports. Never invent carrier facts, verification, consent or contact details. Flag missing fields.
COMPLIANCE: Never help bypass spam filters, evade Gmail/provider limits, rotate accounts to evade restrictions, or guarantee inbox placement. Recommend relevant lawful outreach, truthful sender identity, opt-out and suppression. Do not send emails or claim anything was sent. All external actions require explicit human approval. For email copy, provide 3 subject options and 3 body options."""
    payload={"request":message,"leads":[dict(x) for x in leads],"recent_activity":[dict(x) for x in activity]}
    try:
        result=groq().chat.completions.create(model=os.getenv("GROQ_MODEL","llama-3.3-70b-versatile"),
        messages=[{"role":"system","content":system},{"role":"user","content":json.dumps(payload,default=str,ensure_ascii=False)}],
        temperature=.35,max_tokens=1500)
        answer=result.choices[0].message.content or "No response."
        add_log("AI agent",message[:250])
        return {"answer":answer,"model":result.model}
    except HTTPException: raise
    except Exception as e: raise HTTPException(502,"AI provider error: "+str(e)[:250])

@app.get("/api/report")
def report(request:Request):
    require_login(request)
    with conn() as c:
        total=c.execute("SELECT COUNT(*) n FROM leads").fetchone()["n"]
        statuses=c.execute("SELECT status,COUNT(*) count FROM leads GROUP BY status").fetchall()
        events=c.execute("SELECT event,detail,created_at FROM activity ORDER BY id DESC LIMIT 10").fetchall()
    return {"total":total,"statuses":[dict(x) for x in statuses],"events":[dict(x) for x in events]}
