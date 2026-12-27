"""由已填充的 Word 内容生成单张 A4，金额不从 PDF 截图识别。"""
import io
import re

import pymupdf as fitz
from docx import Document

from reports import NAMES, fmt


def rgb(hexcode):
    return tuple(bytes.fromhex(hexcode)[i]/255 for i in range(3))


INK, MUTED, PAPER, WHITE, GOLD = map(rgb, ('102F3B','47606A','F4F6F4','FFFFFF','F2BC66'))
THEMES = {'TRST':'087C71','CIM3':'38599C','CIP2':'82503F'}


def rows(document):
    for table in document.tables:
        for row in table.rows:
            cells = []
            last = None
            for cell in row.cells:
                if cell._tc is not last:
                    cells.append(cell.text.strip())
                    last = cell._tc
            yield cells


def ledger(document, product):
    if product == 'TRST':
        items = []
        title = '缴费计划'
        for p in document.paragraphs[1:]:
            t = p.text.strip()
            if '未覆盖' in t:
                items.append(("待核对",t))
                continue
            if not t or re.match(r'^\d+岁\s+',t) or t.startswith(('不提取时','总保费','信守明天')):
                continue
            if t.startswith(('连续提取','分阶段提取')):
                title = t
            elif t.startswith("人民币按"):
                items.append(("换算说明",t))
            else:
                items.append((title if '退保价值' not in t else '提取后余额',t.removeprefix('提取后退保价值').strip()))
        return items
    items = []
    for name,*cells in rows(document):
        name = name.replace('\n','')
        lines = [' '.join(c.split()) for c in cells]
        if name.startswith('各年龄'):
            name = '保障演示'
        items.append((name,'   /   '.join(lines)))
    return items


def width(text, size, bold=False):
    return sum(fitz.get_text_length(t, fontname='hebo' if bold else 'helv', fontsize=size)
               if t.isascii() else size*len(t) for t in re.findall(r'[ -~]+|[^ -~]+',text))


def wrap(text, size, limit):
    lines = []
    line = ''
    for part in re.findall(r'[0-9][\d,.]*%?|[a-zA-Z]+|.',text):
        if line and width(line+part,size)>limit:
            lines.append(line)
            line = ''
        line += part
    return lines+[line]


def render(product, people, source, doc):
    accent = rgb(THEMES[product])
    content = Document(io.BytesIO(doc))
    items = ledger(content, product)
    family = len(people)>1
    with fitz.open() as out:
        page = out.new_page(width=800,height=1131.6)

        def rect(x,y,w,h,color):
            if w>0:
                page.draw_rect((x,y,x+w,y+h), color=None,fill=color)

        def text(x,y,t,size=15,color=INK,bold=False,limit=730):
            size = min(size, size*limit/max(1,width(t,size,bold)))
            for run in re.findall(r'[ -~]+|[^ -~]+',t):
                face = ('hebo' if bold else 'helv') if run.isascii() else 'china-s'
                page.insert_text((x,y),run,fontname=face,fontsize=size,color=color)
                x += width(run,size,bold)

        rect(0,0,800,1132,PAPER)
        rect(0,0,800,202,INK)
        for i in range(15):
            page.draw_circle((740,212),85+11*i,color=(.13,.31,.36),width=1)
        rect(0,202,800,300,PAPER)
        page.draw_circle((702,72),26,fill=GOLD,color=None)
        text(44,44,product+'    /    USD',15,GOLD,True)
        text(44,103,NAMES[product]+('   储蓄概览' if product=='TRST' else '   保障概览'),36,WHITE)
        text(45,142,f"家庭方案   /   {len(people)} 人" if family else people[0]['label'],17,WHITE)
        metrics = people[0]['metrics']
        for j,(title,val) in enumerate(metrics):
            x=44+j*242
            rect(x,170,228,84,WHITE)
            rect(x,170,228,3,accent)
            text(x+15,198,('合计' if family else '')+title,14,MUTED)
            value = sum(p['metrics'][j][1] for p in people)
            text(x+15,237,fmt(value),28,accent,True,198)

        y=285
        if not family:
            text(44,300,'不提取时的退保价值' if product=='TRST' else '各年龄身故或严重疾病保障',21)
            text(545,300,'独立演示，不可累加  /  美元',13,MUTED)
            points=people[0]['points']
            peak=max(1,max(v for a,v in points))
            step = (265 if product=='TRST' and len(items)<=4 else 200)/len(points)
            for i,(age,value) in enumerate(points):
                cy=323+step*(i+.5)
                text(46,cy+5,f'{age} 岁',16)
                rect(122,cy-7,430,12,rgb('E0E8E6'))
                rect(122,cy-7,430*value/peak,12,accent if i<len(points)-1 else rgb('C88A34'))
                text(576,cy+6,fmt(value),19,INK,True,173)
            y=348+step*len(points)
        text(44,y+10,'保单明细' if product=='TRST' else '保障与保费明细',20)
        y+=29
        # 每行保留模板原文及换算金额。多人共用一张图时按实际文字量排版。
        for size in range(18,5,-1):
            lines=[(name,wrap(t,size,558)) for name,t in items]
            gap = min(39 if product=='TRST' else 22,(1047-y-sum(len(ls)*size*1.36 for _,ls in lines))/len(lines))
            if gap>=size*.55:
                break
        if gap<0:
            raise ValueError("明细超过单页空间")
        for i,(name,ls) in enumerate(lines):
            h=len(ls)*size*1.36+gap
            rect(44,y,712,h,WHITE if not i%2 else rgb('E8EFEE'))
            base=y+gap/2+size
            text(56,base,name,min(size,15),accent,True,115)
            for j,line in enumerate(ls):
                text(184,base+j*size*1.36,line,size,INK,False,558)
            y+=h
        rect(44,1063,712,1,accent)
        text(44,1087,source,14,accent)
        text(44,1111,'金额为美元，含非保证利益，实际金额可能更低。以正式建议书及条款为准。'+(' 人民币按 1:7 示意。' if product!='TRST' else ''),13,MUTED,limit=710)
        # 导出前校验原模板中每个完整数字均能在图上找到。
        def numbers(t):
            return set(re.findall(r'\d+(?:,\d{3})*(?:\.\d+)?',t))
        original = ' '.join(p.text for p in content.paragraphs)+' '+' '.join(' '.join(row) for row in rows(content))
        if numbers(original)-numbers(page.get_text()):
            raise ValueError('图片缺少原概览数值')
        pix = page.get_pixmap(matrix=fitz.Matrix(2480/800,3508/1131.6))
        pix.set_dpi(300,300)
        return pix.tobytes('png')
