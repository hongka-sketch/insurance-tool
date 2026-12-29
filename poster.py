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
    for part in re.findall(r'[0-9][\d,.]*%?(?:万?美元|万?美金|万?人民币|岁|年|次)?|[a-zA-Z]+|.',text,re.S):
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


# All client-facing labels are taken from the existing overview, with monetary
# figures preserved verbatim. Charts are illustrations of those figures only.
NUM = r'\d+(?:,\d{3})*(?:\.\d+)?'
MONEY = rf'({NUM})\s*(万?美金|万?美元|万?人民币)'
BG = rgb('F7F6F2')
NAVY = rgb('142B3D')
LINE = rgb('D6E0DF')
TINT = rgb('EEF3F2')
BRONZE = rgb('C4A66A')
DARKGOLD = rgb('826A35')


def number_value(t):
    return float(t.replace(',', ''))


def tidy(t):
    return re.sub(r'\s+', ' ', t).strip()


def money_parts(t):
    return [''.join(m.groups()).replace('美金','美元') for m in re.finditer(MONEY,t)]


def compact(t):
    return tidy(t).replace('美金','美元').replace('大病','重疾')


def health_groups(document, people):
    """Read each actual Word group. Shared cells are broadcast, distinct people
    are never inferred from another person's numbers, age, or bonus."""
    result, covers, extras = [], [], []
    for table in document.tables:
        rr=[]
        for row in table.rows:
            cells=[]; last=None
            for c in row.cells:
                if c._tc is not last:
                    cells.append(c.text.strip()); last=c._tc
            rr.append(cells)
        member=next(r for r in rr if r[0] in ('家庭成员','受保人'))
        count=len(member)-1
        def vals(prefix):
            return next(r[1:] for r in rr if prefix(r[0].replace('\n','')))
        def at(v,i):
            return v[i] if len(v)>1 else v[0]
        plan=vals(lambda s:s.startswith('计划'))
        base=next((r[1:] for r in rr if r[0] in ('初始保额','起始保额')),plan)
        term=vals(lambda s:s=='供款期')
        yearly=vals(lambda s:'每年' in s and not s.startswith('全家'))
        total=vals(lambda s:s[0].isdigit() and ('总保费' in s or '总储蓄' in s))
        projected=vals(lambda s:s.startswith('各年龄') or s.startswith('不同年纪'))
        benefits=vals(lambda s:s=='保障内容')
        family=next((r[1] for r in rr if r[0].startswith('全家')), '')
        if family: extras.append(compact(family))
        for i in range(count):
            person=people[len(result)]
            age_row=at(projected,i)
            point_matches=list(re.finditer(rf'(\d+)岁[：:]\s*({NUM})\s*美金\s*[（(]\s*({NUM})\s*万人民币[）)]',age_row))
            if len(point_matches)!=len(person['points']):
                raise ValueError('无法对应原概览的年龄保障金额')
            points=[(int(m[1]),m[2],m[3]) for m in point_matches]
            if any(a!=b or number_value(v)!=n for (a,v,_),(b,n) in zip(points,person['points'])):
                raise ValueError('原概览与年龄保障金额不一致')
            # A plan can omit explicit basic cover in its name (notably one2);
            # the dedicated row or original plan gives the same actual amount.
            base_values=money_parts(at(base,i))
            if len(base_values)<2:
                raise ValueError('原概览初始保额资料不足')
            annual_values=money_parts(at(yearly,i)); total_values=money_parts(at(total,i))
            if len(annual_values)<2 or len(total_values)<2:
                raise ValueError('原概览保费资料不足')
            bonus=compact(age_row[:point_matches[0].start()]).strip()
            if person.get('extra'):
                # Preserve exact original period and optional sums, but condense
                # repeated words in the displayed expression.
                bonus=bonus.replace('投保前','前').replace('额外送','附加').replace('（送50%保额）','（+50%）')
            else:
                bonus='本方案未含额外保障'
            result.append({'label':person['label'],'base':base_values[:2],
                           'annual':annual_values[:2],'total':total_values[:2],
                           'term':compact(at(term,i)), 'points':points,'bonus':bonus,
                           'ratio':next(iter(re.findall(rf'86岁[^。]*?是大人的({NUM})倍',age_row)),None)})
            covers.append(at(benefits,i))
    if len(result)!=len(people):
        raise ValueError('原概览与受保人数量不一致')
    return result,covers,extras


def cover_details(covers, product):
    """Use the existing overview's disease categories, percentages and examples.
    Remove verbal duplication, never substitute recalculated example values."""
    detail=[]
    for body in covers:
        chunks=re.split(r'(?<!\d)(?=[1-6]\.\s+)',body)
        disease=compact(chunks[0]).replace('（包括',' · ').replace('）','')
        parts=[re.sub(r'^[1-6]\.\s+','',compact(p)) for p in chunks[1:] if p.strip()]
        if len(parts)<2:
            raise ValueError('原概览保障内容无法匹配')
        amounts=money_parts(parts[0])
        # Formula in the source repeats the base; preserve the distinct displayed
        # base and actual example endpoints exactly, even if an example is generic.
        early='轻疾例 '+amounts[0]+'；'+amounts[-2]+' / '+amounts[-1] if len(amounts)>=3 else parts[0]
        main=money_parts(parts[1])
        if product=='CIP2':
            # 96-year example: retain benefit, basic sum and dividend exactly.
            next_line='96岁例 '+main[0]+' = '+main[1]+' 基本 + '+main[2]+' 红利' if len(main)>=3 else parts[1]
            detail.append((disease,early,next_line,''))
        else:
            death=money_parts(parts[2]) if len(parts)>2 else []
            pension=money_parts(parts[-1]);
            # One-person and family templates express pension in different units;
            # the last literal amount remains untouched.
            next_line='最高示意 '+main[-1]+' · 身故 '+death[-1] if main and death else parts[1]
            pension_line='终身年金例 '+pension[-1]+'/年' if pension else parts[-1]
            detail.append((disease,early,next_line,pension_line))
    return detail


