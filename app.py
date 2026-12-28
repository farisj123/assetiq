"""AssetIQ — IT asset inventory, warranty and lifecycle.

Copyright (c) 2026 Faris Ali Javed. All rights reserved.
Privacy/security: passwords PBKDF2-hashed, reset codes hashed, HttpOnly
SameSite session cookies, security headers, aggregate-only public stats,
assets visible only to their creator or IT admin/agent, audit admin-only,
no personal data in code, secrets only from environment variables.
"""
import hashlib, hmac, json, os, re, secrets, sqlite3, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlparse
from asset_engine import assess, chat_answer
from datetime import date

ROOT = Path(__file__).resolve().parent
DB = os.environ.get("DATABASE_PATH", str(ROOT / "assetiq.db"))
ADMIN = {e.strip().lower() for e in os.environ.get("ADMIN_EMAILS", "").split(",") if e.strip()}
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+$")


def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row; return c


def hashpw(p):
    s = secrets.token_hex(16)
    return s + "$" + hashlib.pbkdf2_hmac("sha256", p.encode(), bytes.fromhex(s), 200000).hex()


def checkpw(p, h):
    try:
        s, x = h.split("$")
        return hmac.compare_digest(
            hashlib.pbkdf2_hmac("sha256", p.encode(), bytes.fromhex(s), 200000).hex(), x)
    except Exception:
        return False


