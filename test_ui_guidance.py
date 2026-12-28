"""UI guidance and curriculum regression; only synthetic inputs, no export or sample write."""
import unittest
from pathlib import Path
from streamlit.testing.v1 import AppTest
from curriculum import ANSWER_INDEX, PRACTICAL, CAPSTONES, COURSES

class GuidanceTests(unittest.TestCase):
    def test_guidance_and_coverage(self):
        app = AppTest.from_file(str(Path("app.py").resolve()), default_timeout=60).run()
        def check(index):
            tab = app.tabs[index]
            for kind in ("number_input", "selectbox", "radio", "checkbox"):
                for widget in getattr(tab, kind):
                    self.assertTrue(widget.proto.help, (kind, widget.label))
            self.assertFalse(app.exception)
        def pick(index, kind, label):
            return next(w for w in getattr(app.tabs[index], kind) if w.label == label)
        for i in (1, 2, 3):
            check(i)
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
        for i, code in ((2, "CIP2"), (3, "CIM3")):
            app.selectbox(key=code+"smoke").set_value("吸烟").run()
            check(i)
            self.assertTrue(any("仍有金额无法可靠试算" in w.value for w in app.tabs[i].markdown))
            app.number_input(key=code+"age").set_value(31 if i==2 else 47)
            app.number_input(key=code+"amt").set_value(100000 if i==2 else 150000).run()
            self.assertTrue(any("均可自动试算" in w.value for w in app.tabs[i].markdown))
            self.assertIn("2,876" if i==2 else "11,455.5", [x.value for x in app.tabs[i].metric])
            app.checkbox(key=code+"manual").check().run()
            check(i)

    def test_curriculum_and_answers(self):
        names = {lesson[0] for group in COURSES.values() for lesson in group}
        self.assertEqual(names, set(ANSWER_INDEX))
        self.assertEqual(names, set(PRACTICAL))
        self.assertEqual(len(names), 50)
        self.assertEqual(len(CAPSTONES), 6)
        self.assertEqual(set(ANSWER_INDEX.values()), {0,1})
        self.assertTrue(all(0 <= correct < len(options) and why for _,_,questions,_ in CAPSTONES
                            for _,options,correct,why in questions))
        app = AppTest.from_file(str(Path("app.py").resolve()), default_timeout=60).run()
        app.button(key="start从家庭责任算缺口").click().run()
        app.button(key="answer0-1").click().run()
        self.assertFalse(app.session_state["results"]["从家庭责任算缺口"])
        app.button(key="answer0-0").click().run()
        self.assertTrue(app.session_state["results"]["从家庭责任算缺口"])
        self.assertFalse(app.exception)