def _render_modern(product, people, doc):
    accent = rgb(THEMES[product])
    content = Document(io.BytesIO(doc))
    items=ledger(content,product)
    family=len(people)>1
    with fitz.open() as out:
        page=out.new_page(width=800,height=1131.6)
        for face,font in FONTS.items(): page.insert_font(fontname=face,fontbuffer=font.buffer)

        def rect(x,y,w,h,color):
            if w>0 and h>0: page.draw_rect((x,y,x+w,y+h), color=None,fill=color)

        def text(x,y,t,size=15,color=INK,face='Body',limit=730,align='left'):
            t=str(t)
            size=min(size,size*limit/max(1,width(t,size,face)))
            if not all(FONTS[face].has_glyph(ord(c)) for c in t):
                face='china-s';size=min(size,limit/max(1,len(t)))
            length=width(t,size,face) if face in FONTS else size*len(t)
            if align=='right':x-=length
            elif align=='center':x-=length/2
            page.insert_text((x,y),t,fontname=face,fontsize=size,color=color)

        def lines(x,y,t,size=13,color=MUTED,face='Body',limit=650,step=None):
            step=step or size*1.35
            for line in wrap(t,size,limit):
                text(x,y,line,size,color,face,limit);y+=step
            return y

        def section(y,name,sub=''):
            rect(36,y-16,4,24,BRONZE)
            text(48,y+2,name,21,NAVY,'Strong')
            if sub: text(764,y,sub,13,MUTED,'Body',limit=360,align='right')

        rect(0,0,800,1132,BG)
        rect(0,0,800,165,NAVY)
        rect(36,27,27,2,BRONZE)
        text(75,33,'保险计划概览  /  USD',12,GOLD,'Strong')
        # Abstract refined linework, not a speculative upward return curve.
        for i in range(7):
            x=690+i*14
            page.draw_line((x-95,0),(x+28,166),color=rgb('2C4558'),width=0.8)
        text(36,85,{'TRST':'储蓄险','CIP2':'单次保','CIM3':'多次保'}[product]+' 计划书',36,WHITE,'Title')
        text(38,114,f'家庭方案 · {len(people)} 位受保人（独立保单）' if family else people[0]['label'],17,WHITE,'Body',limit=675)
        text(764,117,'美元计价',12,GOLD,'Strong',align='right')
        # Unified 3 KPI tiles. Chart labels use the original document amounts,
        # top cards preserve the previous PNG summary totals.
        for j,(label,_) in enumerate(people[0]['metrics']):
            x=36+j*246
            rect(x,139,236,103,WHITE)
            rect(x,139,236,3,accent if j!=2 else BRONZE)
            text(x+14,166,('合计' if family else '')+label,13,MUTED,'Strong',limit=208)
            text(x+14,205,fmt(sum(p['metrics'][j][1] for p in people)),30,NAVY,'Title',limit=208)
            text(x+14,227,'美元',12,accent,'Strong',limit=208)

        if product=='TRST':
            savings=savings_cards(items,people[0]['metrics'][1][1]);
            if not savings:
                # Irregular uploaded schedules can have more than three stages;
                # parse those stages as long as they fit on the A4 image below.
                savings=_all_savings_cards(items,people[0]['metrics'][1][1])
            cards,missing=savings
            pay=cards[0]
            # Existing Word monetary units / exchange assumptions remain literal.
            for j,(_,_,note) in enumerate(pay[2]):
                text(48+j*246,256,note,13,MUTED,limit=236)
            section(291,'不提取时的退保价值','不同年龄为独立演示 · 美元')
            points=people[0]['points']
            peak=max(1,max(v for _,v in points)); step=728/max(1,len(points))
            y0,base=332,490
            rect(36,307,728,216,WHITE)
            for i in range(1,4):
                yy=base-(base-y0)*i/4
                page.draw_line((48,yy),(752,yy),color=LINE,width=.6,dashes='[2 3]')
            page.draw_line((48,base),(752,base),color=LINE,width=.8)
            for i,(age,amt) in enumerate(points):
                x=36+step*(i+.5);h=(base-y0)*amt/peak
                rect(x-31,base-h,62,h,accent if i==len(points)-1 else rgb('729D99'))
                if h>4: rect(x-31,base-h,62,3,BRONZE)
                text(x,base-h-9,fmt(amt),18,NAVY,'Strong',limit=step-10,align='center')
                text(x,base+20,f'{age} 岁',15,MUTED,'Strong',align='center')
            y=545
            if missing:
                y=lines(44,y,' · '.join(missing).replace('未覆盖，待核对','未覆盖 · 待核对'),13,MUTED,limit=710)+5
            draw_cards=cards[1:]
            if draw_cards:
                section(y+2,'领取方案与期末余额','不同方案独立 · 不可相加')
                y+=23
                # Paired scenarios: separate withdrawals from residual values.
                # Each stage has visually labeled span, annual amount and total.
                blocks=[]
                for label,sub,cols in draw_cards:
                    rows_count=math.ceil(len(cols)/3) if len(cols)>3 else 1
                    blocks.append((label,sub,cols,rows_count))
                available=1064-y
                total_rows=sum(r for *_,r in blocks)
                row_h=min(106,(available-29*len(blocks))/max(1,total_rows))
                if row_h<38: raise ValueError('领取阶段过多，单张 A4 无法清楚显示')
                for idx,(label,sub,cols,rc) in enumerate(blocks):
                    h=26+row_h*rc
                    balance=label=='领取后余额'
                    bg=NAVY if balance else WHITE
                    rect(36,y,728,h-5,bg)
                    text(50,y+20,label,17,GOLD if balance else accent,'Strong')
                    text(750,y+20,sub,13,WHITE if balance else MUTED,align='right')
                    for i,(caption,value,note) in enumerate(cols):
                        per=min(3,len(cols)); r,c=divmod(i,per);cw=700/per
                        left=50+c*cw;top=y+24+r*row_h
                        if c: rect(left-9,top+5,1,row_h-11,rgb('4B5E6D') if balance else LINE)
                        text(left,top+min(19,row_h*.28),caption,14,WHITE if balance else MUTED,'Strong',limit=cw-14)
                        text(left,top+min(50,row_h*.67),value,24,GOLD if balance else NAVY,'Title',limit=cw-14)
                        if note: text(left,top+row_h-9,note,12,WHITE if balance else MUTED,'Body',limit=cw-14)
                        elif balance: rect(left,top+row_h-12,cw-15,3,rgb('415766'))
                        if balance:
                            maxval=max(1,*(number_value(v) for _,v,_ in cols))
                            rect(left,top+row_h-12,(cw-15)*number_value(value)/maxval,3,BRONZE)
                    y+=h
            else:
                # No withdrawal: accentuate the exact figures rather than inventing
                # a hypothetical income or rate beyond the original illustration.
                section(y+6,'保单缴费计划','不提取情景')
                rect(36,y+28,728,175,WHITE)
                text(50,y+57,pay[1],19,accent,'Strong')
                for j,(caption,value,note) in enumerate(pay[2]):
                    x=50+j*354
                    text(x,y+93,caption,15,MUTED,'Strong')
                    text(x,y+134,value,31,NAVY,'Title',limit=325)
                    text(x,y+163,note,13,MUTED,limit=325)
                text(36,y+245,'仅展示原概览中已有的年龄及退保价值。',15,MUTED)
        else:
            records,covers,family_conversion=health_groups(content,people)
            # Each column is an actual member's original overview. The chart uses
            # one common scale and direct labels, so equal bar lengths equal value.
            n=len(records); left=36; full=728; label_col=100; cw=(full-label_col)/n
            if not family:
                r=records[0]
                # A single insured person doesn't need a repeated comparison
                # table: show his or her exact source figures beneath the KPIs.
                for j,key in enumerate(('base','annual','total')):
                    us,rmb=r[key]
                    caption=(us+' / ' if key=='base' else '')+rmb
                    text(48+j*246,257,caption,14,MUTED,limit=222)
                section(292,'前 10 年额外保障',r['term']+'缴费')
                rect(36,307,728,82,TINT)
                if people[0].get('extra'):
                    text(50,346,'+50%',28,accent,'Title',limit=150)
                    text(50,370,'额外保额',14,MUTED,'Strong')
                else:
                    text(50,352,'未附加',22,accent,'Title',limit=150)
                bonus_text=r['bonus'].replace('前10年，送50%保额','').strip()
                lines(226,337,bonus_text,15,NAVY,'Body',limit=518,step=20)
                section(423,'各年龄身故或严重疾病保障','含非保证红利 · 美元')
                rect(36,440,728,295,WHITE)
                peak=max(1,max(number_value(v) for _,v,_ in r['points']));step=728/4;base=655;chart_h=155
                for j in range(1,4):
                    yy=base-chart_h*j/4
                    page.draw_line((50,yy),(750,yy),color=LINE,width=.6,dashes='[2 3]')
                page.draw_line((50,base),(750,base),color=LINE,width=.8)
                for i,(age,v,rmb) in enumerate(r['points']):
                    x=36+step*(i+.5);h=number_value(v)/peak*chart_h
                    rect(x-37,base-h,74,h,BRONZE if i==3 else accent)
                    text(x,base-h-12,v,20,NAVY,'Strong',limit=step-16,align='center')
                    text(x,base+23,f'{age} 岁',16,MUTED,'Strong',align='center')
                    text(x,base+46,rmb+'万人民币',13,MUTED,limit=step-16,align='center')
                y=768
            else:
                if family_conversion:
                    for idx,t in enumerate(dict.fromkeys(family_conversion)):
                        text(36,255+idx*15,'全家每年 · '+t,12,MUTED,limit=720)
                start=284
                section(start,'受保人及缴费','金额单位 · 美元；人民币为示意')
                top=start+16; rowh=38
                rect(left,top,full,171,WHITE)
                for i,record in enumerate(records):
                    x=left+label_col+i*cw
                    rect(x,top,cw-2,30,TINT)
                    text(x+cw/2,top+19,f'第 {i+1} 人' if family else '个人方案',14,accent,'Strong',align='center')
                    text(x+cw/2,top+43,record['label'].replace('  ',' '),11 if n>2 else 13,NAVY,'Strong',limit=cw-8,align='center')
                    for j,key in enumerate(('base','annual','total')):
                        yy=top+67+j*rowh
                        us,rmb=record[key]
                        text(x+cw/2,yy,us,17,NAVY,'Strong',limit=cw-8,align='center')
                        text(x+cw/2,yy+16,rmb,11,MUTED,limit=cw-8,align='center')
                    if i: rect(x-1,top+31,1,135,LINE)
                for j,t in enumerate(('初始保额','每年保费','累计保费')):
                    yy=top+67+j*rowh
                    text(left+12,yy,t,13,MUTED,'Strong',limit=85)
                    if j: rect(left+8,yy-18,full-16,.6,LINE)
                y=top+178
                # Bonus details differ per member; no family-wide assumption.
                rect(left,y,full,66,TINT)
                text(left+12,y+22,'前 10 年',14,accent,'Strong',limit=85)
                text(left+12,y+41,'额外保障',12,MUTED)
                for i,record in enumerate(records):
                    x=left+label_col+i*cw
                    s=11.5 if n>2 else 13
                    bonus=record['bonus']
                    # Split naturally after the age interval or punctuation, rather
                    # than making a long horizontal row of source prose.
                    ls=wrap(bonus,s,cw-12)
                    if len(ls)>4: s=max(10,s*4/len(ls));ls=wrap(bonus,s,cw-12)
                    for j,line in enumerate(ls): text(x+6,y+16+j*min(14,47/max(1,len(ls)-1)),line,s,NAVY,limit=cw-12)
                y+=92
                section(y,'各年龄身故或严重疾病保障','含非保证红利 · 同一数值尺度 · 美元')
                y+=18; peak=max(1,max(number_value(v) for r in records for _,v,_ in r['points']))
                rh=45
                rect(left,y,full,4*rh+24,WHITE)
                text(left+12,y+16,'演示年龄',12,MUTED,'Strong')
                for i in range(n):
                    x=left+label_col+i*cw
                    text(x+cw/2,y+16,f'第 {i+1} 人' if family else '保障金额 / 人民币示意',12,accent,'Strong',limit=cw-8,align='center')
                for pidx in range(4):
                    yy=y+24+pidx*rh
                    text(left+12,yy+23,str(records[0]['points'][pidx][0])+' 岁',15,NAVY,'Strong')
                    if pidx:rect(left+8,yy,full-16,0.6,LINE)
                    for i,record in enumerate(records):
                        age,v,rmb=record['points'][pidx];x=left+label_col+i*cw+7
                        text(x,yy+15,v,16,NAVY,'Strong',limit=cw-14)
                        text(x+cw-14,yy+29,rmb+'万人民币',10,MUTED,limit=cw-14,align='right')
                        rect(x,yy+34,cw-14,4,TINT)
                        rect(x,yy+34,(cw-14)*number_value(v)/peak,4,accent if pidx<3 else BRONZE)
                y+=4*rh+48
                comparisons=[(i+1,r['ratio']) for i,r in enumerate(records) if r.get('ratio')]
                if comparisons:
                    text(44,y-12,'86岁保障比较 · '+'；'.join(f'第{i}人为第1人的{v}倍' for i,v in comparisons),13,MUTED,limit=716)
                    y+=15
            section(y,'核心保障权益','按原概览整理')
            y+=17
            detail=cover_details(covers,product)
            # Shared clauses shown once as visual fact cards. Different per-person
            # original examples below retain their own amounts/units.
            if product=='CIP2':
                cards=[('74 种','疾病保障','56种重疾 · 18种轻疾'),
                       ('3 次','早期疾病','每次20%–25% 基本保额'),
                       ('1 次','重疾或身故','100%基本保额 + 当年分红')]
            else:
                cards=[('127 种','疾病保障','56重疾 · 49轻疾；15儿童病况 · 7次级严重儿童病况'),
                       ('20%–25%','早期疾病','每次基本保额'),
                       ('高达 10 次','大病保障','每次100%基本保额'),
                       ('100%','重疾后身故保障','1次 · 基本保额'),
                       ('保费豁免','重疾及亲子','亲子豁免至26岁' if any('26岁' in c for c in covers) else '按保单约定适用'),
                       ('6% / 年','老年病年金','帕金森及严重脑退化 · 终身')]
            per=3; cwh=728/per; cardh=61
            for i,(big,caption,note) in enumerate(cards):
                r,c=divmod(i,per);x=36+c*cwh; yy=y+r*cardh
                rect(x,yy,cwh-5,cardh-5,WHITE)
                text(x+10,yy+22,big,18,accent,'Strong',limit=cwh-20)
                text(x+10,yy+38,caption,13,NAVY,'Strong',limit=cwh-20)
                text(x+10,yy+51,note,10,MUTED,limit=cwh-20)
            y+=math.ceil(len(cards)/per)*cardh+4
            # Preserve distinct example amounts in a compact 1–4-column grid.
            examples=[]
            for i,d in enumerate(detail):
                vals=tuple(x for x in d[1:] if x)
                if not any(vals==v for _,v in examples): examples.append((i,vals))
            count=len(examples); cell=728/max(1,count)
            for j,(i,vals) in enumerate(examples):
                x=36+j*cell
                text(x+8,y+14,f'金额例 · 第{i+1}人' if family and count>1 else '原概览金额例',12,accent,'Strong',limit=cell-15)
                yy=y+28
                for v in vals:
                    yy=lines(x+8,yy,v,11.5 if count<3 else 10,MUTED,limit=cell-16,step=12)
                if yy>1082: raise ValueError('保障例子超出 A4 空间')
        # Small, legible and always present. These are qualifications, not a
        # marketing promise. Never describe the age illustrations as guarantees.
        rect(0,1089,800,43,NAVY)
        text(36,1106,'美元 : 人民币 ≈ 1:7'+(' · 提取将影响后续保单价值。' if product=='TRST' else ' · 各年龄保障演示含非保证红利。'),12,WHITE,limit=728)
        text(36,1122,'各年龄金额为独立演示，不可相加。' if product=='TRST' else (CLAIM_NOTE if any(CLAIM_NOTE in c.text for table in content.tables for c in table._cells) else '身故或严重疾病保障金额 · 美元'),11,GOLD,limit=728)

        # Original full amount coverage guard. Ignore only decimal-independent
        # item ordinals in benefit bullets; do not ignore real source figures.
        def numbers(t):return set(re.findall(NUM,t))
        original=' '.join(p.text for p in content.paragraphs)+' '+' '.join(' '.join(r) for r in rows(content))
        original=re.sub(r'(?<!\d)[1-6]\.\s+(?=[\u4e00-\u9fff])','',original)
        missing_numbers=numbers(original)-numbers(page.get_text())
        if missing_numbers:
            raise ValueError('图片缺少原概览数值: '+','.join(sorted(missing_numbers)))
        pix=page.get_pixmap(matrix=fitz.Matrix(2480/800,3508/1131.6))
        pix.set_dpi(300,300)
        return pix.tobytes('png')


