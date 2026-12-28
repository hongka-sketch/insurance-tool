import json
import os
import re
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request

BASE=os.environ.get("ADVISOR_TEST_URL","")
PASSWORD=os.environ.get("ADVISOR_TEST_PASSWORD","")
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

@unittest.skipUnless(BASE in ("http://localhost:18764","http://127.0.0.1:18764") and PASSWORD,"Isolated local Worker required")
class WorkerTest(unittest.TestCase):
    def call(self,path,data=None,cookie=None,token=None,origin=BASE):
        headers={}
        if cookie:headers["Cookie"]=cookie
        if token:headers["Authorization"]="Bearer "+token
        if data is not None:
            headers["Origin"]=origin
            if path.startswith("/admin"):
                headers["Content-Type"]="application/x-www-form-urlencoded"
                data=urllib.parse.urlencode(data).encode()
            else:
                headers["Content-Type"]="application/json";data=json.dumps(data).encode()
        try:
            r=urllib.request.build_opener(NoRedirect).open(urllib.request.Request(BASE+path,data,headers),timeout=8)
        except urllib.error.HTTPError as e:r=e
        with r:return r.code,r.headers,r.read().decode()
    def test_full_access_flow(self):
        c=self.call
        self.assertEqual(c("/admin/create",{"label":"synthetic"})[0],401)
        self.assertEqual(c("/admin/login",{"password":PASSWORD},origin="https://wrong.invalid")[0],403)
        status,h,_=c("/admin/login",{"password":PASSWORD})
        self.assertEqual(status,303)
        cookie=h["Set-Cookie"].split(";")[0]
        self.assertIn("HttpOnly",h["Set-Cookie"])
        self.assertIn("Secure",h["Set-Cookie"])
        page=c("/admin",cookie=cookie)[2]
        nonce=re.search(r'name="nonce" value="([0-9a-f]{32})"',page)[1]
        post={"label":"synthetic-test-<not-html>","nonce":nonce}
        status,_,page=c("/admin/create",post,cookie)
        self.assertEqual(status,200)
        self.assertIn("&lt;not-html&gt;",page)
        code=re.search(r'BYI-(?:[0-9A-F]{8}-){3}[0-9A-F]{8}',page)[0]
        self.assertNotIn(code,c("/admin",cookie=cookie)[2])
        self.assertNotIn(code,c("/admin/create",post,cookie)[2])
        self.assertEqual(c("/v1/activate",{"code":"invalid"})[0],401)
        def activate():
            status,_,res=c("/v1/activate",{"code":code});self.assertEqual(status,200);return json.loads(res)
        a,b=activate(),activate()
        self.assertNotEqual(a["token"],b["token"])
        self.assertAlmostEqual(a["expires"]-time.time(),365*86400,delta=5)
        self.assertEqual(c("/v1/session",{},token=a["token"])[0],200)
        self.assertEqual(c("/v1/session",{},token=b["token"])[0],200)
        self.assertEqual(c("/v1/logout",{},token=a["token"])[0],200)
        self.assertEqual(c("/v1/session",{},token=a["token"])[0],401)
        self.assertEqual(c("/v1/session",{},token=b["token"])[0],200)
        self.assertEqual(c("/admin/revoke",{"id":nonce},cookie)[0],303)
        self.assertEqual(c("/v1/session",{},token=b["token"])[0],401)
        self.assertEqual(c("/v1/activate",{"code":code})[0],401)
        self.assertEqual(c("/v1/samples",{})[0],404)

if __name__=="__main__":unittest.main()
