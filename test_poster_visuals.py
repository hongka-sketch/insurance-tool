"""PNG layout checks use the same Word entry point as the application.
All people and amounts below are fictitious; no personal plan or database needed.
"""
from io import BytesIO
import re
import unittest
from unittest.mock import patch
from docx import Document
import pymupdf
import poster
import reports


AMOUNT = r'\d+(?:,\d{3})*(?:\.\d+)?'


def numeric_literals(text):
    # The original Word includes numbered prose bullets; list ordinals are not
    # policy figures. All actual age, dollar, RMB, count, percentage figures remain.
    text = re.sub(r'(?<!\d)[1-6]\.\s+(?=[\u4e00-\u9fff])', '', text)
    return set(re.findall(AMOUNT, text))


def text_from_doc(doc):
    document=Document(BytesIO(doc))
    return '\n'.join([p.text for p in document.paragraphs] +
                     [cell.text for table in document.tables for cell in table._cells])


def render_and_check(test, product, people, doc):
    orig=pymupdf.Page.insert_text
    with patch.object(pymupdf.Page, 'insert_text', autospec=True, side_effect=orig) as draw:
        png=poster.render(product,people,doc)
    text='\n'.join(c.args[2] for c in draw.call_args_list)
    test.assertFalse(numeric_literals(text_from_doc(doc))-numeric_literals(text))
    pix=pymupdf.Pixmap(png)
    test.assertEqual((pix.width,pix.height,pix.xres,pix.yres),(2480,3508,300,300))
    test.assertFalse(any('以正式计划书' in c.args[2] or '以正式建议书' in c.args[2] for c in draw.call_args_list))
    for p in people:
        for _,amount in p['points']:
            test.assertIn(reports.fmt(amount),text)
    return text


class PosterVisualTests(unittest.TestCase):
    def test_health_single_family_and_mixed(self):
        for product in ('CIP2','CIM3'):
            for count in range(1,5):
                for mixed in (False,True):
                    with self.subTest(product=product,count=count,mixed=mixed):
                        values={};people=[]
                        for i in range(count):
                            age=38+i;amount=(111000+10000*i) if mixed else 150000
                            term=15 if mixed and i%2 else 20
                            premium=2300.13+i*25
                            pts=[201001+i*17000,320007+i*21000,450123+i*26000,781257+i*51000]
                            extra=not mixed or i%2==0
                            suffix=str(i) if i else ''
                            values.update({k+suffix:v for k,v in zip('abcdefgh',[age,amount/10000 if amount%10000 else amount//10000,term,premium,*pts])})
                            people.append(dict(label=f'{age} 岁 · 男 · 不吸烟 · {term} 年缴',term=term,extra=extra,
                                               metrics=[('初始保额',amount),('每年保费',premium),('累计保费',premium*term)],points=list(zip([66,76,86,96],pts))))
                        template=('one','two','three','four')[count-1]+('1' if product=='CIP2' else '2')+'.docx'
                        doc=reports.word(template,product,values,people,'由上传文件整理，请核对原件' if mixed else None)
                        text=render_and_check(self,product,people,doc)
                        self.assertIn('各年龄身故或严重疾病保障',text)
                        self.assertIn('核心保障权益',text)
                        for rec in poster.health_groups(Document(BytesIO(doc)),people)[0]:
                            for key in ('base','annual','total'):
                                self.assertIn(rec[key][0] if count>1 or key=='base' else rec[key][0].removesuffix('美元'),text)
                                self.assertIn(rec[key][1],text)
                            for age,v,rmb in rec['points']:
                                self.assertIn(rmb+'万人民币',text)
                        if mixed and count>1: self.assertIn('本方案未含额外保障',text)

    def test_savings_continuous_and_staged(self):
        for mode in ('none','continuous','dual','three_stage','four_stage','missing'):
            with self.subTest(mode=mode):
                v=dict(a=40,b=10000,c=5,i=110007,j=150002,k=210005,l=400009,m=700003)
                stages=[]
                if mode in ('continuous','dual'): v.update(d=51,e=90,f=4007,g=10101,h=20202,s=90)
                if mode in ('dual','three_stage','four_stage'):
                    periods=[(51,60,3031),(61,70,5017),(71,75,8003)]
                    if mode=='four_stage':periods.append((76,90,12007))
                    stages=reports.stage_lines(periods,periods[-1][1],45097,92503)
                if mode=='missing':v['i']=None
                pts=[(age,v[k]) for age,k in zip((56,66,76,86,96),'ijklm') if v[k] is not None]
                person=dict(label='40 岁 · 5 年缴 · 美元保单',metrics=[('每年保费',10000),('累计保费',50000),('96 岁演示',700003)],points=pts)
                doc=reports.word('savings1.docx','TRST',v,[],'不提取金额为历史估算或手填',stages)
                text=render_and_check(self,'TRST',[person],doc)
                self.assertIn('不提取时的退保价值',text)
                if 'f' in v:self.assertIn('连续领取',text)
                if stages:self.assertIn('分段领取',text)
                if mode=='missing':self.assertIn('未覆盖',text)
                self.assertNotIn('累计领取 · 美元',text if mode=='none' else '')


if __name__=='__main__':unittest.main()
