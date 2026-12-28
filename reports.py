"""同一组数字用于原版和图表版，文件只在单次转换期间落盘。"""
import io
import os
import sys
from copy import deepcopy
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf as fitz
from docx import Document

NAMES = {"TRST": "信守明天", "CIM3": "诚保一生", "CIP2": "危疾守护宝"}
CLAIM_NOTE = "实际赔付受疾病定义、既往理赔及合同条件限制。"
NOTE = "金额为美元，含非保证利益，实际金额可能更低。以正式建议书及保单条款为准。"


def fmt(x):
    return f"{x:,.2f}".rstrip("0").rstrip(".")


def expression(text, values):
    for k, v in values.items():
        text = text.replace("{" + k + "}", str(v))

    def calc(match):
        expr = match[1]
        if not re.fullmatch(r"[0-9.+*/() -]{1,100}", expr) or "**" in expr or "//" in expr:
            raise ValueError("模板公式缺少金额")
        return fmt(eval(expr, {"__builtins__": {}}, {}))

    return re.sub(r"\{\{([^{}]+)\}\}", calc, text)


def remove(item):
    node = item._element
    node.getparent().remove(node)


def legacy_number(x):
    # Retain the historical template's numeric formatting; exact raw amounts
    # remain in the calculation inputs and D1, never recalculate them here.
    x = float(x)
    return f"{x:,.0f}" if x.is_integer() else f"{x:,.1f}"


def fill_text(text, values):
    for k, v in values.items():
        text = text.replace("{" + k + "}", str(v) if v is not None else "N/A")
    def calc(m):
        expr=m[1]
        if not re.fullmatch(r"[0-9.+*/() -]{1,100}", expr) or "**" in expr or "//" in expr:
            return "N/A"
        try: return legacy_number(eval(expr, {"__builtins__": {}}, {}))
        except (ArithmeticError,ValueError,TypeError): return "N/A"
    return re.sub(r"\{\{([^{}]+)\}\}",calc,text)


def fill_paragraph(p, values):
    # Never collapse runs: retain bold, font, field spacing, line breaks etc.
    for r in p.runs:
        new=fill_text(r.text,values)
        if new!=r.text: r.text=new


def replace_literal(p, old, new):
    for r in p.runs:
        if old in r.text: r.text=r.text.replace(old,new)


def all_paragraphs(doc):
    yield from doc.paragraphs
    for table in doc.tables:
        seen=set()
        for row in table.rows:
            for cell in row.cells:
                if cell._tc in seen: continue
                seen.add(cell._tc)
                yield from cell.paragraphs


def _drop_section(paragraphs, start, stop):
    begin=next((i for i,p in enumerate(paragraphs) if p.text.strip().startswith(start)),None)
    end=next((i for i,p in enumerate(paragraphs) if p.text.strip().startswith(stop)),None)
    if begin is not None and end is not None:
        for p in paragraphs[begin:end]: remove(p)


def _merge_original(doc,start_text,end_text):
    # Historical optional-plan behavior, without changing the retained runs.
    pp=list(doc.paragraphs)
    start=next((i for i,p in enumerate(pp) if start_text in p.text),None)
    end=next((i for i,p in enumerate(pp) if end_text in p.text),None)
    if start is None or end is None or start>=end:return
    first,last=pp[start],pp[end]
    replace_literal(first,start_text,"")
    replace_literal(last,end_text,"")
    for r in last.runs: first._p.append(deepcopy(r._r))
    for p in pp[start+1:end+1]:remove(p)


def _stage_values(stages):
    periods=[]
    for line in stages[:-1]:
        m=re.fullmatch(r"(\d+) 至 (\d+) 岁，每年提取 ([\d,]+) 美元。",line)
        if not m: raise ValueError("无法识别原分段领取条件")
        periods.append(tuple(int(x.replace(",","")) for x in m.groups()))
    m=re.fullmatch(r"共提取 ([\d,]+) 美元。提取后退保价值为 (\d+) 岁 ([\d,]+) 美元，101 岁 ([\d,]+) 美元。",stages[-1])
    if not m or not periods: raise ValueError("分段领取余额缺失")
    total,end,q,r=(int(x.replace(",","")) for x in m.groups())
    if total != sum((b-a+1)*n for a,b,n in periods) or end!=periods[-1][1]:raise ValueError("分段领取数据不一致")
    return periods,total,end,q,r


