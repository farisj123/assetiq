import json, os, sys, tempfile, threading, unittest, urllib.request, urllib.error
from datetime import date
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["DATABASE_PATH"] = tempfile.mktemp(suffix=".db")
from asset_engine import assess, chat_answer
import app
from http.server import ThreadingHTTPServer

class Engine(unittest.TestCase):
    def test_healthy_low(self):
        a=assess("Laptop",date(2026,1,1),36,"Good",True,True,True,date(2026,12,27))
        self.assertEqual(a["risk_level"],"low"); self.assertGreater(a["warranty_days"],0)
    def test_old_critical(self):
        a=assess("Laptop",date(2020,1,1),12,"Poor",False,False,False,date(2026,12,27))
        self.assertEqual(a["risk_level"],"critical"); self.assertLess(a["warranty_days"],0)
    def test_chat_privacy(self):
        self.assertIn("Never share",chat_answer("what is my password"))

class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.init(); cls.srv=ThreadingHTTPServer(("127.0.0.1",0),app.H)
        cls.port=cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever,daemon=True).start()
    @classmethod
    def tearDownClass(cls): cls.srv.shutdown()
    def req(self,path,data=None,cookie=None):
        r=urllib.request.Request(f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(data).encode() if data is not None else None,
            headers={"Content-Type":"application/json",**( {"Cookie":cookie} if cookie else {})},
            method="POST" if data is not None else "GET")
        try:
            with urllib.request.urlopen(r) as x:
                return x.status,json.loads(x.read()),x.headers.get("Set-Cookie","")
        except urllib.error.HTTPError as e:
            return e.code,json.loads(e.read()),""
    def test_flow_privacy(self):
        self.assertEqual(self.req("/api/assets")[0],401)
        self.assertEqual(self.req("/api/notes")[0],401)
        self.assertEqual(self.req("/api/signin",{"email":"","password":""})[0],400)
        _,_,c1=self.req("/api/signup",{"name":"A","email":"a@test.local","password":"Password1!"})
        self.assertEqual(self.req("/api/signup",{"name":"A","email":"a@test.local","password":"Password1!"})[0],409)
        ck=c1.split(";")[0]
        s,d,_=self.req("/api/assets",{"tag":"LT-1","asset_type":"Laptop","model":"Dell","assignee":"Sam",
            "location":"Office","purchase_date":"2020-01-01","warranty_months":12,"condition":"Poor"},ck)
        self.assertEqual(s,201); self.assertEqual(d["assessment"]["risk_level"],"critical")
        self.assertIn("skipped",d["message"])  # .local demo-filtered, never failed
        self.assertEqual(self.req("/api/assets",{"tag":"LT-1","model":"Dell","purchase_date":"2024-01-01"},ck)[0],409)
        _,_,c2=self.req("/api/signup",{"name":"B","email":"b@test.local","password":"Password1!"})
        ck2=c2.split(";")[0]
        self.assertEqual(self.req("/api/assets",cookie=ck2)[1]["assets"],[])  # other user sees none
        self.assertEqual(self.req("/api/assets/status",{"asset_id":d["id"],"status":"Retired"},ck2)[0],403)
        self.assertEqual(self.req("/api/audit",cookie=ck)[0],403)
        self.assertEqual(self.req("/api/assets/status",{"asset_id":d["id"],"status":"Retired"},ck)[0],200)
        self.assertEqual(self.req("/api/assets/status",{"asset_id":d["id"],"status":"In service"},ck)[0],409)
        s,d,_=self.req("/api/stats"); self.assertEqual(s,200); self.assertNotIn("Sam",json.dumps(d))
        self.assertTrue(self.req("/api/health")[1]["ok"])
    def raw(self,path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}") as x:
            return x.status,x.headers.get_content_type(),x.read().decode()
    def test_privacy_page_linked(self):
        s,ct,body=self.raw("/privacy")
        self.assertEqual(s,200); self.assertEqual(ct,"text/html")
        self.assertIn("What we store",body); self.assertIn("not sold",body)
        self.assertIn("© 2026 Faris Ali Javed",body)
        self.assertEqual(self.raw("/privacy-policy")[0],200)
        self.assertIn('href="/privacy"',self.raw("/")[2])  # linked from homepage/signup

if __name__=="__main__": unittest.main()