def _all_savings_cards(items,paid):
    # Similar to the existing parser, but never limit the number of uploaded
    # withdrawal stages to the UI's typical 2 or 3. The renderer will check fit.
    cards=[];periods=[];missing=[]
    for name,line in items:
        if name=='待核对':missing.append(line)
        elif name=='缴费计划':
            data=savings_cards([(name,line)],paid)
            if not data: raise ValueError('缴费信息无法匹配原概览')
            cards.extend(data[0])
        elif name=='连续提取' or (name=='提取后余额' and not line.startswith('共提取')):
            data=savings_cards([(name,line)],paid)
            if not data: raise ValueError('连续提取信息无法匹配原概览')
            cards.extend(data[0])
        elif line.startswith('共提取'):
            m=re.fullmatch(rf'共提取 ({NUM}) 美元。提取后退保价值为 (\d+) 岁 ({NUM}) 美元，101 岁 ({NUM}) 美元。',line)
            if not m or not periods: raise ValueError('分阶段领取合计无法匹配原概览')
            total,age,first,last=m.groups()
            cards.append(('分段领取','独立方案',periods+[('累计领取',total,'美元')]))
            cards.append(('领取后余额','退保价值',[(age+' 岁 · 美元',first,''),('101 岁 · 美元',last,'')]))
            periods=[]
        elif name.startswith('分阶段'):
            m=re.fullmatch(rf'(\d+) 至 (\d+) 岁，每年提取 ({NUM}) 美元。',line)
            if not m: raise ValueError('分阶段领取信息无法匹配原概览')
            a,b,v=m.groups();periods.append((a+' 至 '+b+' 岁',v,'每年 · 美元'))
        else:raise ValueError('未知原概览字段')
    if periods or not cards:raise ValueError('分阶段领取信息不完整')
    return cards,missing


