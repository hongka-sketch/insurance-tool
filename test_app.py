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
from curriculum import KNOWLEDGE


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

    def test_health_observed_smoking(self):
        self.assertEqual(estimates.health("CIP2",31,"男",20,100000,True), (2876.0,[168364,238015,308874,558606]))
        self.assertEqual(estimates.health("CIM3",47,"男",20,150000,True),(11455.5,[253979,362004,516756,966092]))
        self.assertEqual(estimates.health("CIP2",31,"女",20,100000,True),(None,[None]*4))
        self.assertEqual(estimates.health("CIM3",47,"男",20,160000,True),(None,[None]*4))
        self.assertEqual(estimates.health("CIP2",31,"男",20,100000,True,False),(None,[None]*4))

    def test_health_ranges(self):
        for product, amount, expected in [
                ("CIP2", 80000, 2247.2), ("CIP2", 150000, 4213.5),
                ("CIP2", 150001, None), ("CIP2", 200000, 5598),
                ("CIM3", 90000, 4013.1), ("CIM3", 120000, 5338.8),
                ("CIM3", 200001, None), ("CIM3", 79999, None)]:
            self.assertEqual(estimates.health(product,40,"男",20,amount)[0], expected)
        self.assertEqual(estimates.health("CIP2",34,"女",25,70000),
                         (1531.6,[114442,158164,205459,369348]))
        self.assertEqual(estimates.health("CIM3",45,"男",15,300000),
                         (20358,[596904,895611,1256988,2470833]))
        self.assertEqual(estimates.health("CIP2",38,"男",20,100000)[0],2642)
        self.assertEqual(estimates.health("CIM3",32,"女",20,100000)[0],3706)
        self.assertIsNone(estimates.health("CIM3",37,"女",15,120000)[0])
        self.assertIsNone(estimates.health("CIP2",37,"女",20,120000)[0])

    def test_health_holdout(self):
        # 逐项隐藏原报价，确保按其他保额反算也能还原到美分。
        count = 0
        for product, limit in [("CIP2",150000), ("CIM3",200000)]:
            rates = estimates.DATA[product]["rates"]
            for key, rate in list(rates.items()):
                age, term, sex, amount = key.split("-")
                if term != "20" or not 80000 <= int(amount) <= limit:
                    continue
                with patch.dict(rates):
                    del rates[key]
                    fee,_ = estimates.health(product,int(age),sex,20,int(amount))
                if fee is not None:
                    self.assertEqual(fee, estimates.scale(int(amount),rate,1000,"0.01"))
                    count += 1
        self.assertGreaterEqual(count,21)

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
        lessons = [l for group in KNOWLEDGE.values() for l in group]
        self.assertEqual(len(set(l[0] for l in lessons)),50)
        for title,body,case,why in lessons:
            self.assertNotRegex(''.join((title,body,case,why)),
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
        printed = '\n'.join(call.args[2] for call in draw.call_args_list)
        import re
        original=poster.Document(BytesIO(doc))
        source='\n'.join(p.text for p in original.paragraphs)
        self.assertFalse(set(re.findall(poster.NUM,source))-set(re.findall(poster.NUM,printed)))
        for label in ('产品说明','56 岁','700,000','51岁到90岁','101岁','备注'):
            self.assertIn(label, printed)
        self.assertEqual(png[:8],b'\x89PNG\r\n\x1a\n')
        pix = pymupdf.Pixmap(png)
        self.assertEqual((pix.width,pix.xres,pix.yres),(2480,300,300))
        self.assertGreaterEqual(pix.height,3508)
        with ZipFile(BytesIO(doc)) as z:
            self.assertNotIn('docProps/custom.xml',z.namelist())
            self.assertNotIn(b'{{',z.read('word/document.xml'))

    def test_original_pdf(self):
        import shutil
        if not (shutil.which('libreoffice') or shutil.which('soffice')):
            self.skipTest('LibreOffice unavailable on local machine')
        v = dict(a=40,b=10000,c=5,d=51,e=90,f=4000,g=100,h=200,s=90,
                 i=110000,j=150000,k=210000,l=400000,m=700000)
        doc=reports.word('savings1.docx','TRST',v,[],None)
        with pymupdf.open(stream=reports.pdf(doc),filetype='pdf') as pdf:
            text=''.join(''.join(p.get_text().split()) for p in pdf)
            for expected in ('信守明天','产品说明','700,000','101岁','备注'):
                self.assertIn(expected,text)

    def test_savings_cards(self):
        v = dict(a=40,b=10000,c=5,d=51,e=90,f=4000,g=100,h=200,s=90,
                 i=None,j=150000,k=210000,l=400000,m=700000)
        stages = reports.stage_lines([(51,70,3000),(71,90,5000)],90,45000,92500)
        doc = reports.word('savings2.docx','TRST',v,[],'示例',stages)
        original=poster.Document(BytesIO(doc))
        pay,amounts,chart,withdraw,residual=poster._legacy_savings(original)
        self.assertIn('10,000美金',pay)
        self.assertEqual([r[0] for r in chart],['66','76','86','96'])
        self.assertTrue(any('3,000美金' in text for scenario,text,is_residual in withdraw if '提取方式2' in scenario and not is_residual))
        self.assertTrue(any('5,000美金' in text for scenario,text,is_residual in withdraw if '提取方式2' in scenario and not is_residual))
        self.assertTrue(any('45,000美金' in text for text in residual))
        self.assertTrue(any('92,500美金' in text for text in residual))
        self.assertTrue(any('56岁' in p.text and 'N/A' in p.text for p in original.paragraphs))

    @patch("advisor_access.api", return_value={"ok":True,"estimate_enabled":True})
    def test_interface(self, _features):
        app = AppTest.from_file(str(Path('app.py').resolve()), default_timeout=60).run()
        self.assertEqual([t.label for t in app.tabs], ["上传计划书", "免上传计划书", "保险企业家成长中心"])
        self.assertEqual(app.tabs[0].selectbox[0].options, app.tabs[1].selectbox[0].options)
        for code in ("TRST", "CIP2", "CIM3"):
            if code != "TRST":
                app.selectbox(key="estimate_type").set_value("一人重疾险").run()
                app.radio(key="estimate_health_product").set_value(code).run()
                app.number_input(key=code+"amt").set_value(120000 if code=="CIP2" else 90000).run()
                self.assertIn("3,370.8" if code=="CIP2" else "4,013.1", [m.value for m in app.metric])
            with patch.object(reports, "word", wraps=reports.word) as build:
                app.button(key=code).click().run()
                if code in ("CIP2","CIM3"):
                    self.assertIsNone(build.call_args.args[4])
            self.assertFalse(app.exception or app.error)
            self.assertEqual([x.label for x in app.get("download_button")],["Word 版","PDF 版","PNG A4 图片"])
        app.radio(key="estimate_health_product").set_value("CIP2").run()
        app.selectbox(key="CIP2smoke").select("吸烟").run()
        self.assertNotIn("CIP2",[b.key for b in app.button])
        self.assertFalse(app.exception)



if __name__ == '__main__':
    unittest.main()
