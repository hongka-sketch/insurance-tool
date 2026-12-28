"""Original ten report templates are the source of truth, independent of visuals."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import unittest
from docx import Document
from docx.oxml.ns import qn
import reports

HASHES={
'four1.docx':'ecc8f7cd4cb20d01a847a1ec9a1890393fc08f4efa87c272b020a6cb3e1ae5a2',
'four2.docx':'b9fb9ad4d4019cdbaec5ca74ffdbd36052c9f5888d96f187ad66f86aba9b7e60',
'one1.docx':'5c758d20b148c9e594064df4c56e96ace3ed1aa6fe5b0f13ffc13694433392d3',
'one2.docx':'95577f40b968a32c799abd982375fa3bd4448b67ab2451c6aaed8520c1cd1606',
'savings1.docx':'8f29c8bcdc1ec5af6997e8f49dee2c245440488a403d699842d8da4746be6f9e',
'savings2.docx':'e1d6a627c5ae50335d079d3d750ab57438920a927576a5419f5cb7df64e1b0e9',
 'three1.docx':'57e691dbcd9ed0c3b8b92e96b0b69f2c98118e441d06e3d75a537fdb30e8daac',
 'three2.docx':'c01ce28a52c33fb223b15626433ce9a3dde718c072879266ffc8c2b154e56f7a',
 'two1.docx':'c73ef712829054da8e6bdc7af131f4a4918881058a252c4103b5950c8c1ff9dd',
 'two2.docx':'42666b5b0dc7ea140760e17588f68e5ed003f202460df42370de549a96cffa30',
}

def attrs(p):
    return p._p.pPr.xml if p._p.pPr is not None else None

def run_styles(p):
    return [r._r.rPr.xml if r._r.rPr is not None else None for r in p.runs]

class OriginalTemplateTests(unittest.TestCase):
    def test_source_templates_locked(self):
        for file,digest in HASHES.items():
            self.assertEqual(sha256(Path(file).read_bytes()).hexdigest(),digest,file)

    def test_eight_health_original_layout(self):
        for name in [x for x in HASHES if not x.startswith('savings')]:
            n=['one','two','three','four'].index(name[:-6])+1
            values={}; people=[]
            for i in range(n):
                suffix=str(i) if i else ''
                values.update({k+suffix:v for k,v in zip('abcdefgh',[40+i,10,20,2500.5+i,150000,180000,220000,350000])})
                people.append(dict(label=f'{40+i} 岁 · 男 · 不吸烟 · 20 年缴',term=20,extra=True,metrics=[('初始保额',100000)]))
            original=Document(name)
            result=Document(BytesIO(reports.word(name,'CIP2' if name[-6]=='1' else 'CIM3',values,people,None)))
            self.assertEqual(original.sections[0]._sectPr.xml,result.sections[0]._sectPr.xml,name)
            before,after=original.tables[0],result.tables[0]
            self.assertEqual(before._tbl.tblPr.xml,after._tbl.tblPr.xml,name)
            self.assertEqual(before._tbl.tblGrid.xml,after._tbl.tblGrid.xml,name)
            self.assertEqual(len(before.rows),len(after.rows),name)
            for ri,(br,ar) in enumerate(zip(before.rows,after.rows)):
                for bc,ac in zip(br.cells,ar.cells):
                    self.assertEqual(bc._tc.tcPr.xml,ac._tc.tcPr.xml,name)
                    self.assertEqual(len(bc.paragraphs),len(ac.paragraphs),name)
                    for bp,ap in zip(bc.paragraphs,ac.paragraphs):
                        self.assertEqual(attrs(bp),attrs(ap),name)
                        self.assertEqual(run_styles(bp),run_styles(ap),name)
                        if ri!=1:self.assertEqual(reports.fill_text(bp.text,values),ap.text,name)
            self.assertNotIn('吸烟',''.join(c.text for c in after.rows[1].cells))

    def test_original_savings_fixed_text_kept(self):
        v=dict(a=7,b=10000,c=5,d=61,e=85,f=9000,s=85,g=59616,h=119182,i=100528,j=222875,k=426930,l=801557,m=1504801)
        stage=reports.stage_lines([(19,22,4000),(31,31,10000),(61,85,9000)],85,43000,90000)
        for name in ('savings1.docx','savings2.docx'):
            original=Document(name);result=Document(BytesIO(reports.word(name,'TRST',v,[],None,stage)))
            self.assertEqual(original.sections[0]._sectPr.xml,result.sections[0]._sectPr.xml,name)
            self.assertEqual(len(original.paragraphs),len(result.paragraphs),name)
            for p,q in zip(original.paragraphs,result.paragraphs):
                self.assertEqual(attrs(p),attrs(q),name);self.assertEqual(run_styles(p),run_styles(q),name)
                if '{' not in p.text:self.assertEqual(p.text,q.text,name)
            self.assertTrue(any('备注' in p.text for p in result.paragraphs))

if __name__=='__main__':unittest.main()