def _legacy_policy_groups(document):
    """Only the literal filled Word is authoritative, including its precision."""
    for table in document.tables:
        rr=[]
        for row in table.rows:
            cells=[];last=None
            for c in row.cells:
                if c._tc is not last:cells.append(c.text.strip());last=c._tc
            if cells:rr.append(cells)
        yield rr


def _legacy_amounts(text):
    # Retain spelling, denomination and decimals (e.g. 1.0, 万美金, 元人民币/月).
    return [m[0] for m in re.finditer(rf'{NUM}\s*(?:万)?(?:美金|美元|人民币|元人民币)(?:/年|/月)?',text)]


def _legacy_health(document):
    members=[];family=[]
    for rows_ in _legacy_policy_groups(document):
        def values(match):
            return next((r[1:] for r in rows_ if match(r[0].replace('\n',''))),[])
        names=values(lambda s:s in ('受保人','家庭成员'))
        def at(v,i):return v[min(i,len(v)-1)] if v else ''
        plan=values(lambda s:s.startswith('计划'))
        base=values(lambda s:s in ('起始保额','初始保额')) or plan
        period=values(lambda s:s=='供款期')
        premium=values(lambda s:'每年' in s and not s.startswith('全家'))
        cumulative=values(lambda s:bool(re.match(r'\d+年',s)) and ('总保费' in s or '总储蓄' in s))
        projection=values(lambda s:'年纪的保额' in s or s.startswith('各年龄'))
        combined=values(lambda s:s.startswith('全家') and '保费' in s)
        family.extend(x for x in combined if x not in family)
        for i,name in enumerate(names):
            label=tidy(name).replace('不吸烟','').replace('吸烟','')
            raw=at(projection,i)
            matches=list(re.finditer(rf'(\d+)岁\s*[：:]\s*({NUM})\s*(?:美金|美元)\s*[（(]\s*({NUM})\s*万人民币[）)]',raw))
            if not matches:raise ValueError('原概览缺少年龄保障金额')
            points=[(m[1],m[2],m[3]) for m in matches]
            bonus=tidy(raw[:matches[0].start()]);
            members.append(dict(label=label,term=tidy(at(period,i)),base=_legacy_amounts(at(base,i)),
                                premium=_legacy_amounts(at(premium,i)),cumulative=_legacy_amounts(at(cumulative,i)),
                                bonus=bonus,points=points))
    if not members:raise ValueError('原概览受保人信息缺失')
    return members,family


def _legacy_savings(document):
    pp=[p.text.strip() for p in document.paragraphs if p.text.strip()]
    pay=next((p for p in pp if re.match(r'年存',p) and '保费储蓄共为' in p),'')
    amounts=_legacy_amounts(pay)
    chart=[];withdraw=[];residual=[];scenario=''
    for p in pp:
        if p.startswith('提取方式'):
            scenario='' if '不提取' in p else p
        m=re.match(rf'(?:到(?:自己)?|或)(\d+)岁，可一次性提取({NUM})\s*(?:美金|美元)\s*[（(]({NUM})万人民币[，,]总保费的({NUM})倍',p)
        if m:
            chart.append(m.groups());continue
        if re.match(r'^阶段\d+[，,]',p) or re.match(r'^\d+岁到\d+岁，每年提取',p) or p.startswith('——以上'):
            withdraw.append((scenario,p,False))
        elif re.match(r'若是\d+岁期满',p) or p.startswith('若更长寿，到101岁期满'):
            residual.append(p);withdraw.append((scenario,p,True))
    # Allow a missing projection in original templates rather than inventing it.
    return pay,amounts,chart,withdraw,residual


def _legacy_sections(document,product):
    """Keep each source paragraph/cell order and grouping. Identical repeated
    merged cells are shown once, but distinct people/conditions remain distinct.
    """
    groups=[]
    if product=='TRST':
        title='原模板产品说明';entries=[]
        def flush():
            if entries:groups.append((title,entries.copy()));entries.clear()
        for p in document.paragraphs:
            t=p.text.strip()
            if not t or set(t)=={'—'}:continue
            if t.startswith(('总保费储蓄：','提取方式','资产传承给孩子','备注：','产品说明：')):
                flush();title=t
            else:entries.append(('',t))
        flush()
    else:
        # Merge same semantic source section across separate single-person tables.
        # The distinct source labels are retained as member context.
        collected={};person_offset=0
        for rr in _legacy_policy_groups(document):
            names=next((r[1:] for r in rr if r[0] in ('受保人','家庭成员')),[])
            for row in rr:
                title=tidy(row[0])
                if '优惠' in title:title='历史活动 · '+title+'（原模板历史活动，非当前优惠）'
                if '保险配置' in title:title='原模板比较说明 · '+title
                entries=collected.setdefault(title,[])
                for i,cell in enumerate(row[1:]):
                    cell=cell.strip()
                    # Member amounts and conditions are already visible on the
                    # summary card. Do not duplicate the exact same whole row.
                    if title in ('受保人','家庭成员','供款期','初始保额','起始保额') or ('保费' in title and ('每年' in title or '总' in title or '全家' in title)):
                        continue
                    # The chart and the bonus card show the exact literal values.
                    # Keep the original trailing death/age comparison notes only.
                    if '年纪的保额' in title or title.startswith('各年龄'):
                        points=list(re.finditer(rf'\d+岁\s*[：:]\s*{NUM}\s*(?:美金|美元)\s*[（(]\s*{NUM}\s*万人民币[）)]',cell))
                        if points:cell=cell[points[-1].end():].strip()
                    if not cell:continue
                    label=('第'+str(person_offset+i+1)+'人') if len(row)>2 or len(list(document.tables))>1 else ''
                    same=next((e for e in entries if tidy(e[1])==tidy(cell)),None)
                    if same:
                        if label and label not in same[0].split(' / '):same[0]+=(' / ' if same[0] else '')+label
                    else:entries.append([label,cell])
            person_offset+=len(names)
        groups=[(title,entries) for title,entries in collected.items() if entries]
    return groups


