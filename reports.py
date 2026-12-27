"""同一组数字用于原版和图表版，文件只在单次转换期间落盘。"""
import io
import os
import sys
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf as fitz
from docx import Document
from docx.shared import Pt, RGBColor

NAMES = {"TRST": "信守明天", "CIM3": "诚保一生", "CIP2": "危疾守护宝"}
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


def replace(par, text):
    if text != par.text:
        if par.runs:
            par.runs[0].text = text
            for run in par.runs[1:]:
                run.text = ""
        else:
            par.add_run(text)


def remove(item):
    node = item._element
    node.getparent().remove(node)


def savings(doc, v, stages):
    # 按原模板标题定位，提取时段改用实际输入，不沿用示例年龄。
    keep = True
    for p in list(doc.paragraphs):
        t = p.text.strip()
        if t.startswith("(保诚"):
            keep = False
        if t.startswith("总保费储蓄"):
            keep = True
        if t.startswith("提取方式1"):
            keep = False
            if "f" in v:
                p.insert_paragraph_before("连续提取").runs[0].bold = True
                for line in cash_lines(v):
                    p.insert_paragraph_before(line)
            if stages:
                p.insert_paragraph_before("分阶段提取（独立方案）").runs[0].bold = True
                for line in stages:
                    p.insert_paragraph_before(line)
        if t.startswith("提取方式 3"):
            keep = True
            replace(p, "不提取时的退保价值演示（各年龄独立，不可相加）")
        if t.startswith(("——每过", "备注")):
            keep = False
        if not keep:
            remove(p)
        elif re.search(r"[到或](?:自己)?\d+岁", t):
            age = int(re.search(r"(\d+)岁", t)[1])
            if age <= v['a']:
                remove(p)
            else:
                replace(p, f"{age}岁    {fmt(v['ijklm'[(age-56)//10]])} 美元")
        else:
            replace(p, expression(p.text, v))
    doc.add_paragraph("人民币按每美元约 7 元示意。提取将影响后续保单价值，未计汇率变化。")


def cash_lines(v):
    total = (v['e'] - v['d'] + 1) * v['f']
    return [f"{v['d']} 至 {v['e']} 岁，每年 {fmt(v['f'])} 美元，共 {fmt(total)} 美元。",
            f"提取后退保价值    {v['s']} 岁 {fmt(v['g'])} 美元    /    101 岁 {fmt(v['h'])} 美元"]


def illness(doc, v, people):
    for par in list(doc.paragraphs):
        if not par.text.strip():
            remove(par)
    section = doc.sections[0]
    section.top_margin = section.bottom_margin = Pt(30)
    table = doc.tables[0]
    for row in list(table.rows):
        label = row.cells[0].text
        if label.startswith(("保险配置", "投保证件", "9月")):
            remove(row)
            continue
        for cell in row.cells:
            for p in cell.paragraphs:
                p.paragraph_format.space_after = Pt(1)
                p.paragraph_format.space_before = Pt(1)
                p.paragraph_format.line_spacing = 1.08
                if len(people)==1:
                    for run in p.runs:
                        run.font.size = Pt(13 if label in ('计划','计划名称') else 11)
                    if not p.text.strip():
                        p.paragraph_format.line_spacing = Pt(3)
                text = p.text
                if "年纪的保额" in text:
                    text = "各年龄身故或严重疾病保障演示（含非保证红利）"
                if "自然身故" in text or "免税传承" in text:
                    text = "实际赔付受疾病定义、既往理赔及合同条件限制。"
                if "送50%" in text and len(people) == 1 and not people[0]['extra']:
                    text = "本方案未含额外保障"
                elif "额外送" in text and len(people) == 1 and not people[0]['extra']:
                    text = ""
                replace(p, expression(text, v))
    for cell, person in zip(table.rows[1].cells[1:], people):
        cell.text = person['label']