def _fill_savings(doc,v,stages):
    # Keep both original templates, every fixed section and its styling. Only
    # omit the optional scenarios when no corresponding plan was entered.
    values=dict(v)
    for k in 'ijklm':values.setdefault(k,None)
    if 'f' not in v:_drop_section(list(doc.paragraphs),"提取方式1","提取方式2")
    if not stages:
        if 'f' in v:_merge_original(doc,"在人生的重要阶段提取：","提取方式 3：")
        else:_drop_section(list(doc.paragraphs),"提取方式2","提取方式 3")
    else:
        periods,total,end,q,r=_stage_values(stages)
        original=[(19,22),(31,31),(61,85)]
        pp=list(doc.paragraphs); lo=next(i for i,p in enumerate(pp) if p.text.strip().startswith("提取方式2")); hi=next(i for i,p in enumerate(pp) if p.text.strip().startswith("提取方式 3"))
        segment=pp[lo:hi]
        if [x[:2] for x in periods]==original:
            v2={**values, 'n':periods[0][2],'o':periods[1][2],'p':periods[2][2],'q':q,'r':r,'s':end}
            for p in segment:fill_paragraph(p,v2)
        else:
            # Original stage pattern is fixed to 19–22, 31 and 61–85. For a
            # different schedule keep the exact original style and headings;
            # only substitute the actual stage dates/amounts in those fields.
            stage_paras=[p for p in segment if re.match(r"阶段[123]，",p.text)]
            total_p=next(p for p in segment if p.text.startswith("——以上3个阶段"))
            for i,(a,b,n) in enumerate(periods):
                anchor=stage_paras[min(i,len(stage_paras)-1)]
                if i>=len(stage_paras):
                    node=deepcopy(anchor._p);total_p._p.addprevious(node)
                    from docx.text.paragraph import Paragraph
                    anchor=Paragraph(node,total_p._parent)
                text=(f"阶段{i+1}，{a}岁"+ (f"到{b}岁，每年提取" if b!=a else "，一次性提取") + f"{legacy_number(n)}美金（{legacy_number(n*7/10000)}万人民币）" + (f"，连提{b-a+1}年；" if b!=a else "；"))
                # Only these variable fields differ from the historic example.
                # Keep the original paragraph and run styling.
                if anchor.runs:
                    anchor.runs[0].text=text
                    for rr in anchor.runs[1:]:rr.text=""
            for p in stage_paras[len(periods):]:remove(p)
            total_text=f"——以上{len(periods)}个阶段，共提取了{legacy_number(total/10000)}万美金（{legacy_number(total*7/10000)}万人民币），是存入总保费的{legacy_number(total/(v['b']*v['c']))}倍。"
            if total_p.runs:
                total_p.runs[0].text=total_text
                for rr in total_p.runs[1:]:rr.text=""
            for p in segment:
                if p not in stage_paras and p is not total_p:fill_paragraph(p,{**values,'s':end,'q':q,'r':r})
    for p in list(doc.paragraphs):
        # Do not report a cash value at an age before issue. Preserve template
        # paragraphs for all applicable ages, exactly as entered.
        m=re.match(r"(?:到(?:自己)?|或)(\d+)岁，可一次性提取",p.text)
        if m and int(m[1])<=v['a']:remove(p);continue
        fill_paragraph(p,values)