def init():
    c = db()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT,email TEXT UNIQUE,pass TEXT,role TEXT,created REAL);
    CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id INTEGER,expires REAL);
    CREATE TABLE IF NOT EXISTS assets(id INTEGER PRIMARY KEY,owner INTEGER,tag TEXT UNIQUE,asset_type TEXT,model TEXT,
      assignee TEXT,location TEXT,purchase_date TEXT,warranty_months INTEGER,condition TEXT,encrypted INTEGER,patched INTEGER,
      status TEXT,risk_score INTEGER,risk_level TEXT,action TEXT,risks TEXT,recommendations TEXT,detail TEXT,created REAL);
    CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,actor TEXT,action TEXT,detail TEXT,created REAL);
    CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY,user_id INTEGER,title TEXT,body TEXT,created REAL);
    CREATE TABLE IF NOT EXISTS resets(email TEXT,code TEXT,expires REAL);
    """)
    for name, email, pw, role in [
        ("Demo User", "demo@assetiq.app", "DemoUser2026!", "user"),
        ("Demo IT Admin", "admin@assetiq.app", "DemoAdmin2026!", "agent"),
    ]:
        if not c.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            c.execute("INSERT INTO users(name,email,pass,role,created) VALUES(?,?,?,?,?)",
                      (name, email, hashpw(pw), role, time.time()))
    c.commit(); c.close()


def audit(c, actor, action, detail):
    c.execute("INSERT INTO audit(actor,action,detail,created) VALUES(?,?,?,?)",
              (actor, action, detail, time.time()))


def notify(c, uid, title, body):
    c.execute("INSERT INTO notes(user_id,title,body,created) VALUES(?,?,?,?)",
              (uid, title, body, time.time()))


DEMO_RECIPIENTS = {"demo@assetiq.app", "admin@assetiq.app"}
RESERVED = {"example.com", "example.net", "example.org", "assetiq.app"}


def is_demo(to):
    addr = (to or "").strip().lower()
    domain = addr.rsplit("@", 1)[-1] if "@" in addr else ""
    return addr in DEMO_RECIPIENTS or domain in RESERVED or domain.endswith(
        (".example", ".invalid", ".localhost", ".local", ".test"))


def send_email(to, subject, body):
    if is_demo(to):
        return "skipped (demo account)"
    key, sender = os.environ.get("BREVO_API_KEY"), os.environ.get("BREVO_SENDER_EMAIL")
    if not key or not sender:
        return "logged"
    try:
        req = urllib.request.Request(
            "https://api.brevo.com/v3/smtp/email",
            data=json.dumps({"sender": {"email": sender, "name": "AssetIQ"},
                             "to": [{"email": to}], "subject": subject,
                             "textContent": body}).encode(),
            headers={"api-key": key, "Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10)
        return "sent"
    except Exception:
        return "failed"


def truthy(v):
    return v is True or str(v).lower() in ("1", "true", "yes", "on")


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def headers_secure(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; script-src 'self'; style-src 'self'; "
                         "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")

    def sendj(self, obj, code=200, cookie=None):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.headers_secure()
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers(); self.wfile.write(b)

    def body(self):
        try:
            length = min(int(self.headers.get("Content-Length", 0)), 65536)
            return json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            return {}

    def user(self):
        ck = SimpleCookie(self.headers.get("Cookie", ""))
        t = ck.get("session")
        if not t:
            return None
        c = db()
        r = c.execute("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id "
                      "WHERE s.token=? AND s.expires>?", (t.value, time.time())).fetchone()
        c.close()
        return dict(r) if r else None

    def cookie(self, uid):
        t = secrets.token_urlsafe(32)
        c = db()
        c.execute("INSERT INTO sessions VALUES(?,?,?)", (t, uid, time.time() + 30 * 86400))
        c.commit(); c.close()
        return (f"session={t}; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000"
                + ("; Secure" if os.environ.get("SECURE_COOKIES") else ""))

    def do_GET(self):
        p = urlparse(self.path).path
        if p in ("/api/health", "/health"):
            try:
                c = db(); c.execute("SELECT 1").fetchone(); c.close(); ok = True
            except Exception:
                ok = False
            return self.sendj({"ok": ok, "app": "AssetIQ",
                               "email_configured": bool(os.environ.get("BREVO_API_KEY")
                                                        and os.environ.get("BREVO_SENDER_EMAIL"))},
                              200 if ok else 503)
        if p == "/api/me":
            u = self.user()
            return self.sendj({"user": {k: u[k] for k in ("id", "name", "email", "role")} if u else None})
        if p == "/api/stats":  # aggregate only — no names ever leave here
            c = db(); q = lambda s: c.execute(s).fetchone()[0]
            return self.sendj({
                "assets": q("SELECT COUNT(*) FROM assets"),
                "at_risk": q("SELECT COUNT(*) FROM assets WHERE risk_level IN ('high','critical') AND status!='Retired'"),
                "retired": q("SELECT COUNT(*) FROM assets WHERE status='Retired'"),
                "users": q("SELECT COUNT(*) FROM users")})
        if p == "/api/assets":
            u = self.user()
            if not u: return self.sendj({"error":"Please sign in."},401)
            c=db(); rows=(c.execute("SELECT * FROM assets ORDER BY risk_score DESC,id DESC").fetchall()
              if u["role"] in ("agent","admin") else
              c.execute("SELECT * FROM assets WHERE owner=? ORDER BY risk_score DESC,id DESC",(u["id"],)).fetchall())
            out=[]
            for r in rows:
                d=dict(r)
                for k in ("risks","recommendations","detail"): d[k]=json.loads(d[k])
                out.append(d)
            return self.sendj({"assets":out})
        if p == "/api/audit":
            u = self.user()
            if not u:
                return self.sendj({"error": "Please sign in to view the audit trail."}, 401)
            if u["role"] not in ("agent", "admin"):
                return self.sendj({"error": "Audit trail is available to IT admin/agent users only."}, 403)
            c = db()
            return self.sendj({"audit": [dict(r) for r in
                                         c.execute("SELECT * FROM audit ORDER BY id DESC LIMIT 30")]})
        if p == "/api/notes":
            u = self.user()
            if not u:
                return self.sendj({"error": "Sign in for notifications."}, 401)
            c = db()
            return self.sendj({"notes": [dict(r) for r in c.execute(
                "SELECT * FROM notes WHERE user_id=? ORDER BY id DESC LIMIT 20", (u["id"],))]})
        if p in ("/", "/signup", "/signin", "/forgot"):
            p = "/index.html"
        if p in ("/privacy", "/privacy-policy"):
            p = "/privacy.html"
        f = ROOT / "static" / p.lstrip("/")
        if f.is_file() and ROOT in f.resolve().parents:
            b = f.read_bytes()
            ct = {".html": "text/html", ".css": "text/css", ".js": "application/javascript",
                  ".svg": "image/svg+xml", ".webmanifest": "application/manifest+json"}.get(f.suffix, "text/plain")
            self.send_response(200)
            self.send_header("Content-Type", ct)
            self.send_header("Content-Length", str(len(b)))
            self.headers_secure()
            self.end_headers(); self.wfile.write(b); return
        self.sendj({"error": "Not found"}, 404)

    def do_POST(self):
        p = urlparse(self.path).path; d = self.body(); c = db()
        if p == "/api/chat":
            msg = (d.get("message") or "").strip()[:500]
            if not msg:
                return self.sendj({"error": "Please type a question."}, 400)
            return self.sendj({"answer": chat_answer(msg)})
        if p == "/api/signup":
            name = (d.get("name") or "").strip()[:80]
            emailv = (d.get("email") or "").strip().lower()
            pw = d.get("password") or ""
            if not name or not EMAIL_RE.match(emailv) or len(pw) < 8:
                return self.sendj({"error": "Enter name, valid email and password (8+ characters)."}, 400)
            if c.execute("SELECT 1 FROM users WHERE email=?", (emailv,)).fetchone():
                return self.sendj({"error": "Already registered. Please sign in."}, 409)
            role = "admin" if emailv in ADMIN else "user"
            cur = c.execute("INSERT INTO users(name,email,pass,role,created) VALUES(?,?,?,?,?)",
                            (name, emailv, hashpw(pw), role, time.time())); c.commit()
            return self.sendj({"message": "Welcome to AssetIQ."}, 201, self.cookie(cur.lastrowid))
        if p == "/api/signin":
            emailv = (d.get("email") or "").strip().lower(); pw = d.get("password") or ""
            if not emailv or not pw:
                return self.sendj({"error": "Email and password are required."}, 400)
            r = c.execute("SELECT * FROM users WHERE email=?", (emailv,)).fetchone()
            if not r or not checkpw(pw, r["pass"]):
                return self.sendj({"error": "Invalid email or password."}, 401)
            return self.sendj({"message": f"Welcome back, {r['name']}"}, 200, self.cookie(r["id"]))
        if p == "/api/signout":
            return self.sendj({"message": "Signed out."}, 200,
                              "session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0")
        if p == "/api/forgot":
            emailv = (d.get("email") or "").strip().lower()
            if not EMAIL_RE.match(emailv):
                return self.sendj({"error": "Please enter your registered email."}, 400)
            if c.execute("SELECT 1 FROM users WHERE email=?", (emailv,)).fetchone():
                code = f"{secrets.randbelow(900000) + 100000}"
                c.execute("INSERT INTO resets VALUES(?,?,?)",
                          (emailv, hashlib.sha256(code.encode()).hexdigest(), time.time() + 900))
                c.commit()
                send_email(emailv, "AssetIQ reset code",
                           f"Your AssetIQ reset code is {code}. It expires in 15 minutes. "
                           "Never share this code.")
            return self.sendj({"message": "If that email is registered, a reset code has been sent. "
                                          "Enter the code and a new password below."})
        if p == "/api/reset":
            emailv = (d.get("email") or "").strip().lower()
            code = (d.get("code") or "").strip(); pw = d.get("password") or ""
            if not emailv or not code or len(pw) < 8:
                return self.sendj({"error": "Enter email, reset code and a new password (8+ characters)."}, 400)
            r = c.execute("SELECT * FROM resets WHERE email=? AND code=? AND expires>?",
                          (emailv, hashlib.sha256(code.encode()).hexdigest(), time.time())).fetchone()
            if not r:
                return self.sendj({"error": "Reset code is invalid or expired."}, 400)
            c.execute("UPDATE users SET pass=? WHERE email=?", (hashpw(pw), emailv))
            c.execute("DELETE FROM resets WHERE email=?", (emailv,)); c.commit()
            return self.sendj({"message": "Password reset. Please sign in."})
        # Everything below needs sign-in.
        u = self.user()
        if not u:
            return self.sendj({"error": "Please sign in."}, 401)
        if p == "/api/assets":
            tag=(d.get("tag") or "").strip()[:60]; typ=(d.get("asset_type") or "Laptop").strip()
            model=(d.get("model") or "").strip()[:80]; assignee=(d.get("assignee") or "").strip()[:80]
            location=(d.get("location") or "").strip()[:80]; purchase=(d.get("purchase_date") or "").strip()
            condition=(d.get("condition") or "Good").strip()
            try: warranty=int(d.get("warranty_months") or 36); pdate=date.fromisoformat(purchase)
            except Exception: return self.sendj({"error":"Enter asset tag, model and valid purchase date."},400)
            if not tag or not model or warranty<0 or warranty>240 or pdate>date.today():
                return self.sendj({"error":"Enter asset tag, model, past purchase date and warranty months."},400)
            if c.execute("SELECT 1 FROM assets WHERE lower(tag)=lower(?)",(tag,)).fetchone():
                return self.sendj({"error":"An asset with this tag already exists."},409)
            a=assess(typ,pdate,warranty,condition,bool(assignee),truthy(d.get("encrypted")),truthy(d.get("patched")))
            cur=c.execute("INSERT INTO assets(owner,tag,asset_type,model,assignee,location,purchase_date,warranty_months,condition,encrypted,patched,status,risk_score,risk_level,action,risks,recommendations,detail,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (u["id"],tag,typ,model,assignee,location,purchase,warranty,condition,int(truthy(d.get("encrypted"))),int(truthy(d.get("patched"))),"In service",a["risk_score"],a["risk_level"],a["action"],json.dumps(a["risks"]),json.dumps(a["recommendations"]),json.dumps(a),time.time()))
            audit(c,u["email"],"asset_created",f"Asset {tag} risk {a['risk_score']}")
            notify(c,u["id"],f"Asset {tag} added",f"Risk {a['risk_score']}/100 ({a['risk_level']}). {a['action']}.")
            c.commit(); result=send_email(u["email"],"AssetIQ asset added",f"Asset {tag} risk {a['risk_score']}/100. {a['action']}.")
            return self.sendj({"message":f"Asset added. Email update: {result}.","id":cur.lastrowid,"assessment":a},201)
        if p == "/api/assets/status":
            aid=d.get("asset_id"); status=(d.get("status") or "").strip()
            if status not in ("In service","In repair","Retired"): return self.sendj({"error":"Choose a valid status."},400)
            r=c.execute("SELECT * FROM assets WHERE id=?",(aid,)).fetchone()
            if not r: return self.sendj({"error":"Asset not found."},404)
            if r["owner"]!=u["id"] and u["role"] not in ("agent","admin"):
                return self.sendj({"error":"You can only update your own assets."},403)
            if r["status"]=="Retired": return self.sendj({"error":"Retired assets cannot change status."},409)
            c.execute("UPDATE assets SET status=? WHERE id=?",(status,aid))
            audit(c,u["email"],"asset_status",f"Asset {r['tag']} {status}")
            notify(c,r["owner"],f"Asset {r['tag']} {status}","Status updated in AssetIQ."); c.commit()
            return self.sendj({"message":f"Asset {r['tag']} is now {status}.","status":status})
        return self.sendj({"error": "Not found"}, 404)


if __name__ == "__main__":
    init()
    port = int(os.environ.get("PORT", "8000"))
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