def word(template, product, values, people, source, stages=()):
    doc = Document(template)
    if product == 'TRST':
        savings(doc, values, stages)
    else:
        # 共用表头只适合相同缴费期、保额和赠额的家庭。
        if len(people)>1 and (len({(v['metrics'][0][1],v['term']) for v in people})>1
                              or not all(v['extra'] for v in people)):
            single = 'one1.docx' if product=='CIP2' else 'one2.docx'
            doc = Document(single)
            for idx, person in enumerate(people):
                part = Document(single) if idx else doc
                fields = {k:values[k+(str(idx) if idx else '')] for k in "abcdefgh"}
                illness(part, fields, [person])
                if idx:
                    doc.add_page_break()
                    doc._body._body.insert_element_before(part.tables[0]._tbl,'w:sectPr')
        else:
            illness(doc, values, people)
    for rel_id, rel in list(doc.part.package.rels.items()):
        if rel.target_ref in ("docProps/custom.xml", "docProps/app.xml"):
            del doc.part.package.rels[rel_id]
    notice = source + "。 " + NOTE + (" 人民币按 1:7 示意。" if product != "TRST" else "")
    if doc.tables:
        par = doc.add_paragraph()
        doc.tables[0]._tbl.addprevious(par._p)
    else:
        par = doc.paragraphs[0].insert_paragraph_before()
    run = par.add_run(notice)
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor.from_string("126962")
    for key in ('author', 'last_modified_by', 'comments', 'keywords', 'subject', 'title'):
        setattr(doc.core_properties, key, '')
    texts = [p.text for p in doc.paragraphs] + [c.text for t in doc.tables for c in t._cells]
    if any("{" in t or "}" in t or "N/A" in t for t in texts):
        raise ValueError("模板缺少字段")
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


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


def beautiful(product, people, source, original):
    ink, green, gold = (0.05, .19, .24), (.03, .46, .43), (.96, .73, .36)
    white, pale, gray = (1, 1, 1), (.91, .96, .95), (.32, .41, .45)
    with fitz.open() as out, fitz.open(stream=original, filetype="pdf") as details:
        for idx, person in enumerate(people, 1):
            page = out.new_page(width=595, height=842)

            def box(x, y, w, h, color):
                page.draw_rect((x, y, x+w, y+h), color=None, fill=color)

            def label(x, y, text, size=12, color=ink, font='china-s'):
                if font != 'china-s':
                    page.insert_text((x, y), str(text), fontsize=size, fontname=font, color=color)
                    return
                for part in re.findall(r'[ -~]+|[^ -~]+', str(text)):
                    face = 'helv' if part.isascii() else 'china-s'
                    page.insert_text((x, y), part, fontsize=size, fontname=face, color=color)
                    x += fitz.get_text_length(part, fontname=face, fontsize=size)

            box(0, 0, 595, 216, ink)
            box(38, 35, 26, 3, gold)
            label(38, 65, f"{product}    /    USD                                   {idx:02}    /    {len(people):02}", 12, gold, 'hebo')
            label(38, 119, NAMES[product] + ('   储蓄概览' if product=='TRST' else '   保障概览'), 28, white)
            label(39, 152, person['label'], 13, white)
            for j, (title, value) in enumerate(person['metrics']):
                x = 38 + j*176
                box(x, 181, 166, 94, pale)
                label(x+13, 208, title, 11, green)
                label(x+13, 249, fmt(value), 18, ink, 'hebo')
            label(38, 325, '不提取时的退保价值' if product=='TRST' else '身故或严重疾病保障', 19)
            label(38, 349, '以下为不同年龄的独立演示，含非保证利益，不能相加。', 11, gray)
            points = person['points']
            peak = max([v for a,v in points]+[1])
            for j,(age, value) in enumerate(points):
                y = 389+j*43
                label(39, y+4, f'{age} 岁')
                box(110, y-8, 278, 11, pale)
                box(110, y-8, 278*value/peak, 11, green if j<len(points)-1 else (.82,.53,.15))
                label(407, y+4, fmt(value), 15, ink, 'hebo')
            box(38, 608, 519, 102, pale)
            label(52, 636, person['heading'], 14, green)
            for j,t in enumerate(person['notes']):
                label(52, 663+22*j, t, 10)
            label(38, 758, source, 11, green)
            label(38, 782, NOTE, 10, gray)
            box(38, 801, 519, 1, pale)
            label(38, 820, '详细说明见附页', 9, gray)
        out.insert_pdf(details)
        return out.tobytes(garbage=4, deflate=True)


def stage_lines(periods, end, q, r):
    stages = [f"{a} 至 {b} 岁，每年提取 {n:,} 美元。" for a,b,n in periods]
    total = sum((b-a+1)*n for a,b,n in periods)
    stages.append(f"共提取 {total:,} 美元。提取后退保价值为 {end} 岁 {q:,} 美元，101 岁 {r:,} 美元。")
    return stages
