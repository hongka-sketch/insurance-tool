"""Direct admin UI tests: fake service responses, never real credentials or data."""
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
import unittest
import advisor_admin

class AdminUITest(unittest.TestCase):
    def test_login_create_revoke_logout(self):
        token="1999999999."+"a"*64+"."+"b"*64
        rows=[]
        calls=[]
        code="00000001"
        settings={"estimate_enabled":False}
        def req(action,data=None,token=None):
            calls.append(action)
            if action=="login":
                return {"ok":True,"token":"1999999999."+"a"*64+"."+"b"*64} if data["password"]=="synthetic-12" else {"ok":False,"status":401}
            if action=="list":return {"ok":True,"rows":rows}
            if action=="features":return {"ok":True,**settings}
            if action=="features/update":
                settings["estimate_enabled"]=data["estimate_enabled"]
                return {"ok":True,**settings}
            if action=="create":
                rows.append({"id":data["nonce"],"label":data["label"],"created":1798410500,"revoked":None,"code":code})
                return {"ok":True,"code":code}
            if action=="revoke":
                rows[0]["revoked"]=1798410600
                return {"ok":True}
            if action=="logout":return {"ok":True}
            raise AssertionError(action)
        with patch.object(advisor_admin,"request",side_effect=req):
            app=AppTest.from_string("import advisor_admin\nadvisor_admin.show()").run()
            self.assertFalse(app.exception)
            self.assertFalse(any("对应人员" in w.label for w in app.text_input))
            app.text_input[0].set_value("wrong")
            app.button[0].click().run()
            self.assertTrue(app.error)
            app.text_input[0].set_value("synthetic-12")
            app.button[0].click().run()
            self.assertFalse(app.exception or app.error)
            switch=next(c for c in app.checkbox if c.label=="显示免上传计划书")
            self.assertFalse(switch.value)
            switch.check()
            next(b for b in app.button if b.label=="保存开关").click().run()
            self.assertTrue(settings["estimate_enabled"])
            next(c for c in app.checkbox if c.label=="显示免上传计划书").uncheck()
            next(b for b in app.button if b.label=="保存开关").click().run()
            self.assertFalse(settings["estimate_enabled"])
            next(x for x in app.text_input if x.label=="对应人员姓名或备注").set_value("合成测试人员")
            next(b for b in app.button if b.label=="生成激活码").click().run()
            self.assertTrue(any(code in x.value for x in app.code))
            self.assertEqual(rows[0]["label"],"合成测试人员")
            self.assertIn(code, str(app.dataframe[0].value))
            self.assertNotIn("记录编号", str(app.dataframe[0].value))
            self.assertFalse(app.exception or app.error)
            next(c for c in app.checkbox if c.label.startswith("确认撤销")).check()
            next(b for b in app.button if b.label=="撤销激活码").click().run()
            self.assertIsNotNone(rows[0]["revoked"])
            next(b for b in app.button if b.label=="退出后台").click().run()
            self.assertTrue(any(x.label=="管理员密码" for x in app.text_input))
            self.assertFalse(app.exception)
            self.assertIn("logout",calls)
    def test_expired_admin_has_no_records(self):
        with patch.object(advisor_admin,"request",return_value={"ok":False,"status":401}):
            app=AppTest.from_string("import advisor_admin\nimport streamlit as st\nif 'entrepreneur_admin_token' not in st.session_state and 'entrepreneur_admin_error' not in st.session_state: st.session_state['entrepreneur_admin_token']='1999999999.'+'a'*64+'.'+'b'*64\nadvisor_admin.show()").run()
            self.assertFalse(app.exception)
            self.assertTrue(any(x.label=="管理员密码" for x in app.text_input))
            self.assertFalse(app.dataframe)

if __name__=="__main__":unittest.main()
