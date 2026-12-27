"""用虚拟输入回归核心金额、模板和下载，不需要客户文件。"""
from io import BytesIO
from pathlib import Path
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import pymupdf
from streamlit.testing.v1 import AppTest

import estimates
import reports
import poster
from curriculum import COURSES


class OverviewTests(unittest.TestCase):
    def test_limits(self):
        self.assertEqual(estimates.health("CIP2",40,"男",20,100000),
                         (2809, [144547,188834,233707,425860]))
        self.assertEqual(estimates.health("CIM3",40,"男",20,150000),
                         (6658.5,[308601,467331,667244,1314459]))
        self.assertEqual(estimates.health("CIP2",40,"女",20,150000,True),(None,[None]*4))
        self.assertIsNone(estimates.health("CIP2",40,"男",20,199000)[0])
        self.assertEqual(estimates.savings(46,10000)[66],138567)
        self.assertIsNone(estimates.savings(46,200000)[66])
        self.assertNotIn(56,estimates.savings(57,10000))

    def test_cashflows(self):
        self.assertEqual(estimates.level_draw(40,10000,61,90),11252)
        self.assertEqual(estimates.project(40,10000,[(61,90,11252)]),(59616,119182))
        self.assertIsNone(estimates.project(40,10000,[(61,90,11253)]))
        self.assertIsNone(estimates.project(40,10000,[(45,90,4000)]))
        self.assertIsNone(estimates.project(40,10000,[(51,71,3000),(71,90,5000)]))
        self.assertIsNone(estimates.level_draw(40,150000,61,90))
        stage = [(51,70,3000)]
        self.assertEqual(estimates.project(40,10000,stage+[(71,90,5000)]),(426960,853558))
        amount = estimates.level_draw(40,10000,71,90,200000,earlier=stage)
        self.assertGreaterEqual(estimates.project(40,10000,stage+[(71,90,amount)])[0],200000)
        more = estimates.project(40,10000,stage+[(71,90,amount+1)])
        self.assertTrue(not more or more[0]<200000)
        self.assertEqual(estimates.savings(55,10000)[56],0)

    def test_lessons(self):
        lessons = [l for group in COURSES.values() for l in group]
        self.assertEqual(len(set(l[0] for l in lessons)),50)
        for title,body,case,question,a,b,why in lessons:
            self.assertNotEqual(a,b)
            self.assertNotRegex(''.join((title,body,case,question,a,b,why)),
                                r'@|https?://|\d{8}|[A-Za-z]{3,}|有限公司|先生|女士')

    def test_reports(self):
        v = dict(a=40,b=10000,c=5,d=51,e=90,f=4000,g=100,h=200,s=90,
                 i=110000,j=150000,k=210000,l=400000,m=700000)
        doc = reports.word('savings1.docx','TRST',v,[],'示例')
        people=[dict(label='40 岁 · 5 年缴',metrics=[('每年保费',10000),('累计保费',50000),
                     ('96 岁演示',700000)],points=list(zip(estimates.AGES,[v[k] for k in 'ijklm'])))]
        insert = pymupdf.Page.insert_text
        with patch.object(pymupdf.Page, 'insert_text', autospec=True, side_effect=insert) as draw:
            png = poster.render('TRST',people,doc)
        printed = ''.join(call.args[2] for call in draw.call_args_list)
        self.assertNotRegex(printed, '示例|实际金额可能更低|正式建议书|未计汇率变化|不可累加')
        self.assertIn('1:7', printed)
        self.assertEqual(png[:8],b'\x89PNG\r\n\x1a\n')
        pix = pymupdf.Pixmap(png)
        self.assertEqual((pix.width,pix.height,pix.xres),(2480,3508,300))
        with ZipFile(BytesIO(doc)) as z:
            self.assertNotIn('docProps/custom.xml',z.namelist())
            self.assertNotIn(b'{{',z.read('word/document.xml'))
        with pymupdf.open(stream=reports.pdf(doc),filetype="pdf") as pdf:
            text = ''.join(p.get_text() for p in pdf).replace(' ','')
            for expected in ('非保证','160,000','700,000','101岁'):
                self.assertIn(expected,''.join(text.split()))

    def test_interface(self):
        app = AppTest.from_file(str(Path('app.py').resolve()), default_timeout=60).run()
        self.assertEqual(len(app.tabs),5)
        for code in reports.NAMES:
            app.button(key=code).click().run()
            self.assertFalse(app.exception or app.error)
            self.assertEqual([x.label for x in app.get("download_button")],["Word 版","PDF 版","A4 PNG"])
        app.button(key="start从家庭责任算缺口").click().run()
        app.button(key="answer0-1").click().run()
        self.assertFalse(app.session_state["results"]["从家庭责任算缺口"])
        app.button(key="answer0-0").click().run()
        self.assertTrue(app.session_state["results"]["从家庭责任算缺口"])
        app.selectbox(key="CIP2smoke").select("吸烟").run()
        self.assertNotIn("CIP2",[b.key for b in app.button])
        self.assertFalse(app.exception)


if __name__ == '__main__':
    unittest.main()
