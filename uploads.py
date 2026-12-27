"""从内存中的建议书读取概览需要的数值。"""
import re

import pymupdf as fitz

from estimates import AGES
from reports import stage_lines



def match(pattern, text):
    return re.search(pattern, text)[1].replace(',', '')


def summary(doc, product):
    for page in doc[:11]:
        text = page.get_text()
        if '投保時每年總保費' in text and f'({product})' in text:
            if '美元' not in text.split('保障項目')[0]:
                raise ValueError
            age = int(match(r'ANB）：(\d+)歲', text))
            term = int(match(r'\n(\d+) 年', text))
            premium = float(match(r'投保時每年總保費[^\d]*([\d,]+\.\d+)', text))
            return text, age, term, premium
    raise ValueError


def numbers(text, count):
    values = re.findall(r'(?m)^[0-9,]+$', text)[:count]
    if len(values) != count:
        raise ValueError
    return [int(x.replace(',', '')) for x in values]


def read_health(file, product):
    with fitz.open(stream=file.getvalue(), filetype='pdf') as doc:
        text, age, term, premium = summary(doc, product)
        page = next(p.get_text() for p in doc[:11] if '基本計劃 – 説明摘要' in p.get_text())
    amount, bonus = numbers(page.split('\n1\n')[1], 8)[4:6]
    if bonus not in (0, amount/2):
        raise ValueError
    points = []
    for a in AGES[1:]:
        row = numbers(page.split(f'@ANB {a}歲')[1], 8)
        if row[4] != amount or sum(row[4:7]) != row[7]:
            raise ValueError
        points.append(row[-1])
    return age, match('性別：([男女])', text), '（吸煙者' in text, term, amount, premium, points, bool(bonus)


def schedule(doc, age):
    lines = []
    started = False
    for page in doc:
        text = page.get_text()
        if not started and '現金提取下退保價值' not in text:
            continue
        started = True
        if '現金提取下身故' in text:
            break
        parts = text.split('退保價值\n')[-1].splitlines()
        while len(parts)>=8 and parts[0] in (str(len(lines)+1), '@ANB 101歲'):
            lines.append(int(parts[2].replace(',', '')))
            parts = parts[8:]
    if not lines:
        if started or any('現金提取概覽' in p.get_text() for p in doc[-10:]):
            raise ValueError
        return [], None
    if len(lines) != 101-age:
        raise ValueError
    text = next(p.get_text() for p in doc[-10:] if '現金提取概覽' in p.get_text())
    totals = re.findall(r'於(\d+)歲.*?退保價值總額.*?\n[0-9,]+\n[0-9,]+\n([0-9,]+)', text)
    if len(totals)!=2 or totals[1][0]!='101':
        raise ValueError
    periods = []
    for year, amount in enumerate(lines, age+1):
        if amount:
            if periods and periods[-1][1]==year-1 and periods[-1][2]==amount:
                periods[-1][1] = year
            else:
                periods.append([year,year,amount])
    return periods, (int(totals[0][0]),int(totals[0][1].replace(',','')),int(totals[1][1].replace(',','')))


def read_savings(file, extra):
    with fitz.open(stream=file.getvalue(), filetype='pdf') as doc:
        _, age, term, annual = summary(doc, 'TRST')
        page = next(p.get_text() for p in doc[:11] if '退保價值之説明摘要' in p.get_text())
        periods, totals = schedule(doc,age)
    v = dict(a=age,b=annual,c=term)
    for target, k in zip(AGES, 'ijklm'):
        if target > age:
            row = numbers(page.split(f'@ANB {target}歲')[1], 5)
            value = max(row[3:])
            if abs(2*value-sum(row[1:])) > 2:
                raise ValueError
            v[k] = value
    if len(periods)==1:
        v['d'],v['e'],v['f'] = periods.pop()
        v['s'],v['g'],v['h'] = totals
    if extra:
        with fitz.open(stream=extra.getvalue(), filetype='pdf') as doc:
            if periods or summary(doc, 'TRST')[1:] != (age,term,annual):
                raise ValueError
            periods, totals = schedule(doc,age)
            if not periods:
                raise ValueError
    stages = []
    if periods:
        end, q, r = totals
        stages = stage_lines(periods,end,q,r)
    return v, stages