def _fill_health(doc,v,people):
    for p in all_paragraphs(doc):fill_paragraph(p,v)
    # Actual demographics are not rewritten as extra marketing text; the user
    # wants smoking status used only for calculation, not displayed. Remove
    # that old literal only in the insured-person row, not other template text.
    table=doc.tables[0]
    for i,person in enumerate(people):
        cell=table.rows[1].cells[i+1]
        sex='女' if ' · 女 · ' in person['label'] else '男'
        age=int(v['a'+(str(i) if i else '')])
        for p in cell.paragraphs:
            replace_literal(p,' 不吸烟','')
            replace_literal(p,'不吸烟','')
            if len(people)==1:
                replace_literal(p,'男性','女性' if sex=='女' else '男性')
                replace_literal(p,'男孩',('女孩' if sex=='女' else '男孩') if age<18 else ('女性' if sex=='女' else '男性'))
    # The literal extra-cover example is only valid when the selected policy
    # includes it; never show invented added cover for a verified non-extra case.
    for row in table.rows:
        if '年纪的保额' not in row.cells[0].text:continue
        for i,person in enumerate(people):
            if person.get('extra',True): continue
            cell=row.cells[i+1]
            for p in list(cell.paragraphs):
                if '投保前10年' in p.text or '额外送' in p.text or '送50%保额' in p.text:remove(p)


def word(template, product, values, people, source, stages=()):
    doc=Document(template)
    if product=='TRST':_fill_savings(doc,values,stages)
    else:
        mixed=len(people)>1 and len({(p['metrics'][0][1],p['term']) for p in people})>1
        if mixed:
            # Shared title/base amount on the original family template cannot
            # represent mixed amounts/terms. Use the unmodified single-person
            # template once for each policy, retaining all original text/styles.
            single='one1.docx' if product=='CIP2' else 'one2.docx'
            doc=Document(single)
            for idx,person in enumerate(people):
                part=Document(single) if idx else doc
                fields={k:values[k+(str(idx) if idx else '')] for k in 'abcdefgh'}
                _fill_health(part,fields,[person])
                if idx:
                    doc.add_page_break()
                    for element in part._element.body:
                        if not element.tag.endswith('}sectPr'):doc._element.body.insert_element_before(deepcopy(element),'w:sectPr')
        else:_fill_health(doc,values,people)
    # Preserve appearance; avoid exposing template author metadata, as before.
    for rel_id,rel in list(doc.part.package.rels.items()):
        if rel.target_ref in ('docProps/custom.xml','docProps/app.xml'):del doc.part.package.rels[rel_id]
    for key in ('author','last_modified_by','comments','keywords','subject','title'):setattr(doc.core_properties,key,'')
    if any('{' in p.text or '}' in p.text for p in all_paragraphs(doc)):raise ValueError('模板缺少字段')
    out=io.BytesIO();doc.save(out);return out.getvalue()


def pdf(data):
    with TemporaryDirectory() as tmp:
        path = Path(tmp)
        src = path / 'report.docx'
        src.write_bytes(data)
        env = os.environ.copy()
        if sys.platform == "darwin":
            # 无界面的 Mac 转换器可能无法读取系统中文字体。
            (path / "cjk.ttf").write_bytes(fitz.Font("china-s").buffer)
            config = path / "fonts.conf"
            config.write_text(f"<fontconfig><dir>{path}</dir><cachedir>{path}</cachedir></fontconfig>")
            env["FONTCONFIG_FILE"] = str(config)
        subprocess.run([shutil.which('libreoffice') or 'soffice', '--headless',
                        '-env:UserInstallation=' + (path / 'profile').as_uri(),
                        '--convert-to', 'pdf', '--outdir', tmp, str(src)],
                       env=env, check=True, timeout=75, capture_output=True)
        return src.with_suffix('.pdf').read_bytes()


def stage_lines(periods, end, q, r):
    stages = [f"{a} 至 {b} 岁，每年提取 {n:,} 美元。" for a,b,n in periods]
    total = sum((b-a+1)*n for a,b,n in periods)
    stages.append(f"共提取 {total:,} 美元。提取后退保价值为 {end} 岁 {q:,} 美元，101 岁 {r:,} 美元。")
    return stages
