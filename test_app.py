"""用虚拟输入回归核心金额、模板和下载，不需要客户文件。"""
from io import BytesIO
from pathlib import Path
import unittest
from zipfile import ZipFile

import pymupdf
from streamlit.testing.v1 import AppTest

import estimates
import reports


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

    def test_reports(self):
        v = dict(a=40,b=10000,c=5,d=51,e=90,f=4000,g=100,h=200,s=90,
                 i=110000,j=150000,k=210000,l=400000,m=700000)
        doc = reports.word('savings1.docx','TRST',v,[],'示例')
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
            self.assertEqual(len(app.get("download_button")),3)
        app.selectbox(key="CIP2smoke").select("吸烟").run()
        self.assertNotIn("CIP2",[b.key for b in app.button])
        self.assertFalse(app.exception)


if __name__ == '__main__':
    unittest.main()