def _split_source(text):
    # Source may contain numbered clauses without actual line breaks. Keep the
    # ordinal and full verbatim clause; never cut decimal amounts at the dot.
    text=re.sub(r'(?<![\d.])(?=[1-9]\.\s*(?=[\u4e00-\u9fff]))','\n',text)
    return [line.strip() for line in text.splitlines() if line.strip()]


def render_original(product, people, document):
    """One premium long-form PNG. Main charts and every original literal number
    come exclusively from the populated Word, not raw calculator values.
    """
    accent=rgb(THEMES[product]);groups=_legacy_sections(document,product)
    # Create a tall page then crop to actual content. At 300dpi the width remains
    # exactly 2480 pixels; unlike squeezing A4, every card stays readable.
    with fitz.open() as out:
        page=out.new_page(width=800,height=16000)
        for face,font in FONTS.items():page.insert_font(fontname=face,fontbuffer=font.buffer)
        def rect(x,y,w,h,color):
            if w>0 and h>0:page.draw_rect((x,y,x+w,y+h),color=None,fill=color)
        def text(x,y,t,size=15,color=NAVY,face='Body',limit=728,align='left'):
            t=str(t);size=min(size,size*limit/max(1,width(t,size,face)))
            if not all(FONTS[face].has_glyph(ord(c)) for c in t):face='china-s';size=min(size,limit/max(1,len(t)))
            length=width(t,size,face) if face in FONTS else size*len(t)
            if align=='center':x-=length/2
            elif align=='right':x-=length
            page.insert_text((x,y),t,fontname=face,fontsize=size,color=color)
        def block(x,y,t,size=15,color=MUTED,face='Body',limit=680,step=None):
            step=step or size*1.45
            for line in wrap(t,size,limit):text(x,y,line,size,color,face,limit);y+=step
            return y
        def section(y,title,sub=''):
            rect(36,y-17,4,24,BRONZE);text(48,y+2,title,20,NAVY,'Strong',limit=680 if not sub else 470)
            if sub:text(764,y,sub,13,MUTED,'Body',limit=270,align='right')
        def tile(x,y,w,label,big,small=''):
            rect(x,y,w,104,WHITE);rect(x,y,w,3,accent)
            text(x+14,y+25,label,14,MUTED,'Strong',limit=w-28)
            text(x+14,y+62,big,28,NAVY,'Title',limit=w-28)
            if small:text(x+14,y+86,small,13,MUTED,'Body',limit=w-28)
        def pair(a):return (a[0] if a else '', ' / '.join(a[1:]))
        rect(0,0,800,16000,BG);rect(0,0,800,151,NAVY)
        for i in range(7):page.draw_line((660+i*14,0),(760+i*14,150),color=rgb('2C4558'),width=.8)
        rect(36,29,29,2,BRONZE);text(77,35,'保险计划概览  /  USD',13,GOLD,'Strong')
        text(36,88,{'TRST':'储蓄险','CIP2':'单次保','CIM3':'多次保'}[product]+' 计划书',36,WHITE,'Title')
        if product=='TRST':
            pay,amounts,chart,withdraw,residual=_legacy_savings(document)
            heading=next((p.text.strip() for p in document.paragraphs if re.search(r'\d+岁人士',p.text)),'')
            text(38,119,heading,16,WHITE,limit=710)
            section(185,'缴费计划','原概览金额')
            a,ar=pair(amounts[:2]);b,br=pair(amounts[2:])
            tile(36,205,355,'每年保费',a,ar);tile(409,205,355,'累计保费',b,br)
            text(46,326,pay,14,MUTED,limit=708)
            y=366
            if chart:
                section(y,'不提取时的退保价值','美元 / 人民币 / 总保费倍数');y+=20
                rect(36,y,728,270,WHITE);base_y=y+198;hmax=145;peak=max(1,max(number_value(v) for _,v,_,_ in chart));step=728/len(chart)
                for i in range(1,4):page.draw_line((49,base_y-hmax*i/4),(751,base_y-hmax*i/4),color=LINE,width=.6,dashes='[2 3]')
                page.draw_line((49,base_y),(751,base_y),color=LINE,width=.8)
                for i,(age,v,rmb,multiple) in enumerate(chart):
                    x=36+(i+.5)*step;h=hmax*number_value(v)/peak
                    rect(x-29,base_y-h,58,h,BRONZE if i==len(chart)-1 else accent)
                    text(x,base_y-h-10,v,18,NAVY,'Strong',limit=step-12,align='center')
                    text(x,base_y+20,age+' 岁',15,NAVY,'Strong',align='center')
                    text(x,base_y+39,rmb+'万人民币',12,MUTED,limit=step-12,align='center')
                    text(x,base_y+58,'总保费 '+multiple+' 倍',12,MUTED,limit=step-12,align='center')
                y+=310
            if withdraw or residual:
                section(y,'领取与余额','原概览各方案独立');y+=22
                current=None
                for scenario,t,is_residual in withdraw:
                    if scenario!=current:
                        current=scenario
                        text(43,y+20,scenario,15,accent,'Strong',limit=710);y+=32
                    h=32+len(wrap(t,14,696))*21
                    rect(36,y,728,h-4,WHITE)
                    rect(36,y,4,h-4,BRONZE if is_residual else accent)
                    m=_legacy_amounts(t)
                    if m:text(50,y+20,m[0],17,accent,'Strong',limit=260)
                    block(50,y+42,t,14,NAVY,limit=700,step=18)
                    y+=h
        else:
            records,family=_legacy_health(document);n=len(records)
            text(38,119,records[0]['label'] if n==1 else f'家庭方案 · {n} 位受保人',16,WHITE,limit=710)
            y=185
            if n==1:
                section(y,'投保与缴费','原概览金额');y+=20
                for i,(label,key) in enumerate((('初始保额','base'),('每年保费','premium'),('累计保费','cumulative'))):
                    a,b=pair(records[0][key]);tile(36+i*246,y,236,label,a,b)
                y+=142
            else:
                if family:
                    section(y,'家庭缴费总览');y+=20
                    a,b=pair(_legacy_amounts(family[0]));tile(36,y,728,'原概览全家保费',a,b);y+=140
                section(y,'逐人缴费与保额','不同受保人独立列示');y+=20
            cw=728/n
            for i,r in enumerate(records):
                x=36+i*cw;rect(x,y,cw-4,185 if n>1 else 50,WHITE);text(x+12,y+22,r['label'],15,accent,'Strong',limit=cw-20)
                text(x+12,y+43,'供款期 '+r['term'],13,MUTED,limit=cw-20)
                if n>1:
                    for j,(label,key) in enumerate((('初始保额','base'),('每年保费','premium'),('累计保费','cumulative'))):
                        a,b=pair(r[key]);text(x+12,y+64+j*41,label,11,MUTED,limit=cw-20)
                        text(x+12,y+78+j*41,a,15,NAVY,'Strong',limit=cw-20)
                        if b:text(x+12,y+92+j*41,b,11,MUTED,limit=cw-20)
            y+=216 if n>1 else 80
            if any(r['bonus'] for r in records):
                section(y,'前期额外保障','按原概览列示');y+=20
                for i,r in enumerate(records):
                    if not r['bonus']:continue
                    h=36+len(wrap(r['bonus'],15,698))*21;rect(36,y,728,h-4,TINT)
                    text(49,y+22,r['label'],14,accent,'Strong');block(49,y+45,r['bonus'],15,NAVY,limit=698,step=20);y+=h
                y+=20
            section(y,'各年龄保障演示','原概览金额 · 美元');y+=20
            # Use one scale for every person/age. No sums or extrapolated points.
            peak=max(1,max(number_value(v) for r in records for _,v,_ in r['points']));rh=53
            ages=list(dict.fromkeys(age for r in records for age,_,_ in r['points']));lab=96;cw=(728-lab)/n
            rect(36,y,728,35+len(ages)*rh,WHITE)
            for i,r in enumerate(records):text(36+lab+(i+.5)*cw,y+25,r['label'],13,accent,'Strong',limit=cw-12,align='center')
            for i,age in enumerate(ages):
                yy=y+35+i*rh;text(49,yy+25,age+' 岁',16,NAVY,'Strong');rect(44,yy,711,.6,LINE)
                for j,r in enumerate(records):
                    found=next(((v,rmb) for a,v,rmb in r['points'] if a==age),None)
                    if not found:continue
                    v,rmb=found;x=36+lab+j*cw+7
                    text(x,yy+18,v,17,NAVY,'Strong',limit=cw-14)
                    text(x,yy+34,rmb+'万人民币',11,MUTED,limit=cw-14)
                    rect(x,yy+40,cw-14,5,TINT);rect(x,yy+40,(cw-14)*number_value(v)/peak,5,accent)
            y+=len(ages)*rh+65
        # The source appendix keeps the original complete figures even when the
        # first-page summary has no place for historical or illustrative examples.
        rect(0,y,800,59,NAVY);text(36,y+25,'原概览完整资料',24,WHITE,'Title')
        text(38,y+45,'原模板内容按主题分卡 · 金额和文字照录',12,GOLD,'Strong');y+=85
        for title,entries in groups:
            # Put each original numbered clause in its own visual card. Identical
            # family cells are grouped, but their labels preserve association.
            section(y,title);y+=21
            # Heading is itself original content, including numerals/dates.
            if width(title,20,'Strong')>680:
                y=block(40,y+5,title,14,MUTED,limit=720)+7
            cards=[]
            for label,raw in entries:
                for i,part in enumerate(_split_source(raw)):
                    cards.append((label,part))
            # Pair short cards; long text spans the full width for readability.
            i=0
            while i<len(cards):
                card=cards[i]; next_card=cards[i+1] if i+1<len(cards) else None
                short=len(card[1])<=100
                paired=short and next_card and len(next_card[1])<=100
                selected=[card,next_card] if paired else [card]
                cw=(728-10*(len(selected)-1))/len(selected); heights=[]
                for label,t in selected:
                    amounts=_legacy_amounts(t)
                    ls=wrap(t,14,cw-28)
                    heights.append(20+len(ls)*20+(21 if label else 0)+(24 if amounts else 0))
                h=max(heights)
                for j,(label,t) in enumerate(selected):
                    x=36+j*(cw+10);rect(x,y,cw,h,WHITE);rect(x,y,3,h,accent)
                    ty=y+20
                    if label:text(x+13,ty,label,12,MUTED,'Strong',limit=cw-26);ty+=21
                    am=_legacy_amounts(t)
                    if am:text(x+13,ty,am[0],17,accent,'Strong',limit=cw-26);ty+=24
                    block(x+13,ty,t,14,NAVY,limit=cw-26,step=20)
                y+=h+8;i+=len(selected)
            y+=20
        y=max(y,1090);rect(0,y,800,35,NAVY);text(36,y+23,'保险计划概览 · 原模板资料',13,GOLD,'Strong')
        crop=fitz.Rect(0,0,800,y+35)
        if crop.height>16000:raise ValueError('原概览内容超出图片可读范围')
        page.set_cropbox(crop)
        original='\n'.join([p.text for p in document.paragraphs]+[c.text for table in document.tables for c in table._cells])
        missing=set(re.findall(NUM,original))-set(re.findall(NUM,page.get_text()))
        if missing:raise ValueError('图片缺少原概览数值: '+','.join(sorted(missing)))
        # Keep 300 DPI and original A4 width; extend height rather than shrink.
        pix=page.get_pixmap(matrix=fitz.Matrix(3.1,3.1));pix.set_dpi(300,300)
        return pix.tobytes('png')


