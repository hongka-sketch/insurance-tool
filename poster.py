"""由已填充的 Word 内容生成单张 A4，金额不从 PDF 截图识别。"""
import io
import math
import re
from pathlib import Path

import pymupdf as fitz
from docx import Document

from reports import CLAIM_NOTE, NAMES, fmt


def rgb(hexcode):
    return tuple(bytes.fromhex(hexcode)[i]/255 for i in range(3))


INK, MUTED, PAPER, WHITE, GOLD = map(rgb, ('132F40','526874','F5F5F1','FFFFFF','F3CE8A'))
THEMES = {'TRST':'08796C','CIM3':'345AA1','CIP2':'99513D'}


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
            if not t or re.match(r'^\d+岁(?:\s+|人士 年存)',t) or t.startswith(('不提取时','总保费','信守明天')):
                continue
            if t.startswith(('连续提取','分阶段提取')):
                title = t
            elif t.startswith("人民币按"):
                continue
            else:
                items.append((title if '退保价值' not in t else '提取后余额',t.removeprefix('提取后退保价值').strip()))
        return items
    items = []
    for name,*cells in rows(document):
        name = name.replace('\n','')
        lines = [' '.join(c.removesuffix(CLAIM_NOTE).split()) for c in cells]
        if name.startswith('各年龄'):
            name = '保障演示'
        items.append((name,'   /   '.join(lines)))
    return items


def savings_cards(items, paid):
    """只重排概览已有的金额。模板变化或阶段太多时保留原明细。"""
    cards, periods, missing = [], [], []
    number = r'([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)'
    for name, line in items:
        if name == '待核对':
            missing.append(line)
        elif name == '缴费计划':
            match = re.fullmatch('年存'+number+'美金（'+number+r'万人民币），存(\d+)年，\3年保费储蓄共为'+number+'万美金（'+number+'万人民币）。', line)
            if not match:
                return
            annual, yuan, years, total, converted = match.groups()
            cards.append(('缴费计划', years+' 年缴', [
                ('每年缴费 · 美元', annual, '约 '+yuan+' 万人民币'),
                ('累计缴费 · 美元', fmt(paid), total+' 万美元 ≈ '+converted+' 万人民币')]))
        elif name == '连续提取':
            match = re.fullmatch(r'(\d+) 至 (\d+) 岁，每年 '+number+' 美元，共 '+number+' 美元。', line)
            if not match:
                return
            start, end, annual, total = match.groups()
            cards.append(('连续领取', start+' 至 '+end+' 岁', [
                ('每年领取 · 美元',annual,''), ('累计领取 · 美元',total,'')]))
        elif line.startswith('共提取'):
            match = re.fullmatch('共提取 '+number+r' 美元。提取后退保价值为 (\d+) 岁 '+number+' 美元，101 岁 '+number+' 美元。', line)
            if not match or not periods:
                return
            total, age, first, last = match.groups()
            cards.append(('分段领取','独立方案',periods+[('累计领取',total,'美元')]))
            periods = []
        elif name.startswith('分阶段'):
            match = re.fullmatch(r'(\d+) 至 (\d+) 岁，每年提取 '+number+' 美元。',line)
            if not match:
                return
            start, end, annual = match.groups()
            periods.append((start+' 至 '+end+' 岁',annual,'每年 · 美元'))
        elif name == '提取后余额':
            match = re.fullmatch(r'(\d+) 岁 '+number+r' 美元\s*/\s*101 岁 '+number+' 美元',line)
            if not match:
                return
            age, first, last = match.groups()
        else:
            return
        if name == '提取后余额' or line.startswith('共提取'):
            cards.append(('领取后余额','退保价值',[
                (age+' 岁 · 美元',first,''), ('101 岁 · 美元',last,'')]))
    if 1 <= len(cards) <= 5 and not periods and all(len(cols)<=4 for _,_,cols in cards):
        return cards, missing


FONTS = {face: fitz.Font(fontfile=str(Path(__file__).with_name("fonts") / (face+".ttf")))
         for face in ("Body", "Strong", "Title")}


