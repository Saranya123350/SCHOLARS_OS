import os, re, sqlite3, hashlib, secrets
from pathlib import Path
from datetime import datetime, date, timedelta
from typing import Optional
import fitz
from fastapi import FastAPI, Request, Form, UploadFile, File
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

BASE = Path(__file__).resolve().parent
DB_PATH = BASE / "scholars.db"
UPLOAD_DIR = BASE / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

app = FastAPI(title="SCHOLARS OS")
app.add_middleware(SessionMiddleware,
                   secret_key=os.getenv("SESSION_SECRET", "dev-only-change-before-deployment"),
                   same_site="lax", https_only=os.getenv("COOKIE_SECURE", "0") == "1")
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")

def connect():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c

def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 160000).hex()
    return salt + "$" + digest

def password_ok(password, stored):
    try:
        salt, digest = stored.split("$", 1)
        return secrets.compare_digest(password_hash(password, salt).split("$",1)[1], digest)
    except Exception:
        return False

def audit(actor, action, detail):
    with connect() as c:
        c.execute("INSERT INTO audit(actor,action,detail,created_at) VALUES(?,?,?,?)",
                  (actor, action, detail, datetime.now().strftime("%Y-%m-%d %H:%M")))

def init_db():
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
          password TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','teacher','student','guardian')));
        CREATE TABLE IF NOT EXISTS classes(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS students(
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, class_id INTEGER REFERENCES classes(id),
          status TEXT NOT NULL DEFAULT 'Active' CHECK(status IN ('Active','Blocked')));
        CREATE TABLE IF NOT EXISTS assignments(
          id INTEGER PRIMARY KEY, title TEXT NOT NULL, subject TEXT, instructions TEXT,
          due_date TEXT, class_id INTEGER REFERENCES classes(id),
          status TEXT NOT NULL DEFAULT 'Pending approval', source_file TEXT,
          created_by INTEGER REFERENCES users(id), created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS submissions(
          id INTEGER PRIMARY KEY, assignment_id INTEGER REFERENCES assignments(id),
          student_id INTEGER REFERENCES students(id), content TEXT, status TEXT NOT NULL DEFAULT 'Submitted',
          feedback TEXT, submitted_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS reminders(
          id INTEGER PRIMARY KEY, student_id INTEGER REFERENCES students(id),
          message TEXT NOT NULL, scheduled_for TEXT, status TEXT NOT NULL DEFAULT 'Scheduled');
        CREATE TABLE IF NOT EXISTS audit(
          id INTEGER PRIMARY KEY, actor TEXT, action TEXT, detail TEXT, created_at TEXT);
        CREATE TABLE IF NOT EXISTS invites(
          id INTEGER PRIMARY KEY, email TEXT, role TEXT, class_id INTEGER REFERENCES classes(id),
          token TEXT UNIQUE, expires_at TEXT, used INTEGER DEFAULT 0);
        """)
        for name in ("Grade 8","Grade 9","Grade 10"):
            c.execute("INSERT OR IGNORE INTO classes(name) VALUES(?)",(name,))
        if not c.execute("SELECT id FROM users WHERE email='admin@scholars.local'").fetchone():
            c.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)",
                      ("School Administrator","admin@scholars.local",password_hash("Scholars@123"),"admin"))
        if c.execute("SELECT COUNT(*) FROM audit").fetchone()[0] == 0:
            c.execute("INSERT INTO audit(actor,action,detail,created_at) VALUES(?,?,?,?)",
                      ("System","Workspace initialized","Database schema ready; load sample data from Admin","Today"))


init_db()


def init_db():
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY,
          name TEXT NOT NULL,
          email TEXT UNIQUE NOT NULL,
          password TEXT NOT NULL,
          role TEXT NOT NULL CHECK(role IN ('admin','teacher','student','guardian'))
        );

        CREATE TABLE IF NOT EXISTS classes(
          id INTEGER PRIMARY KEY,
          name TEXT UNIQUE NOT NULL
        );

        CREATE TABLE IF NOT EXISTS students(
          id INTEGER PRIMARY KEY,
          name TEXT NOT NULL,
          class_id INTEGER REFERENCES classes(id),
          status TEXT NOT NULL DEFAULT 'Active'
          CHECK(status IN ('Active','Blocked'))
        );

        CREATE TABLE IF NOT EXISTS assignments(
          id INTEGER PRIMARY KEY,
          title TEXT NOT NULL,
          subject TEXT,
          instructions TEXT,
          due_date TEXT,
          class_id INTEGER REFERENCES classes(id),
          status TEXT NOT NULL DEFAULT 'Pending approval',
          source_file TEXT,
          created_by INTEGER REFERENCES users(id),
          created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS submissions(
          id INTEGER PRIMARY KEY,
          assignment_id INTEGER REFERENCES assignments(id),
          student_id INTEGER REFERENCES students(id),
          content TEXT,
          status TEXT NOT NULL DEFAULT 'Submitted',
          feedback TEXT,
          submitted_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS reminders(
          id INTEGER PRIMARY KEY,
          student_id INTEGER REFERENCES students(id),
          message TEXT NOT NULL,
          scheduled_for TEXT,
          status TEXT NOT NULL DEFAULT 'Scheduled'
        );

        CREATE TABLE IF NOT EXISTS audit(
          id INTEGER PRIMARY KEY,
          actor TEXT,
          action TEXT,
          detail TEXT,
          created_at TEXT
        );

        CREATE TABLE IF NOT EXISTS invites(
          id INTEGER PRIMARY KEY,
          email TEXT,
          role TEXT,
          class_id INTEGER REFERENCES classes(id),
          token TEXT UNIQUE,
          expires_at TEXT,
          used INTEGER DEFAULT 0
        );
        """)

        for name in ("Grade 8", "Grade 9", "Grade 10"):
            c.execute(
                "INSERT OR IGNORE INTO classes(name) VALUES(?)",
                (name,)
            )

        if not c.execute(
            "SELECT id FROM users WHERE email=?",
            ("admin@scholars.local",)
        ).fetchone():
            c.execute(
                "INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)",
                (
                    "School Administrator",
                    "admin@scholars.local",
                    password_hash("Scholars@123"),
                    "admin"
                )
            )

        if c.execute("SELECT COUNT(*) FROM audit").fetchone()[0] == 0:
            c.execute(
                "INSERT INTO audit(actor,action,detail,created_at) VALUES(?,?,?,?)",
                (
                    "System",
                    "Workspace initialized",
                    "Database schema ready; load sample data from Admin",
                    "Today"
                )
            )


init_db()


def init_extended_db():
    with connect() as c:

        user_cols = {
            r["name"]
            for r in c.execute("PRAGMA table_info(users)")
        }

        if "class_id" not in user_cols:
            c.execute(
                "ALTER TABLE users ADD COLUMN class_id INTEGER REFERENCES classes(id)"
            )

        if "student_id" not in user_cols:
            c.execute(
                "ALTER TABLE users ADD COLUMN student_id INTEGER REFERENCES students(id)"
            )

        c.executescript("""
        CREATE TABLE IF NOT EXISTS assessments(
          id INTEGER PRIMARY KEY,
          title TEXT NOT NULL,
          subject TEXT,
          class_id INTEGER REFERENCES classes(id),
          instructions TEXT,
          starts_at TEXT NOT NULL,
          ends_at TEXT NOT NULL,
          duration_minutes INTEGER NOT NULL,
          status TEXT NOT NULL DEFAULT 'Draft',
          created_by INTEGER REFERENCES users(id),
          created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS questions(
          id INTEGER PRIMARY KEY,
          assessment_id INTEGER NOT NULL REFERENCES assessments(id) ON DELETE CASCADE,
          question_text TEXT NOT NULL,
          option_a TEXT NOT NULL,
          option_b TEXT NOT NULL,
          option_c TEXT NOT NULL,
          option_d TEXT NOT NULL,
          correct_option TEXT NOT NULL,
          marks INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS attempts(
          id INTEGER PRIMARY KEY,
          assessment_id INTEGER NOT NULL REFERENCES assessments(id),
          student_id INTEGER NOT NULL REFERENCES students(id),
          score INTEGER NOT NULL DEFAULT 0,
          total_marks INTEGER NOT NULL DEFAULT 0,
          submitted_at TEXT NOT NULL,
          UNIQUE(assessment_id,student_id)
        );

        CREATE TABLE IF NOT EXISTS attempt_answers(
          id INTEGER PRIMARY KEY,
          attempt_id INTEGER NOT NULL REFERENCES attempts(id) ON DELETE CASCADE,
          question_id INTEGER NOT NULL REFERENCES questions(id),
          selected_option TEXT,
          is_correct INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS guardian_links(
          guardian_user_id INTEGER NOT NULL REFERENCES users(id),
          student_id INTEGER NOT NULL REFERENCES students(id),
          UNIQUE(guardian_user_id,student_id)
        );
        """)


init_extended_db()


def get_user(request):
    uid = request.session.get("uid")

    if not uid:
        return None

    with connect() as c:
        return c.execute(
            "SELECT id,name,email,role,class_id,student_id FROM users WHERE id=?",
            (uid,)
        ).fetchone()


def render(request, template, **data):
    return templates.TemplateResponse(request=request, name=template,
                                      context={"user":get_user(request),**data})

def login_required(request):
    return get_user(request)

@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    user,err=require_role(request,("admin",))
    if err:return err
    with connect() as c:
        stats={
          "students":c.execute("SELECT COUNT(*) FROM students").fetchone()[0],
          "assignments":c.execute("SELECT COUNT(*) FROM assignments WHERE status='Approved'").fetchone()[0],
          "pending":c.execute("SELECT COUNT(*) FROM assignments WHERE status='Pending approval'").fetchone()[0],
          "blocked":c.execute("SELECT COUNT(*) FROM students WHERE status='Blocked'").fetchone()[0],
          "submissions":c.execute("SELECT COUNT(*) FROM submissions").fetchone()[0],
          "overdue":c.execute("SELECT COUNT(*) FROM assignments WHERE due_date < ? AND status='Approved'",(date.today().isoformat(),)).fetchone()[0]}
        assignments=c.execute("""SELECT a.*,cl.name class_name FROM assignments a LEFT JOIN classes cl ON cl.id=a.class_id ORDER BY a.id DESC LIMIT 6""").fetchall()
        students=c.execute("""SELECT s.*,cl.name class_name FROM students s LEFT JOIN classes cl ON cl.id=s.class_id ORDER BY s.id DESC LIMIT 6""").fetchall()
        events=c.execute("SELECT * FROM audit ORDER BY id DESC LIMIT 7").fetchall()
    return render(request,"dashboard.html",stats=stats,assignments=assignments,students=students,events=events,active="overview")

@app.get("/login",response_class=HTMLResponse)
def login_page(request:Request): return render(request,"login.html",error=None)

@app.post("/login")
def login(request:Request,email:str=Form(...),password:str=Form(...)):
    with connect() as c: user=c.execute("SELECT * FROM users WHERE email=?",(email.lower().strip(),)).fetchone()
    if not user or not password_ok(password,user["password"]):
        return render(request,"login.html",error="Email or password is incorrect.")
    request.session["uid"]=user["id"]
    audit(user["name"],"Signed in",f"Role: {user['role']}")
    return RedirectResponse(role_home(user["role"]),303)

def role_home(role):
    return {"admin":"/","teacher":"/teacher","student":"/student","guardian":"/guardian"}.get(role,"/")

@app.get("/logout")
def logout(request:Request):
    request.session.clear()
    return RedirectResponse("/login",303)

@app.get("/assignments",response_class=HTMLResponse)
def assignments_page(request:Request):
    user,err=require_role(request,("admin","teacher"))
    if err:return err
    with connect() as c:
        if user["role"] == "teacher":
            rows=c.execute("""SELECT a.*,cl.name class_name FROM assignments a LEFT JOIN classes cl ON cl.id=a.class_id WHERE a.class_id=? ORDER BY a.id DESC""",(user["class_id"],)).fetchall()
            classes=c.execute("SELECT * FROM classes WHERE id=? ORDER BY name",(user["class_id"],)).fetchall()
        else:
            rows=c.execute("""SELECT a.*,cl.name class_name FROM assignments a LEFT JOIN classes cl ON cl.id=a.class_id ORDER BY a.id DESC""").fetchall()
            classes=c.execute("SELECT * FROM classes ORDER BY name").fetchall()
    return render(request,"assignments.html",rows=rows,classes=classes,active="assignments")

@app.post("/assignments")
def create_assignment(request:Request,title:str=Form(...),subject:str=Form(""),instructions:str=Form(""),due_date:str=Form(""),class_id:int=Form(...)):
    user,err=require_role(request,("admin","teacher"))
    if err:return err
    if user["role"] == "teacher" and class_id != user["class_id"]:
        return HTMLResponse("You can only create work for your assigned class.",403)
    with connect() as c:
        c.execute("""INSERT INTO assignments(title,subject,instructions,due_date,class_id,status,created_by,created_at)
        VALUES(?,?,?,?,?,'Pending approval',?,?)""",(title,subject,instructions,due_date,class_id,user["id"],datetime.now().strftime("%Y-%m-%d %H:%M")))
    audit(user["name"],"Assignment drafted",title)
    return RedirectResponse("/assignments",303)

@app.post("/assignments/{aid}/approve")
def approve_assignment(request:Request,aid:int):
    user,err=require_role(request,("admin","teacher"))
    if err:return err
    with connect() as c:
        row=c.execute("SELECT title,class_id FROM assignments WHERE id=?",(aid,)).fetchone()
        if not row:return HTMLResponse("Not found",404)
        if user["role"] == "teacher" and row["class_id"] != user["class_id"]:
            return HTMLResponse("This assignment is outside your assigned class.",403)
        c.execute("UPDATE assignments SET status='Approved' WHERE id=?",(aid,))
    audit(user["name"],"Assignment approved",row["title"])
    return RedirectResponse("/assignments",303)

@app.get("/students",response_class=HTMLResponse)
def students_page(request:Request):
    user,err=require_role(request,("admin",))
    if err:return err
    with connect() as c:
        rows=c.execute("""SELECT s.*,cl.name class_name FROM students s LEFT JOIN classes cl ON cl.id=s.class_id ORDER BY s.id""").fetchall()
        classes=c.execute("SELECT * FROM classes ORDER BY name").fetchall()
    return render(request,"students.html",rows=rows,classes=classes,active="students")

@app.post("/students")
def add_student(request:Request,name:str=Form(...),class_id:int=Form(...)):
    user,err=require_role(request,("admin",))
    if err:return err
    with connect() as c:c.execute("INSERT INTO students(name,class_id) VALUES(?,?)",(name,class_id))
    audit(user["name"],"Student added",name)
    return RedirectResponse("/students",303)

@app.post("/students/{sid}/toggle")
def toggle_student(request:Request,sid:int):
    user,err=require_role(request,("admin",))
    if err:return err
    with connect() as c:
        row=c.execute("SELECT name,status FROM students WHERE id=?",(sid,)).fetchone()
        if not row:return HTMLResponse("Not found",404)
        new="Active" if row["status"]=="Blocked" else "Blocked"
        c.execute("UPDATE students SET status=? WHERE id=?",(new,sid))
    audit(user["name"],"Student status changed",f"{row['name']}: {new}")
    return RedirectResponse("/students",303)

@app.get("/documents",response_class=HTMLResponse)
def documents_page(request:Request):
    user,err=require_role(request,("admin","teacher"))
    if err:return err
    return render(request,"documents.html",active="documents",result=None,error=None)

def parse_assignment_text(text):
    lines=[x.strip(" •\\t") for x in text.splitlines() if x.strip()]
    title=next((x.split(":",1)[1].strip() for x in lines if x.lower().startswith(("title:","assignment:"))),None)
    subject=next((x.split(":",1)[1].strip() for x in lines if x.lower().startswith("subject:")),None)
    due=next((x.split(":",1)[1].strip() for x in lines if x.lower().startswith(("due date:","deadline:"))),None)
    target=next((x.split(":",1)[1].strip() for x in lines if x.lower().startswith(("class:","target:"))),None)
    instructions=next((x.split(":",1)[1].strip() for x in lines if x.lower().startswith(("instructions:","task:"))),None)
    if not title and lines:title=lines[0][:100]
    return {"title":title or "Needs teacher input","subject":subject or "Not detected",
            "due_date":due or "Missing – ask teacher","target":target or "Missing – ask teacher",
            "instructions":instructions or "\\n".join(lines[1:]) or "No instructions extracted",
            "confidence":"Medium" if title and (due or target) else "Low",
            "ambiguities":[x for x,v in [("Due date",due),("Target class",target),("Instructions",instructions)] if not v]}

@app.post("/documents/parse")
async def parse_document(request:Request,file:UploadFile=File(...)):
    user,err=require_role(request,("admin","teacher"))
    if err:return err
    suffix=Path(file.filename or "").suffix.lower()
    if suffix not in (".pdf",".txt"):
        return render(request,"documents.html",active="documents",result=None,error="For this five-hour build, upload PDF or TXT files only.")
    data=await file.read()
    if len(data)>8*1024*1024:
        return render(request,"documents.html",active="documents",result=None,error="File exceeds the 8 MB demo limit.")
    safe_name=f"{secrets.token_hex(8)}{suffix}"
    path=UPLOAD_DIR/safe_name
    path.write_bytes(data)
    try:
        if suffix==".pdf":
            doc=fitz.open(stream=data,filetype="pdf")
            extracted="\\n".join(p.get_text() for p in doc)
        else: extracted=data.decode("utf-8",errors="replace")
        result=parse_assignment_text(extracted)
        result["filename"]=file.filename
        result["stored"]=safe_name
        audit(user["name"],"Document parsed",f"{file.filename}; confidence {result['confidence']}")
        return render(request,"documents.html",active="documents",result=result,error=None)
    except Exception as e:
        return render(request,"documents.html",active="documents",result=None,error=f"Could not parse file: {e}")

@app.post("/documents/create")
def create_from_document(request:Request,title:str=Form(...),subject:str=Form(""),instructions:str=Form(""),due_date:str=Form(""),target_class:str=Form(""),stored:str=Form("")):
    user,err=require_role(request,("admin","teacher"))
    if err:return err
    with connect() as c:
        cls=c.execute("SELECT id FROM classes WHERE lower(name)=lower(?)",(target_class,)).fetchone()
        class_id=cls["id"] if cls else None
        c.execute("""INSERT INTO assignments(title,subject,instructions,due_date,class_id,status,source_file,created_by,created_at)
          VALUES(?,?,?,?,?,'Pending approval',?,?,?)""",(title,subject,instructions,due_date,class_id,stored,user["id"],datetime.now().strftime("%Y-%m-%d %H:%M")))
    audit(user["name"],"Parsed assignment submitted for approval",title)
    return RedirectResponse("/assignments",303)

@app.get("/submissions",response_class=HTMLResponse)
def submissions_page(request:Request):
    user,err=require_role(request,("admin","teacher"))
    if err:return err
    with connect() as c:
        rows=c.execute("""SELECT sub.*,a.title assignment,s.name student FROM submissions sub
          LEFT JOIN assignments a ON a.id=sub.assignment_id LEFT JOIN students s ON s.id=sub.student_id ORDER BY sub.id DESC""").fetchall()
        assignments=c.execute("SELECT id,title FROM assignments WHERE status='Approved'").fetchall()
        students=c.execute("SELECT id,name FROM students").fetchall()
    return render(request,"submissions.html",rows=rows,assignments=assignments,students=students,active="submissions")

@app.post("/submissions")
def add_submission(request:Request,assignment_id:int=Form(...),student_id:int=Form(...),content:str=Form(...)):
    user,err=require_role(request,("admin","teacher"))
    if err:return err
    with connect() as c:c.execute("INSERT INTO submissions(assignment_id,student_id,content,submitted_at) VALUES(?,?,?,?)",
        (assignment_id,student_id,content,datetime.now().strftime("%Y-%m-%d %H:%M")))
    audit(user["name"],"Submission received",f"Student ID {student_id}; assignment ID {assignment_id}")
    return RedirectResponse("/submissions",303)

@app.post("/submissions/{subid}/feedback")
def feedback(request:Request,subid:int,feedback:str=Form(...),status:str=Form(...)):
    user,err=require_role(request,("admin","teacher"))
    if err:return err
    if status not in ("Reviewed","Revision requested","Completed"):return HTMLResponse("Invalid status",400)
    with connect() as c:c.execute("UPDATE submissions SET feedback=?,status=? WHERE id=?",(feedback,status,subid))
    audit(user["name"],"Feedback recorded",f"Submission {subid}: {status}")
    return RedirectResponse("/submissions",303)

@app.get("/reminders",response_class=HTMLResponse)
def reminders_page(request:Request):
    user,err=require_role(request,("admin","teacher"))
    if err:return err
    with connect() as c:
        rows=c.execute("""SELECT r.*,s.name student FROM reminders r LEFT JOIN students s ON s.id=r.student_id ORDER BY r.id DESC""").fetchall()
        students=c.execute("SELECT * FROM students ORDER BY name").fetchall()
    return render(request,"reminders.html",rows=rows,students=students,active="reminders")

@app.post("/reminders")
def add_reminder(request:Request,student_id:int=Form(...),message:str=Form(...),scheduled_for:str=Form("")):
    user,err=require_role(request,("admin","teacher"))
    if err:return err
    with connect() as c:c.execute("INSERT INTO reminders(student_id,message,scheduled_for) VALUES(?,?,?)",(student_id,message,scheduled_for))
    audit(user["name"],"Reminder scheduled",message)
    return RedirectResponse("/reminders",303)

@app.post("/reminders/run")
def run_reminders(request:Request):
    user,err=require_role(request,("admin","teacher"))
    if err:return err
    # Demo trigger: mark due scheduled reminders as sent; quiet hours 21:00–07:00 are respected.
    now=datetime.now()
    quiet=now.hour>=21 or now.hour<7
    with connect() as c:
        if not quiet:
            c.execute("""UPDATE reminders SET status='Sent' WHERE status='Scheduled'
              AND (scheduled_for IS NULL OR scheduled_for='' OR scheduled_for<=?)""",(now.strftime("%Y-%m-%dT%H:%M"),))
    audit(user["name"],"Reminder job triggered","Skipped during quiet hours" if quiet else "Due reminders processed")
    return RedirectResponse("/reminders",303)

@app.get("/chat",response_class=HTMLResponse)
def chat_page(request:Request):
    if not get_user(request):return RedirectResponse("/login",303)
    return render(request,"chat.html",active="chat",answer=None,message="")

def detect_intent(message):
    m=message.lower()
    patterns=[
      (("cancel","delete"),"cancel_assignment","I understand this as a cancellation request. A teacher/admin must confirm before cancellation."),
      (("change deadline","extend deadline","update deadline"),"update_assignment","I understand this as a deadline change request. Please route it to the teacher for approval."),
      (("submit","here is my work","my answer"),"submission","This looks like a student submission. Select the assignment and submit the work through the submission workflow."),
      (("stuck","blocked","help me","cannot solve"),"blocked_help","The student may be blocked. Flag this for teacher attention rather than marking it complete."),
      (("completed","finished","done"),"progress_update","This looks like a progress update. Record progress and verify the assignment context."),
      (("create assignment","new assignment","homework"),"create_assignment","This looks like an assignment creation request. Extract details, ask about missing fields and require teacher approval."),
      (("feedback","revise","correction"),"feedback_or_revision","This looks like a feedback or revision request. A teacher should review it."),
    ]
    for keys,intent,response in patterns:
      if any(k in m for k in keys):return intent,response
    return "unknown","I couldn't safely identify this request. Please clarify what you want to do. No school record has been changed."

@app.post("/chat",response_class=HTMLResponse)
def chat_test(request:Request,message:str=Form(...)):
    user=get_user(request)
    if not user:return RedirectResponse("/login",303)
    intent,answer=detect_intent(message)
    audit(user["name"],"Message intent detected",f"{intent}: {message[:120]}")
    return render(request,"chat.html",active="chat",answer=answer,intent=intent,message=message)

@app.get("/audit",response_class=HTMLResponse)
def audit_page(request:Request):
    user,err=require_role(request,("admin",))
    if err:return err
    with connect() as c:rows=c.execute("SELECT * FROM audit ORDER BY id DESC LIMIT 100").fetchall()
    return render(request,"audit.html",rows=rows,active="audit")


# ---------------- Role-specific portals and assessment workflow ----------------
def require_role(request, allowed):
    user=get_user(request)
    if not user:
        return None, RedirectResponse("/login",303)
    if user["role"] not in allowed:
        return None, HTMLResponse("You do not have permission to access this page.",403)
    return user, None

@app.get("/teacher",response_class=HTMLResponse)
def teacher_portal(request:Request):
    user,err=require_role(request,("teacher",))
    if err:return err
    with connect() as c:
        classes=c.execute("SELECT * FROM classes WHERE id=? ORDER BY name",(user["class_id"],)).fetchall()
        assessments=c.execute("""SELECT a.*,cl.name class_name,(SELECT COUNT(*) FROM questions q WHERE q.assessment_id=a.id) question_count
          FROM assessments a LEFT JOIN classes cl ON cl.id=a.class_id WHERE a.class_id=? ORDER BY a.id DESC""",(user["class_id"],)).fetchall()
        assignments=c.execute("SELECT * FROM assignments WHERE class_id=? ORDER BY id DESC LIMIT 5",(user["class_id"],)).fetchall()
    return render(request,"teacher.html",active="teacher",classes=classes,assessments=assessments,assignments=assignments)

@app.get("/student",response_class=HTMLResponse)
def student_portal(request:Request):
    user,err=require_role(request,("student",))
    if err:return err
    with connect() as c:
        student=c.execute("SELECT * FROM students WHERE id=?",(user["student_id"],)).fetchone() if user["student_id"] else None
        cid=user["class_id"]
        if student: cid=student["class_id"]
        assessments=c.execute("""SELECT a.*,cl.name class_name,
          (SELECT COUNT(*) FROM questions q WHERE q.assessment_id=a.id) question_count,
          (SELECT id FROM attempts t WHERE t.assessment_id=a.id AND t.student_id=?) attempt_id
          FROM assessments a LEFT JOIN classes cl ON cl.id=a.class_id
          WHERE a.class_id=? AND a.status='Published' ORDER BY a.starts_at""",(user["student_id"] or -1,cid or -1)).fetchall()
        submissions=c.execute("""SELECT sub.*,a.title FROM submissions sub LEFT JOIN assignments a ON a.id=sub.assignment_id
          WHERE sub.student_id=? ORDER BY sub.id DESC LIMIT 5""",(user["student_id"] or -1,)).fetchall()
    return render(request,"student.html",active="student",student=student,assessments=assessments,submissions=submissions)

@app.get("/student/assignments",response_class=HTMLResponse)
def student_assignments_page(request:Request):
    user,err=require_role(request,("student",))
    if err:return err
    with connect() as c:
        student=c.execute("SELECT * FROM students WHERE id=?",(user["student_id"],)).fetchone() if user["student_id"] else None
        cid=student["class_id"] if student else user["class_id"]
        rows=c.execute("""SELECT a.*,cl.name class_name,
          (SELECT status FROM submissions sub WHERE sub.assignment_id=a.id AND sub.student_id=? ORDER BY sub.id DESC LIMIT 1) submission_status
          FROM assignments a LEFT JOIN classes cl ON cl.id=a.class_id
          WHERE a.class_id=? AND a.status='Approved' ORDER BY a.due_date""",(user["student_id"] or -1,cid or -1)).fetchall()
    return render(request,"student_assignments.html",active="student_assignments",student=student,rows=rows)

@app.get("/guardian/progress",response_class=HTMLResponse)
def guardian_progress_page(request:Request):
    user,err=require_role(request,("guardian",))
    if err:return err
    with connect() as c:
        students=c.execute("""SELECT s.*,cl.name class_name FROM guardian_links g JOIN students s ON s.id=g.student_id
          LEFT JOIN classes cl ON cl.id=s.class_id WHERE g.guardian_user_id=?""",(user["id"],)).fetchall()
        progress=[]
        for st in students:
            total=c.execute("SELECT COUNT(*) FROM assignments WHERE class_id=? AND status='Approved'",(st["class_id"],)).fetchone()[0]
            done=c.execute("SELECT COUNT(*) FROM submissions WHERE student_id=? AND status IN ('Reviewed','Completed')",(st["id"],)).fetchone()[0]
            attempts=c.execute("SELECT COUNT(*) FROM attempts WHERE student_id=?",(st["id"],)).fetchone()[0]
            progress.append({"student":st,"assignments":total,"completed":done,"attempts":attempts})
    return render(request,"guardian_progress.html",active="guardian_progress",progress=progress)

@app.get("/guardian",response_class=HTMLResponse)
def guardian_portal(request:Request):
    user,err=require_role(request,("guardian",))
    if err:return err
    with connect() as c:
        students=c.execute("""SELECT s.*,cl.name class_name FROM guardian_links g JOIN students s ON s.id=g.student_id
          LEFT JOIN classes cl ON cl.id=s.class_id WHERE g.guardian_user_id=?""",(user["id"],)).fetchall()
        progress=[]
        for st in students:
            total=c.execute("SELECT COUNT(*) FROM assignments WHERE class_id=? AND status='Approved'",(st["class_id"],)).fetchone()[0]
            done=c.execute("SELECT COUNT(*) FROM submissions WHERE student_id=? AND status IN ('Reviewed','Completed')",(st["id"],)).fetchone()[0]
            progress.append({"student":st,"assignments":total,"completed":done})
    return render(request,"guardian.html",active="guardian",progress=progress)

@app.get("/assessments",response_class=HTMLResponse)
def assessments_page(request:Request):
    user,err=require_role(request,("teacher","admin"))
    if err:return err
    with connect() as c:
        if user["role"] == "teacher":
            classes=c.execute("SELECT * FROM classes WHERE id=? ORDER BY name",(user["class_id"],)).fetchall()
            rows=c.execute("""SELECT a.*,cl.name class_name,(SELECT COUNT(*) FROM questions q WHERE q.assessment_id=a.id) question_count
              FROM assessments a LEFT JOIN classes cl ON cl.id=a.class_id WHERE a.class_id=? ORDER BY a.id DESC""",(user["class_id"],)).fetchall()
        else:
            classes=c.execute("SELECT * FROM classes ORDER BY name").fetchall()
            rows=c.execute("""SELECT a.*,cl.name class_name,(SELECT COUNT(*) FROM questions q WHERE q.assessment_id=a.id) question_count
              FROM assessments a LEFT JOIN classes cl ON cl.id=a.class_id ORDER BY a.id DESC""").fetchall()
    return render(request,"assessments.html",active="assessments",classes=classes,rows=rows)

@app.post("/assessments")
def create_assessment(request:Request,title:str=Form(...),subject:str=Form(""),class_id:int=Form(...),
    instructions:str=Form(""),starts_at:str=Form(...),ends_at:str=Form(...),duration_minutes:int=Form(...)):
    user,err=require_role(request,("teacher","admin"))
    if err:return err
    if duration_minutes<1 or ends_at<=starts_at:
        return HTMLResponse("Please enter a valid assessment window and duration.",400)
    if user["role"] == "teacher" and class_id != user["class_id"]:
        return HTMLResponse("You can only schedule assessments for your assigned class.",403)
    with connect() as c:
        c.execute("""INSERT INTO assessments(title,subject,class_id,instructions,starts_at,ends_at,duration_minutes,status,created_by,created_at)
          VALUES(?,?,?,?,?,?,?,'Draft',?,?)""",(title,subject,class_id,instructions,starts_at,ends_at,duration_minutes,user["id"],datetime.now().strftime("%Y-%m-%d %H:%M")))
        aid=c.execute("SELECT last_insert_rowid()").fetchone()[0]
    audit(user["name"],"Assessment created",title)
    return RedirectResponse(f"/assessments/{aid}",303)

@app.get("/assessments/{aid}",response_class=HTMLResponse)
def assessment_detail(request:Request,aid:int):
    user,err=require_role(request,("teacher","admin"))
    if err:return err
    with connect() as c:
        assessment=c.execute("SELECT a.*,cl.name class_name FROM assessments a LEFT JOIN classes cl ON cl.id=a.class_id WHERE a.id=?",(aid,)).fetchone()
        if not assessment:return HTMLResponse("Assessment not found",404)
        questions=c.execute("SELECT * FROM questions WHERE assessment_id=? ORDER BY id",(aid,)).fetchall()
    return render(request,"assessment_detail.html",active="assessments",assessment=assessment,questions=questions)

@app.post("/assessments/{aid}/questions")
def add_question(request:Request,aid:int,question_text:str=Form(...),option_a:str=Form(...),option_b:str=Form(...),
    option_c:str=Form(...),option_d:str=Form(...),correct_option:str=Form(...),marks:int=Form(1)):
    user,err=require_role(request,("teacher","admin"))
    if err:return err
    if correct_option not in ("A","B","C","D") or marks<1:return HTMLResponse("Invalid correct option or marks.",400)
    with connect() as c:
        if not c.execute("SELECT id FROM assessments WHERE id=?",(aid,)).fetchone():return HTMLResponse("Assessment not found",404)
        c.execute("""INSERT INTO questions(assessment_id,question_text,option_a,option_b,option_c,option_d,correct_option,marks)
          VALUES(?,?,?,?,?,?,?,?)""",(aid,question_text,option_a,option_b,option_c,option_d,correct_option,marks))
    audit(user["name"],"Assessment question added",f"Assessment {aid}")
    return RedirectResponse(f"/assessments/{aid}",303)

@app.post("/assessments/{aid}/publish")
def publish_assessment(request:Request,aid:int):
    user,err=require_role(request,("teacher","admin"))
    if err:return err
    with connect() as c:
        row=c.execute("SELECT title,starts_at,ends_at,(SELECT COUNT(*) FROM questions WHERE assessment_id=?) qcount FROM assessments WHERE id=?",(aid,aid)).fetchone()
        if not row:return HTMLResponse("Assessment not found",404)
        if row["qcount"]<1:return HTMLResponse("Add at least one question before publishing.",400)
        c.execute("UPDATE assessments SET status='Published' WHERE id=?",(aid,))
    audit(user["name"],"Assessment published",row["title"])
    return RedirectResponse("/assessments",303)

@app.get("/student/assessment/{aid}",response_class=HTMLResponse)
def take_assessment(request:Request,aid:int):
    user,err=require_role(request,("student",))
    if err:return err
    with connect() as c:
        student=c.execute("SELECT * FROM students WHERE id=?",(user["student_id"],)).fetchone() if user["student_id"] else None
        assessment=c.execute("SELECT * FROM assessments WHERE id=? AND status='Published'",(aid,)).fetchone()
        if not assessment:return HTMLResponse("Assessment is not available.",404)
        if student and assessment["class_id"]!=student["class_id"]:return HTMLResponse("This assessment is not assigned to your class.",403)
        existing=c.execute("SELECT id FROM attempts WHERE assessment_id=? AND student_id=?",(aid,user["student_id"] or -1)).fetchone()
        if existing:return HTMLResponse("You have already submitted this assessment.",409)
        now=datetime.now().strftime("%Y-%m-%dT%H:%M")
        if now<assessment["starts_at"] or now>assessment["ends_at"]:return HTMLResponse("This assessment is outside its scheduled window.",403)
        questions=c.execute("SELECT id,question_text,option_a,option_b,option_c,option_d,marks FROM questions WHERE assessment_id=?",(aid,)).fetchall()
    return render(request,"take_assessment.html",active="student",assessment=assessment,questions=questions)

@app.post("/student/assessment/{aid}/submit")
async def submit_assessment(request:Request,aid:int):
    user,err=require_role(request,("student",))
    if err:return err
    form=await request.form()
    with connect() as c:
        student_id=user["student_id"]
        if not student_id:return HTMLResponse("Demo student account is not linked to a student record.",400)
        assessment=c.execute("SELECT * FROM assessments WHERE id=? AND status='Published'",(aid,)).fetchone()
        if not assessment:return HTMLResponse("Assessment unavailable.",404)
        now=datetime.now().strftime("%Y-%m-%dT%H:%M")
        if now<assessment["starts_at"] or now>assessment["ends_at"]:return HTMLResponse("Assessment window has closed or not started.",403)
        questions=c.execute("SELECT * FROM questions WHERE assessment_id=?",(aid,)).fetchall()
        score=total=0
        for q in questions: total+=q["marks"]
        c.execute("INSERT INTO attempts(assessment_id,student_id,total_marks,submitted_at) VALUES(?,?,?,?)",
                  (aid,student_id,total,datetime.now().strftime("%Y-%m-%d %H:%M")))
        attempt_id=c.execute("SELECT last_insert_rowid()").fetchone()[0]
        for q in questions:
            selected=form.get(f"q_{q['id']}","")
            correct=int(selected==q["correct_option"])
            if correct:score+=q["marks"]
            c.execute("INSERT INTO attempt_answers(attempt_id,question_id,selected_option,is_correct) VALUES(?,?,?,?)",
                      (attempt_id,q["id"],selected,correct))
        c.execute("UPDATE attempts SET score=? WHERE id=?",(score,attempt_id))
    audit(user["name"],"Assessment submitted",f"Assessment {aid}; score {score}/{total}")
    return RedirectResponse("/student",303)

@app.get("/assessment-results",response_class=HTMLResponse)
def assessment_results(request:Request):
    user,err=require_role(request,("teacher","admin"))
    if err:return err
    with connect() as c:
        rows=c.execute("""SELECT t.*,s.name student,a.title assessment FROM attempts t
          JOIN students s ON s.id=t.student_id JOIN assessments a ON a.id=t.assessment_id ORDER BY t.id DESC""").fetchall()
    return render(request,"assessment_results.html",active="results",rows=rows)


@app.get("/workflow",response_class=HTMLResponse)
def workflow_page(request:Request):
    user=get_user(request)
    if not user:return RedirectResponse("/login",303)
    return render(request,"workflow.html",active="workflow")

@app.post("/demo-data/load")
def load_demo_data(request:Request):
    user,err=require_role(request,("admin",))
    if err:return err
    today=date.today()
    with connect() as c:
        for class_name in ("Grade 8","Grade 9","Grade 10"):
            c.execute("INSERT OR IGNORE INTO classes(name) VALUES(?)",(class_name,))
        classes={r["name"]:r["id"] for r in c.execute("SELECT * FROM classes")}
        role_users=[
          ("Demo Teacher","teacher@scholars.local","Teacher@123","teacher",classes["Grade 8"],None),
          ("Demo Student","student@scholars.local","Student@123","student",classes["Grade 8"],None),
          ("Demo Guardian","guardian@scholars.local","Guardian@123","guardian",None,None)]
        for name,email,pw,role,cid,sid in role_users:
            if not c.execute("SELECT id FROM users WHERE email=?",(email,)).fetchone():
                c.execute("INSERT INTO users(name,email,password,role,class_id,student_id) VALUES(?,?,?,?,?,?)",
                          (name,email,password_hash(pw),role,cid,sid))
        samples=[("Aarav Sharma","Grade 8","Active"),("Diya Reddy","Grade 8","Blocked"),
                 ("Ishaan Patel","Grade 9","Active"),("Meera Nair","Grade 9","Active"),
                 ("Kabir Rao","Grade 10","Blocked"),("Anaya Das","Grade 10","Active")]
        for name,cl,status in samples:
            if not c.execute("SELECT id FROM students WHERE name=? AND class_id=?",(name,classes[cl])).fetchone():
                c.execute("INSERT INTO students(name,class_id,status) VALUES(?,?,?)",(name,classes[cl],status))
        student=c.execute("SELECT id FROM students WHERE name='Aarav Sharma' AND class_id=?",(classes["Grade 8"],)).fetchone()
        stu_user=c.execute("SELECT id FROM users WHERE email='student@scholars.local'").fetchone()
        guardian=c.execute("SELECT id FROM users WHERE email='guardian@scholars.local'").fetchone()
        if student and stu_user:
            c.execute("UPDATE users SET student_id=?,class_id=? WHERE id=?",(student["id"],classes["Grade 8"],stu_user["id"]))
        if student and guardian:
            c.execute("INSERT OR IGNORE INTO guardian_links(guardian_user_id,student_id) VALUES(?,?)",(guardian["id"],student["id"]))
        assignment_samples=[
          ("Algebra Practice","Mathematics","Solve questions 1–10.",today+timedelta(days=6),"Grade 8","Approved"),
          ("Reading Reflection","English","Write a reflection on the assigned chapter.",today+timedelta(days=8),"Grade 9","Pending approval"),
          ("Ecosystems Worksheet","Science","Complete the worksheet and submit your work.",today+timedelta(days=4),"Grade 10","Approved")]
        for title,subject,instructions,due,cl,status in assignment_samples:
            if not c.execute("SELECT id FROM assignments WHERE title=? AND class_id=?",(title,classes[cl])).fetchone():
                c.execute("""INSERT INTO assignments(title,subject,instructions,due_date,class_id,status,created_by,created_at)
                  VALUES(?,?,?,?,?,?,?,?)""",(title,subject,instructions,due.isoformat(),classes[cl],status,user["id"],datetime.now().strftime("%Y-%m-%d %H:%M")))
        # A sample assessment scheduled for tomorrow, with a one-hour attempt window.
        start=datetime.combine(today+timedelta(days=1),datetime.min.time()).replace(hour=10,minute=0)
        end=start+timedelta(hours=1)
        assessment=c.execute("SELECT id FROM assessments WHERE title='Science Basics Quiz' AND class_id=?",(classes["Grade 8"],)).fetchone()
        if not assessment:
            c.execute("""INSERT INTO assessments(title,subject,class_id,instructions,starts_at,ends_at,duration_minutes,status,created_by,created_at)
              VALUES(?,?,?,?,?,?,?,'Published',?,?)""",("Science Basics Quiz","Science",classes["Grade 8"],"Choose the best answer for each question.",start.strftime("%Y-%m-%dT%H:%M"),end.strftime("%Y-%m-%dT%H:%M"),30,user["id"],datetime.now().strftime("%Y-%m-%d %H:%M")))
            aid=c.execute("SELECT last_insert_rowid()").fetchone()[0]
        else:
            aid=assessment["id"]
            if not c.execute("SELECT id FROM attempts WHERE assessment_id=?",(aid,)).fetchone():
                c.execute("UPDATE assessments SET starts_at=?,ends_at=?,status='Published' WHERE id=?",
                          (start.strftime("%Y-%m-%dT%H:%M"),end.strftime("%Y-%m-%dT%H:%M"),aid))
        questions=[
          ("Which process do plants use to make food?","Respiration","Photosynthesis","Digestion","Evaporation","B",2),
          ("Which gas do plants absorb during photosynthesis?","Oxygen","Nitrogen","Carbon dioxide","Hydrogen","C",2),
          ("What is the main source of energy for Earth?","Moon","Sun","Wind","Soil","B",1)]
        for q in questions:
            if not c.execute("SELECT id FROM questions WHERE assessment_id=? AND question_text=?",(aid,q[0])).fetchone():
                c.execute("""INSERT INTO questions(assessment_id,question_text,option_a,option_b,option_c,option_d,correct_option,marks)
                  VALUES(?,?,?,?,?,?,?,?)""",(aid,*q))
        # Add one sample reminder only once.
        if not c.execute("SELECT id FROM reminders WHERE message='Please complete Algebra Practice before the due date.'").fetchone():
            c.execute("INSERT INTO reminders(student_id,message,scheduled_for,status) VALUES(?,?,?,'Scheduled')",
                      (student["id"],"Please complete Algebra Practice before the due date.",datetime.combine(today+timedelta(days=2),datetime.min.time()).replace(hour=9).strftime("%Y-%m-%dT%H:%M")))
        # Add a sample submission only when no submissions exist for the linked demo student.
        if student and not c.execute("SELECT id FROM submissions WHERE student_id=?",(student["id"],)).fetchone():
            a=c.execute("SELECT id FROM assignments WHERE title='Algebra Practice' AND class_id=?",(classes["Grade 8"],)).fetchone()
            if a:c.execute("INSERT INTO submissions(assignment_id,student_id,content,status,feedback,submitted_at) VALUES(?,?,?,'Submitted','Awaiting teacher review',?)",
                           (a["id"],student["id"],"Sample working: 2x + 4 = 12, therefore x = 4.",datetime.now().strftime("%Y-%m-%d %H:%M")))
    audit(user["name"],"Sample data loaded","Idempotent demo dataset ensured across portals")
    return RedirectResponse("/?sample_data=loaded",303)

@app.get("/health")
def health():
    return {"status":"ok","application":"SCHOLARS OS","database":"sqlite"}
