import json
import os
import secrets
import time
import unittest
import urllib.error
import urllib.request

BASE=os.environ.get("ADVISOR_TEST_URL","")
PASSWORD=os.environ.get("ADVISOR_TEST_PASSWORD","")
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

@unittest.skipUnless(BASE in ("http://localhost:18764","http://127.0.0.1:18764") and PASSWORD,"Isolated local Worker required")
class WorkerTest(unittest.TestCase):
    def call(self,path,data=None,token=None,extra=None):
        headers={"User-Agent":"baoxianyi-advisor-test"}
        if token:headers["Authorization"]="Bearer "+token
        if extra:headers.update(extra)
        if data is not None:
            headers["Content-Type"]="application/json"
            data=json.dumps(data).encode()
        try:r=urllib.request.build_opener(NoRedirect).open(urllib.request.Request(BASE+path,data,headers),timeout=8)
        except urllib.error.HTTPError as e:r=e
        with r:
            raw=r.read().decode()
            try:result=json.loads(raw)
            except ValueError:result=raw
            return r.code,r.headers,result
    def test_full_access_flow(self):
        c=self.call
        status,h,_=c("/admin")
        self.assertEqual(status,302)
        self.assertEqual(h["Location"],"https://insurance-tool-tool.streamlit.app/admin")
        self.assertEqual(c("/admin/login",{"password":PASSWORD})[0],404)
        self.assertEqual(c("/v1/admin/list",{})[0],401)
        self.assertEqual(c("/v1/admin/create",{"label":"synthetic"})[0],401)
        self.assertEqual(c("/v1/features",{})[2],{"ok":True,"estimate_enabled":False})
        self.assertEqual(c("/v1/admin/features/update",{"estimate_enabled":True})[0],401)
        self.assertEqual(c("/v1/admin/login",{"password":"wrong-password"})[0],401)
        status,h,login=c("/v1/admin/login",{"password":PASSWORD},extra={"Origin":"null"})
        self.assertEqual(status,200)
        admin=login["token"]
        self.assertAlmostEqual(login["expires"]-time.time(),8*3600,delta=5)
        self.assertNotIn("Set-Cookie",h)
        self.assertEqual(c("/v1/admin/features",{},token=admin)[2]["estimate_enabled"],False)
        self.assertEqual(c("/v1/admin/features/update",{"estimate_enabled":"true"},token=admin)[0],400)
        for enabled in (True,False):
            self.assertEqual(c("/v1/admin/features/update",{"estimate_enabled":enabled},token=admin)[0],200)
            self.assertEqual(c("/v1/features",{})[2]["estimate_enabled"],enabled)
        self.assertEqual(c("/v1/admin/list",{},extra={"Cookie":"__Host-advisor_admin="+admin})[0],401)
        self.assertEqual(c("/v1/admin/list",{},token=admin[:-1]+("0" if admin[-1]!="0" else "1"))[0],401)
        self.assertEqual(c("/v1/session",{},token=admin)[0],401)
        nonce=secrets.token_hex(16)
        post={"label":"synthetic-test-<not-html>","nonce":nonce}
        status,_,result=c("/v1/admin/create",post,token=admin)
        self.assertEqual(status,200)
        code=result["code"]
        status,_,listing=c("/v1/admin/list",{},token=admin)
        self.assertEqual(status,200)
        self.assertRegex(code,r"^[0-9]{8}$")
        self.assertTrue(any(r["id"]==nonce and r["code"]==code for r in listing["rows"]))
        self.assertTrue(any(r["id"]==nonce and r["label"]==post["label"] for r in listing["rows"]))
        self.assertEqual(c("/v1/admin/create",post,token=admin)[0],409)
        self.assertEqual(c("/v1/activate",{"code":"invalid"})[0],401)
        def activate():
            status,_,res=c("/v1/activate",{"code":code});self.assertEqual(status,200);return res
        a,b=activate(),activate()
        self.assertNotEqual(a["token"],b["token"])
        self.assertAlmostEqual(a["expires"]-time.time(),365*86400,delta=5)
        self.assertEqual(c("/v1/admin/list",{},token=a["token"])[0],401)
        self.assertEqual(c("/v1/session",{},token=a["token"])[0],200)
        self.assertEqual(c("/v1/session",{},token=b["token"])[0],200)
        self.assertEqual(c("/v1/logout",{},token=a["token"])[0],200)
        self.assertEqual(c("/v1/session",{},token=a["token"])[0],401)
        self.assertEqual(c("/v1/session",{},token=b["token"])[0],200)
        self.assertEqual(c("/v1/admin/revoke",{"id":nonce},token=admin)[0],200)
        self.assertEqual(c("/v1/session",{},token=b["token"])[0],401)
        self.assertEqual(c("/v1/activate",{"code":code})[0],401)
        self.assertTrue(any(r["id"]==nonce and r["code"] is None for r in c("/v1/admin/list",{},token=admin)[2]["rows"]))
        self.assertEqual(c("/v1/admin/logout",{},token=admin)[0],200)
        self.assertEqual(c("/v1/admin/list",{},token=admin)[0],401)
        self.assertEqual(c("/v1/samples",{})[0],404)

if __name__=="__main__":unittest.main()