A4_PAGE_HEIGHT = 3508 / 3.1


def _a4_body_layout(end, primary_end):
    """Allocate spare vertical space, with more room for the lower sections.

    The principal chart remains in a single linear segment so bar lengths
    preserve their original ratios. Dense pages keep the existing layout.
    """
    extra = A4_PAGE_HEIGHT - 29 - end
    if extra <= 0 or end <= 110:
        return None
    pivot = max(110, min(primary_end, end))
    span = .83 * (pivot - 110) + 1.24 * (end - pivot)

    def stretch(y):
        if y <= 110:
            return y
        a = min(y, pivot) - 110
        b = max(0, y - pivot)
        return y + extra * (.83 * a + 1.24 * b) / span

    return stretch, min(1.18, 1 + extra / (end - 110) * .45)


def _render_a4_pass(product, document, layout=None):
    """Single A4 infographic: all figures originate in the populated Word.
    Summaries, bars and terse source-number cards replace prose appendices.
    No actuarial calculation or Word/PDF template modification.
    """
    accent=rgb(THEMES[product])
    A4H=A4_PAGE_HEIGHT
    seen=set()
    stretch, text_scale = layout if layout else (lambda y: y, 1.)
    body_active = True

    def sy(y):
        return stretch(y) if body_active and y > 110 else y
    with fitz.open() as out:
        page=out.new_page(width=800,height=6000)
        for face,font in FONTS.items():page.insert_font(fontname=face,fontbuffer=font.buffer)
        def rect(x,y,w,h,color):
            if w>0 and h>0:
                page.draw_rect((x,sy(y),x+w,sy(y+h) if y>110 else y+h),color=None,fill=color)
        def text(x,y,t,size=13,color=NAVY,face='Body',limit=728,align='left'):
            t=str(t);seen.update(re.findall(NUM,t))
            if body_active and y>110:
                y=sy(y)
                size*=text_scale
            size=min(size,size*limit/max(1,width(t,size,face)))
            if not all(FONTS[face].has_glyph(ord(c)) for c in t):face='china-s';size=min(size,limit/max(1,len(t)))
            length=width(t,size,face) if face in FONTS else size*len(t)
            if align=='right':x-=length
            elif align=='center':x-=length/2
            page.insert_text((x,y),t,fontname=face,fontsize=size,color=color)
        def section(y,title,sub=''):
            rect(30,y-14,4,19,BRONZE);text(42,y,title,17,NAVY,'Strong',limit=490)
            if sub:text(770,y,sub,10,MUTED,limit=240,align='right')
            return y+12
        def grid(y,items,cols=3):
            cw=(740-(cols-1)*8)/cols
            for i,(label,big,small) in enumerate(items):
                x=30+(i%cols)*(cw+8);yy=y+(i//cols)*86
                rect(x,yy,cw,78,WHITE);rect(x,yy,cw,2,accent)
                text(x+10,yy+19,label,11,MUTED,'Strong',limit=cw-20)
                text(x+10,yy+46,big,25,NAVY,'Title',limit=cw-20)
                if small:text(x+10,yy+65,small,12,MUTED,limit=cw-20)
            return y+math.ceil(len(items)/cols)*86
        def pair(a): return (a[0] if a else '', ' / '.join(a[1:]))
        def matrix(y,records,columns):
            n=len(records);labelw=111;cw=(740-labelw)/n
            rect(30,y,740,27+len(columns)*34,WHITE)
            rect(30,y,740,27,TINT)
            for i,r in enumerate(records):
                text(30+labelw+(i+.5)*cw,y+18,r['label'],12,accent,'Strong',limit=cw-12,align='center')
            yy=y+27
            for label,key in columns:
                text(40,yy+20,label,12,MUTED,'Strong',limit=100)
                for i,r in enumerate(records):
                    x=30+labelw+i*cw+7
                    a=r[key];a=[a] if isinstance(a,str) else a
                    if a:text(x,yy+14,a[0],15,NAVY,'Strong',limit=cw-14)
                    if len(a)>1:text(x,yy+28,' / '.join(a[1:]),10,MUTED,limit=cw-14)
                rect(38,yy+33,724,.6,LINE);yy+=34
            return yy+8
        rect(0,0,800,6000,BG);rect(0,0,800,103,NAVY)
        rect(30,21,28,2,BRONZE);text(68,26,'保险计划概览  /  USD',12,GOLD,'Strong')
        text(30,64,{'TRST':'储蓄险','CIP2':'单次保','CIM3':'多次保'}[product]+' 计划书',30,WHITE,'Title')
        for i in range(6):page.draw_line((675+i*14,0),(721+i*14,103),color=rgb('2C4558'),width=.65)
        y=125
        primary_end=125
        if product=='TRST':
            pay,amounts,chart,withdraw,residual=_legacy_savings(document)
            header=next((p.text.strip() for p in document.paragraphs if re.search(r'\d+岁人士',p.text)),'')
            text(31,88,header,13,WHITE,limit=710)
            m=re.search(r'存(\d+)年',pay)
            a,b=pair(amounts[:2]);c,d=pair(amounts[2:])
            y=section(y,'缴费计划','金额来自原概览')
            y=grid(y,[('每年保费',a,b),('累计保费',c,d),('缴费期',(m[1]+' 年') if m else '', '')])
            if chart:
                y=section(y+14,'不提取时的退保价值','美元 · 人民币 · 总保费倍数')
                chart_h=195 if withdraw else 350
                rect(30,y,740,chart_h,WHITE);base=y+chart_h-47;hmax=chart_h-90;peak=max(1,max(number_value(v) for _,v,_,_ in chart));step=740/len(chart)
                for i in range(1,4):page.draw_line((43,sy(base-hmax*i/4)),(757,sy(base-hmax*i/4)),color=LINE,width=.5,dashes='[2 3]')
                for i,(age,v,rmb,multiple) in enumerate(chart):
                    x=30+(i+.5)*step;h=hmax*number_value(v)/peak
                    rect(x-28,base-h,56,h,BRONZE if i==len(chart)-1 else accent)
                    text(x,base-h-7,v,18,NAVY,'Strong',limit=step-8,align='center')
                    text(x,base+16,age+' 岁',13,NAVY,'Strong',align='center')
                    text(x,base+29,rmb+'万人民币',11,MUTED,limit=step-6,align='center')
                    text(x,base+42,multiple+' 倍',11,accent,'Strong',limit=step-6,align='center')
                y+=chart_h+8
            primary_end=y
            if withdraw:
                y=section(y+13,'领取与余额','不同提取方式独立列示')
                groups={}
                for scenario,t,is_residual in withdraw:groups.setdefault(scenario,[]).append((t,is_residual))
                for scenario,entries in groups.items():
                    text(31,y+11,scenario.replace('提取方式','方式').split('：')[0]+' · '+('分阶段领取' if any('阶段' in x[0] for x in entries) else '领取'),12,accent,'Strong',limit=735);y+=18
                    # One compact row per stage or balance: age range, amounts,
                    # and any remaining numerical terms originate from Word.
                    for t,is_residual in entries:
                        terms=_legacy_amounts(t)
                        if t.startswith('——以上'):
                            lab='累计领取';head=re.search(r'以上([\d]+)(个阶段|年)',t)
                            if head:lab+=' · '+head[0]
                            mult=re.search(rf'({NUM})倍',t)
                            if mult:lab+=' · '+mult[0]
                        elif is_residual:
                            age=re.search(r'\d+岁',t);lab='领取后余额 '+(age[0] if age else '')
                        else:
                            head=re.match(r'(.*?)(?:每年提取|一次性提取)',t);lab=head[1].strip(' ，,') if head else t.split('，')[0]
                            if '每年提取' in t:lab+=' · 每年'
                            years=re.search(r'连提\d+年',t)
                            if years:lab+=' · '+years[0]
                        rect(30,y,740,29,WHITE);rect(30,y,3,29,BRONZE if is_residual else accent)
                        text(41,y+19,lab,13,NAVY,'Strong',limit=245)
                        text(292,y+19,' / '.join(terms),14,accent,'Strong',limit=466);y+=32
            # Source product functions, condensed into visual labels.
            source_text=' '.join(p.text for p in document.paragraphs)
            features=[(key,label) for key,label in [('6种货币','6种货币转换'),('无限次转换','受保人转换'),('分拆保单','保单分拆'),('自主入息','定额自主入息'),('无需体检','无需体检')] if key in source_text]
            if features:
                y=section(y+12,'产品说明','原概览产品功能')
                cw=(740-8*(len(features)-1))/len(features)
                for j,(_,label) in enumerate(features):
                    x=30+j*(cw+8);fh=46 if withdraw else 66;rect(x,y,cw,fh,TINT);rect(x+cw/2-9,y+11,18,2,BRONZE);text(x+cw/2,y+fh-14,label,14,accent,'Strong',limit=cw-12,align='center')
                y+=51 if withdraw else 71
        else:
            records,family=_legacy_health(document);n=len(records)
            text(31,88,records[0]['label'] if n==1 else f'家庭方案 · {n} 位受保人',13,WHITE,limit=710)
            y=section(y,'保额与缴费','每位受保人独立列示')
            if family:
                for line in family:
                    am=_legacy_amounts(line)
                    if am:
                        rect(30,y,740,32,TINT);text(41,y+20,'家庭合计',13,accent,'Strong');text(164,y+20,' / '.join(am),15,NAVY,'Strong',limit=590);y+=38
            if n==1:
                r=records[0]
                y=grid(y,[(label,*pair(r[k])) for label,k in [('初始保额','base'),('每年保费','premium'),('累计保费','cumulative')]])
                text(32,y+9,'供款期 '+r['term'],11,MUTED,limit=730);y+=17
            else:
                y=matrix(y,records,[('供款期','term'),('初始保额','base'),('每年保费','premium'),('累计保费','cumulative')])
            if any(r['bonus'] for r in records):
                y=section(y+8,'前期额外保障','按原概览列示')
                bonuses=[]
                for r in records:
                    if not r['bonus']:continue
                    key=tidy(r['bonus'])
                    if key in [a[1] for a in bonuses]:continue
                    bonuses.append((r['label'],key))
                for label,t in bonuses:
                    rect(30,y,740,30,TINT);text(40,y+19,label,11,accent,'Strong',limit=145)
                    text(191,y+19,t.replace('额外送','附加').replace('投保前','前'),12,NAVY,'Strong',limit=565);y+=33
            y=section(y+13,'各年龄保障演示','美元 / 万人民币')
            ages=list(dict.fromkeys(a for r in records for a,_,_ in r['points']))
            peak=max(1,max(number_value(v) for r in records for _,v,_ in r['points']))
            lab=84;cw=(740-lab)/n;rh=63 if n<=2 else 41
            rect(30,y,740,25+len(ages)*rh,WHITE);rect(30,y,740,25,TINT)
            for i,r in enumerate(records):text(30+lab+(i+.5)*cw,y+16,r['label'],11,accent,'Strong',limit=cw-10,align='center')
            for i,age in enumerate(ages):
                yy=y+25+i*rh;text(40,yy+rh*.53,age+' 岁',15,NAVY,'Strong')
                for j,r in enumerate(records):
                    found=next(((v,rmb) for a,v,rmb in r['points'] if a==age),None)
                    if not found:continue
                    v,rmb=found;x=30+lab+j*cw+6
                    text(x,yy+(rh-10)*.41,v,19 if n<=2 else 16,NAVY,'Strong',limit=cw-12)
                    text(x,yy+(rh-10)*.72,rmb+'万人民币',12 if n<=2 else 10.5,MUTED,limit=cw-12)
                    rect(x,yy+rh-8,cw-12,4,TINT);rect(x,yy+rh-8,(cw-12)*number_value(v)/peak,4,accent)
                rect(39,yy+rh-1,721,.5,LINE)
            y+=25+len(ages)*rh+7
            primary_end=y
        # Retain original numeric details as short contextual snippets rather
        # than long verbatim paragraphs. Historical marketing examples are
        # separately labeled, not presented as the customer's own benefits.
        groups=_legacy_sections(document,product)
        extras=[]
        def numeric_snippets(label,raw):
            for part in _split_source(raw):
                for clause in re.split(r'[；。！？\n，]',part):
                    clause=tidy(clause).strip('、：:；')
                    if not clause:continue
                    nums=set(re.findall(NUM,clause))
                    if not nums or not nums-seen:continue
                    # Long verbal material: keep original local numeric contexts
                    # in order. Do not invent a value or alter numeric precision.
                    if len(clause)>52:
                        matches=list(re.finditer(NUM,clause));ranges=[]
                        for m in matches:
                            a=max(0,m.start()-12);b=min(len(clause),m.end()+14)
                            if ranges and a<=ranges[-1][1]:ranges[-1][1]=max(ranges[-1][1],b)
                            else:ranges.append([a,b])
                        fragments=[clause[a:b] for a,b in ranges]
                        for frag in fragments:
                            if set(re.findall(NUM,frag))-seen:extras.append((label,frag));seen.update(re.findall(NUM,frag))
                    else:extras.append((label,clause));seen.update(nums)
        for title,entries in groups:
            lab=('历史活动（非当前优惠）' if '历史活动' in title else '原模板历史比较' if '比较说明' in title else '保障内容' if '保障内容' in title else '备注' if '备注' in title else '产品说明' if '产品说明' in title else '原概览补充')
            numeric_snippets(lab,title)
            for label,raw in entries:
                kind='身故保障示例' if '身故' in raw and ('自然身故' in raw or '身故遗产' in raw) and '保障内容' not in title else lab
                numeric_snippets(kind+(' · '+label if label else ''),raw)
        # Catch any numbers not in the structured section iterator.
        original='\n'.join([p.text for p in document.paragraphs]+[c.text for table in document.tables for c in table._cells])
        for p in document.paragraphs:numeric_snippets('原概览说明',p.text)
        for table in document.tables:
            for row in table.rows:
                label=tidy(row.cells[0].text)
                for c in row.cells:numeric_snippets(label[:12],c.text)
        if extras:
            y=section(y+11,'补充数字与示例','原概览内容；示例并非本保单另增保障')
            # Pack terse details into 3 columns, one short label and value each.
            cols=2 if len(extras)<=20 else 3
            cw=740/cols
            # Larger short cards; never reduce the whole sentence into illegible
            # one-line type. Text wraps at up to two short display lines.
            for i in range(0,len(extras),cols):
                group=extras[i:i+cols]
                lines=[wrap(t,12,cw-18) for _,t in group]
                h=max(39,19+max(len(ls) for ls in lines)*15)
                for j,((label,t),ls) in enumerate(zip(group,lines)):
                    x=30+j*cw
                    rect(x,y,cw-5,h-4,WHITE);rect(x,y,2,h-4,accent)
                    text(x+8,y+12,label,10,MUTED,'Strong',limit=cw-20)
                    for k,line in enumerate(ls):text(x+8,y+27+k*15,line,12,NAVY,limit=cw-20)
                y+=h
        if product=='TRST' and '备注' in original:
            notes=[]
            if '最早是第6年' in original:notes.append('最早第6年提取')
            if '8年内不能退保' in original:notes.append('8年内退保可能无法取回本金')
            if '提取是灵活的' in original:notes.append('提取年龄与金额可灵活安排')
            if notes:
                y=section(y+10,'备注')
                text(32,y+14,'  ·  '.join(notes),12,MUTED,limit=730);y+=19
        if 'N/A' in original:text(30,y+13,'N/A · 当前未覆盖',11,MUTED);y+=18
        # Verify against the actual drawn page rather than the collected tokens.
        missing=set(re.findall(NUM,original))-set(re.findall(NUM,page.get_text()))
        if missing:raise ValueError('图片缺少原概览数值: '+','.join(sorted(missing)))
        if layout is None:
            balanced = _a4_body_layout(y, primary_end)
            if balanced is not None:
                # First pass measured the original layout; render it afresh with
                # reallocated vertical space instead of stretching a raster.
                return _render_a4_pass(product, document, balanced)
        bottom=sy(y)
        body_active=False
        height=max(A4H,bottom+(29 if layout else 34))
        rect(0,height-24,800,24,NAVY);text(30,height-8,'保险计划概览',11,GOLD,'Strong')
        if height>6000:raise ValueError('原概览超出图片排版范围')
        page.set_cropbox(fitz.Rect(0,0,800,height))
        # Compose as a true A4 page regardless of the amount of detail.
        with fitz.open() as final:
            dst=final.new_page(width=800,height=A4H)
            dst.draw_rect(dst.rect,color=None,fill=BG)
            dst.show_pdf_page(dst.rect,out,0,keep_proportion=True)
            pix=dst.get_pixmap(matrix=fitz.Matrix(3.1,3.1))
            # Float raster boundaries can round one pixel above A4.
            if (pix.width,pix.height)!=(2480,3508):
                from PIL import Image
                img=Image.open(io.BytesIO(pix.tobytes('png'))).resize((2480,3508),Image.Resampling.LANCZOS)
                b=io.BytesIO();img.save(b,format='PNG',dpi=(300,300));return b.getvalue()
            pix.set_dpi(300,300);return pix.tobytes('png')


def render_a4(product, document):
    """Render one 300dpi A4 PNG, balancing the vertical space when data is short."""
    return _render_a4_pass(product, document)


def render(product, people, doc):
    document=Document(io.BytesIO(doc))
    return render_a4(product,document)
