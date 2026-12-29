"""UI guidance and curriculum regression; only synthetic inputs, no export or sample write."""
import unittest
from pathlib import Path
from streamlit.testing.v1 import AppTest
from curriculum import KNOWLEDGE, SCENARIOS, OBJECTIONS, PRODUCT_REFERENCE
from learning import MODES, CHECKLISTS
import samples
import advisor_access
import reports
from unittest.mock import patch

class GuidanceTests(unittest.TestCase):
    @patch("advisor_access.api", return_value={"ok":True,"estimate_enabled":True})
    def test_guidance_and_coverage(self, _features):
        app = AppTest.from_file(str(Path("app.py").resolve()), default_timeout=60).run()
        def check(index):
            tab = app.tabs[index]
            for kind in ("number_input", "selectbox", "radio", "checkbox"):
                for widget in getattr(tab, kind):
                    self.assertTrue(widget.proto.help, (kind, widget.label))
            self.assertFalse(app.exception)
        def pick(index, kind, label):
            return next(w for w in getattr(app.tabs[index], kind) if w.label == label)
        self.assertEqual([t.label for t in app.tabs], ["上传计划书", "免上传计划书", "保险企业家成长中心"])
        self.assertEqual(app.tabs[0].selectbox[0].options, app.tabs[1].selectbox[0].options)
        check(1)
        pick(1, "radio", "提取金额").set_value("指定每年金额").run()
        check(1)
        pick(1, "number_input", "每年提取（美元）").set_value(4000).run()
        pick(1, "checkbox", "改用建议书中的提取后余额").check().run()
        check(1)
        pick(1, "radio", "提取安排").set_value("分阶段提取").run()
        check(1)
        pick(1, "checkbox", "固定前面各阶段，自动反推最后阶段的年提取额").check().run()
        pick(1, "checkbox", "按建议书修改退保价值").check().run()
        check(1)
        app.selectbox(key="estimate_type").set_value("一人重疾险").run()
        for code in ("CIP2", "CIM3"):
            i = 1
            app.radio(key="estimate_health_product").set_value(code).run()
            app.selectbox(key=code+"smoke").set_value("吸烟").run()
            check(i)
            self.assertTrue(any("仍有金额无法可靠试算" in w.value for w in app.tabs[i].markdown))
            app.number_input(key=code+"age").set_value(31 if code=="CIP2" else 47)
            app.number_input(key=code+"amt").set_value(100000 if code=="CIP2" else 150000).run()
            self.assertTrue(any("均可自动试算" in w.value for w in app.tabs[i].markdown))
            self.assertIn("2,876" if code=="CIP2" else "11,455.5", [x.value for x in app.tabs[i].metric])
            app.checkbox(key=code+"manual").check().run()
            check(i)

    @patch("advisor_access.api", return_value={"ok":True,"estimate_enabled":True})
    def test_upload_naming_guides_and_generic_labels(self, _features):
        app = AppTest.from_file(str(Path("app.py").resolve()), default_timeout=60).run()
        tab = app.tabs[0]
        self.assertEqual(tab.warning[0].value, "新产品推出后，请立即通知开发者更新计划书解析。")
        self.assertTrue(any("文件命名规则说明" in w.value for w in tab.markdown))
        guide = next(w.value for w in tab.markdown if "命名格式注意两个关键" in w.value)
        for name in ("4岁人士存20000", "6岁人士存10000", "基础单次保25年供", "新加倍保20年供"):
            self.assertIn(name, guide)
        self.assertTrue(any("连续提取文件命名参考" in w.value for w in tab.caption))
        self.assertTrue(any("分阶段提取文件命名参考" in w.value for w in tab.caption))
        app.tabs[0].selectbox[0].set_value("四人重疾险").run()
        self.assertEqual(app.tabs[0].radio[0].options, ["单次保","多次保"])
        for code, label in (("CIP2","单次保"),("CIM3","多次保")):
            app.tabs[0].radio[0].set_value(code).run()
            self.assertEqual(sum(label+"文件命名参考" in w.value for w in app.tabs[0].caption),4)
            app.selectbox(key="estimate_type").set_value("一人重疾险").run()
            app.radio(key="estimate_health_product").set_value(code).run()
            self.assertEqual(app.radio(key="estimate_health_product").options,["单次保","多次保"])
            self.assertTrue(any(w.value==label for w in app.tabs[1].subheader))
        self.assertFalse(app.exception)

    @patch("advisor_access.api", return_value={"ok":True,"estimate_enabled":True})
    def test_multilife_estimates_do_not_write_samples(self, _features):
        app = AppTest.from_file(str(Path("app.py").resolve()), default_timeout=60).run()
        for count, label, template in ((2,"二人重疾险","two"), (3,"三人重疾险","three"), (4,"四人重疾险","four")):
            app.selectbox(key="estimate_type").set_value(label).run()
            for code in ("CIP2","CIM3"):
                app.radio(key="estimate_health_product").set_value(code).run()
                app.number_input(key=code+"amt").set_value(100000)
                for n in range(2,count+1):
                    app.number_input(key=f"{code}-person{n}-amt").set_value(150000 if n%2==0 else 100000)
                app.run()
                self.assertFalse(app.exception or app.error)
                self.assertEqual(len([w for w in app.tabs[1].number_input if w.label=="初始基本保额（美元）"]),count)
                with patch.object(samples,"save") as save, patch.object(reports,"word",wraps=reports.word) as build, patch.object(reports,"pdf",return_value=b"synthetic-test-only"):
                    app.button(key=code).click().run()
                    self.assertFalse(app.exception or app.error)
                    self.assertEqual(build.call_args.args[0], template+("1" if code=="CIP2" else "2")+".docx")
                    self.assertEqual(len(build.call_args.args[3]),count)
                    save.assert_not_called()
                    self.assertEqual([x.label for x in app.get("download_button")],["Word 版","PDF 版","PNG A4 图片"])

    def test_adviser_reference(self):
        self.assertGreaterEqual(sum(map(len, KNOWLEDGE.values())),50)
        self.assertGreaterEqual(len(SCENARIOS),13)
        self.assertGreaterEqual(len(OBJECTIONS),20)
        self.assertGreaterEqual(len(PRODUCT_REFERENCE),11)
        self.assertGreaterEqual(len(CHECKLISTS),5)
        app = AppTest.from_string("import learning\nlearning.show()", default_timeout=60).run()
        self.assertFalse(app.exception or app.error)
        for mode in MODES:
            app.selectbox(key="advisor_mode").set_value(mode).run()
            self.assertFalse(app.exception or app.error)
        app.text_input(key="advisor_search").set_value("自付").run()
        self.assertTrue(len(app.expander)>0)
        self.assertFalse(any("答题" in x.label or "考试" in x.label for x in app.button))
        app.text_input(key="advisor_search").set_value("ZZZZZno_results").run()
        self.assertFalse(app.exception)

    def test_advisor_authorization_gate(self):
        app = AppTest.from_file(str(Path("app.py").resolve()), default_timeout=60).run()
        self.assertFalse(app.exception)
        self.assertTrue(any(x.label=="激活码" for x in app.tabs[-1].text_input))
        self.assertFalse(any("管理员入口" in x.label for x in app.get("link_button")))
        self.assertTrue(any("365天" in c.value for c in app.tabs[-1].caption))
        self.assertFalse(any("全库搜索" in x.label for x in app.tabs[-1].text_input))
        fake="a"*64
        with patch.object(advisor_access, "store", return_value=fake), patch.object(advisor_access, "api", return_value={"ok":True}) as verify:
            app=AppTest.from_file(str(Path("app.py").resolve()),default_timeout=60).run()
            self.assertFalse(app.exception)
            self.assertTrue(any("已激活" in c.value for c in app.tabs[-1].caption))
            verify.assert_called_with("/v1/session", token=fake)
        with patch.object(advisor_access,"store",return_value=fake),patch.object(advisor_access,"api",return_value={"ok":False,"unavailable":True}):
            app=AppTest.from_file(str(Path("app.py").resolve()),default_timeout=60).run()
            self.assertTrue(any("暂时无法验证" in x.value for x in app.tabs[-1].warning))
            self.assertFalse(any("全库搜索" in x.label for x in app.tabs[-1].text_input))
            self.assertFalse(app.exception)