def width(text, size, face="Body"):
    return FONTS[face].text_length(text, fontsize=size)


def wrap(text, size, limit):
    lines = []
    line = ''
    for part in re.findall(r'[0-9][\d,.]*%?|[a-zA-Z]+|.',text,re.S):
        if part == '\n':
            lines.append(line)
            line = ''
            continue
        if line and width(line+part,size)>limit and part not in '，。；：）%、':
            if line.endswith('（'):
                part = '（'+part
                line = line[:-1]
            lines.append(line)
            line = ''
        line += part
    return lines+[line]


def render(product, people, doc):
    accent = rgb(THEMES[product])
    content = Document(io.BytesIO(doc))
    items = ledger(content, product)
    savings = savings_cards(items, people[0]['metrics'][1][1]) if product=="TRST" else None
    family = len(people)>1
    if not family:
        items = [(name, re.sub(r' +(?=[1-9]\. |\d+岁：)', '\n', t)) for name,t in items]
    with fitz.open() as out:
        page = out.new_page(width=800,height=1131.6)

        def rect(x,y,w,h,color):
            if w>0:
                page.draw_rect((x,y,x+w,y+h), color=None,fill=color)

        for face, font in FONTS.items():
            page.insert_font(fontname=face, fontbuffer=font.buffer)

        def text(x,y,t,size=15,color=INK,face="Body",limit=730):
            size = min(size, size*limit/max(1,width(t,size,face)))
            if not all(FONTS[face].has_glyph(ord(c)) for c in t):
                face = "china-s"
                size = min(size, limit/len(t))
            page.insert_text((x,y),t,fontname=face,fontsize=size,color=color)

        rect(0,0,800,1132,PAPER)
        rect(0,0,800,211,INK)
        # 右侧日出与层叠山脊，留出左侧标题和投保条件。
        for radius in (54,68,82):
            page.draw_circle((655,85),radius,color=rgb('385364'),width=.6)
        page.draw_circle((655,85),37,fill=GOLD,color=None)
        for level,color in enumerate(('436876','2A5060','1A3C4D')):
            ridge = [(x,135+level*23+19*math.sin(x/48+level*2)+6*math.cos(x/19))
                     for x in range(440,801,4)]
            page.draw_polyline([(400,210),*ridge,(800,210)],fill=rgb(color),color=None)
        rect(44,36,25,2,GOLD)
        text(81,42,product+'    /    USD',15,GOLD,"Strong")
        text(44,97,NAMES[product]+('   储蓄概览' if product=='TRST' else '   保障概览'),37,WHITE,"Title")
        text(45,136,f"家庭方案   /   {len(people)} 人" if family else people[0]['label'],16,WHITE,limit=395)
        rect(44,171,712,96,rgb('E2E6E3'))
        rect(44,168,712,96,WHITE)
        for j,(title,_) in enumerate(people[0]['metrics']):
            x=44+j*238
            if j:
                rect(x,187,1,58,rgb('DEE6E5'))
            text(x+20,197,('合计' if family else '')+title,14,MUTED)
            value = sum(p['metrics'][j][1] for p in people)
            text(x+20,239,fmt(value),30,accent,"Strong",198)

        y=293
        if not family:
            text(44,307,'不提取时的退保价值' if product=='TRST' else '各年龄身故或严重疾病保障',20,INK,"Strong")
            text(684,306,'单位   美元',13,MUTED)
            points=people[0]['points']
            peak=max(1,max(v for a,v in points))
            height=154 if product=='TRST' and len(items)<=4 else 97
            if savings and len(savings[0])==1:
                height=380
            baseline=370+height
            step=712/len(points)
            rect(44,baseline,712,1,rgb('CFDAD9'))
            for i,(age,value) in enumerate(points):
                x=44+step*(i+.5)
                h=height*value/peak
                color=accent if i==len(points)-1 else rgb('466878')
                rect(x-27,baseline-h,54,h,color)
                if h>4:
                    rect(x-27,baseline-h,54,3,GOLD)
                size=min(19,(step-8)/width(fmt(value),1,"Strong"))
                text(x-width(fmt(value),size,"Strong")/2,baseline-h-11,fmt(value),size,color,"Strong")
                label=f'{age} 岁'
                text(x-width(label,15)/2,baseline+25,label,15,MUTED)
            y=baseline+58
        text(44,y+10,'保单明细' if product=='TRST' else '保障与保费明细',20,INK,"Strong")
        text(615,y+9,'美元 : 人民币  ≈  1:7',14,MUTED)
        y+=29
        rect(44,y-2,712,2,accent)
        if savings:
            cards, missing = savings
            if missing:
                text(44,y+21,'  /  '.join(missing),14,MUTED)
                y+=34
            step=min(218,(1089-y)/len(cards))
            for i,(label,subtitle,cols) in enumerate(cards):
                top=y+i*step+7
                mid=top+(step-14)/2
                balance=label=='领取后余额'
                rect(90,top,666,step-14,INK if balance else WHITE)
                if i+1<len(cards):
                    rect(61,mid,2,step,rgb('B6CEC7'))
                page.draw_circle((62,mid),14,fill=INK if balance else accent,color=None)
                text(57,mid+5,str(i+1),14,GOLD if balance else WHITE,'Strong')
                text(110,mid-4,label,21,GOLD if balance else accent,'Title',124)
                text(111,mid+23,subtitle,15,WHITE if balance else MUTED,'Body',126)
                colwidth=508/len(cols)
                if balance:
                    amounts=[float(v.replace(',','')) for _,v,_ in cols]
                for j,(caption,value,note) in enumerate(cols):
                    x=248+j*colwidth
                    rect(x,mid-step*.25,1,step*.5,rgb('3C5864' if balance else 'DFE8E6'))
                    left=x+min(22,colwidth*.08)
                    limit=colwidth*.85
                    base=mid+(5 if note or balance else 21)
                    text(left,base-36,caption,15,WHITE if balance else MUTED,'Body',limit)
                    text(left,base,value,32,GOLD if balance else INK,'Title',limit)
                    if note:
                        text(left,base+26,note,15,accent,'Body',limit)
                    if balance:
                        rect(left,base+20,limit,4,rgb('405C69'))
                        rect(left,base+20,limit*amounts[j]/max(1,*amounts),4,GOLD)
        else:
            # 保留保障明细及换算金额。多人共用一张图时按实际文字量排版。
            for size in range(18,5,-1):
                lines=[(name,wrap(t,size,558)) for name,t in items]
                gap = min(90 if product=='TRST' else 22,(1085-y-sum(len(ls)*size*1.36 for _,ls in lines))/len(lines))
                if gap>=size*.55:
                    break
            if gap<0:
                raise ValueError("明细超过单页空间")
            for i,(name,ls) in enumerate(lines):
                h=len(ls)*size*1.36+gap
                rect(44,y,712,h,WHITE)
                rect(44,y,124,h,rgb('EBEFEE'))
                rect(44,y+h-0.7,712,.7,rgb('D7DFDE'))
                base=y+gap/2+size
                text(56,base,name,min(size,15),accent,"Strong",104)
                for j,line in enumerate(ls):
                    text(184,base+j*size*1.36,line,size,INK,limit=558)
                y+=h
        # 导出前校验原模板中每个完整数字均能在图上找到。
        def numbers(t):
            return set(re.findall(r'\d+(?:,\d{3})*(?:\.\d+)?',t))
        original = ' '.join(p.text for p in content.paragraphs)+' '+' '.join(' '.join(row) for row in rows(content))
        if numbers(original)-numbers(page.get_text()):
            raise ValueError('图片缺少原概览数值')
        pix = page.get_pixmap(matrix=fitz.Matrix(2480/800,3508/1131.6))
        pix.set_dpi(300,300)
        return pix.tobytes('png')
