"""Only numeric, validated sample fields; never store PDF, filename, or raw text."""
import logging
import hashlib
import json
import re
import urllib.request
import urllib.error

import pymupdf as fitz
import streamlit as st

from estimates import AGES
from uploads import read_health, read_savings, schedule, summary

PRODUCTS = {'TRST': ('储蓄险','TRST'), 'CIP2': ('单次保','CIP2'), 'CIM3': ('多次保','CIM3')}
INT = re.compile(r'^[0-9,]+$')
AGE = re.compile(r'^@ANB (\d+)歲$')


def rows(text, width, age=0):
    """Numeric rows with policy year, plus source columns in order (no text)."""
    lines = text.splitlines()
    # Only deliberate row starts: subsequent cells are not candidate years.
    out = {}
    i=0
    while i+width<len(lines):
        label=lines[i]; m=AGE.fullmatch(label)
        year=int(m[1])-age if m else int(label) if label.isascii() and label.isdigit() and len(label)<=3 else 0
        vals=lines[i+1:i+1+width]
        if 1<=year<=101-age and len(vals)==width and all(INT.fullmatch(x) for x in vals) and (bool(out) or year==1):
            numbers=[int(x.replace(',','')) for x in vals]
            if width==5 and abs(2*max(numbers[3:])-sum(numbers[1:]))>2: i+=1;continue
            if width==8 and (abs(sum(numbers[1:3])-numbers[3])>2 or abs(sum(numbers[4:7])-numbers[7])>2): i+=1;continue
            if year in out and out[year]!=numbers:raise ValueError("inconsistent repeated year")
            out[year]=numbers; i+=width+1
        else: i+=1
    return [[k,*v] for k,v in sorted(out.items())]


def sample(file, product):
    category, version = PRODUCTS[product]
    with fitz.open(stream=file.getvalue(),filetype='pdf') as doc:
        text,age,term,premium=summary(doc,product)
        if category=='储蓄险':
            values,_=read_savings(file,None)
            page=next(p.get_text() for p in doc[:11] if '退保價值之説明摘要' in p.get_text())
            periods, totals=schedule(doc,age)
            payload={'age':age,'term':term,'annual_premium':premium,
                     'summary':{k:v for k,v in values.items() if k in 'ijklm'},
                     'withdrawal_periods':periods,'withdrawal_totals':totals,
                     'summary_rows_source_order':rows(page,5,age)}
            withdrawal_rows=[]
            if periods:
                started=False
                for p in doc:
                    t=p.get_text()
                    if not started and '現金提取下退保價值' not in t:continue
                    started=True
                    if '現金提取下身故' in t:break
                    x=t.split('退保價值\n')[-1].splitlines()
                    while len(x)>=8 and x[0] in (str(len(withdrawal_rows)+1),'@ANB 101歲') and all(INT.fullmatch(v) for v in x[1:8]):
                        withdrawal_rows.append([len(withdrawal_rows)+1,*[int(v.replace(',','')) for v in x[1:8]]]);x=x[8:]
                if len(withdrawal_rows)!=101-age:raise ValueError('sample row mismatch')
            payload['withdrawal_rows_source_order']=withdrawal_rows
        else:
            demographics=re.search(r"性別：([男女])（(非吸煙者|吸煙者)）",text)
            if not demographics:raise ValueError("missing explicit sex/smoking")
            sex,smoke=demographics[1],demographics[2]=="吸煙者"
            old_age,old_sex,old_smoke,old_term,amount,old_premium,points,bonus=read_health(file,product)
            if (old_age,old_sex,old_smoke,old_term,old_premium)!=(age,sex,smoke,term,premium):raise ValueError("sample mismatch")
            page=next(p.get_text() for p in doc[:11] if '基本計劃 – 説明摘要' in p.get_text())
            payload={'age':age,'sex':sex,'smoker':smoke,'term':term,'annual_premium':premium,
                     'insured_amount':amount,'bonus':bonus,'benefit_points':list(zip(AGES[1:],points)),
                     'summary_rows_source_order':rows(page,8,age)}
        if not payload['summary_rows_source_order'] or payload['summary_rows_source_order'][0][0]!=1:raise ValueError('sample row mismatch')
        by_year={r[0]:r[1:] for r in payload['summary_rows_source_order']}
        if category=='储蓄险':
            for key,target in zip('ijklm',AGES):
                if key in payload['summary'] and (target-age not in by_year or max(by_year[target-age][3:])!=payload['summary'][key]):raise ValueError('summary anchor mismatch')
        else:
            for target,point in payload['benefit_points']:
                if target-age not in by_year or by_year[target-age][-1]!=point:raise ValueError('summary anchor mismatch')
    data={'product_code':product,'product_version':version,'category':category,'currency':'USD','data':payload}
    return data


def save(files,product):
    """Explicit successful upload: optional storage failure never breaks overview."""
    try:
        cfg=st.secrets['insurance_samples']
        endpoint=cfg['url']; token=cfg['write_token']
    except Exception:
        logging.getLogger(__name__).warning('Reference storage configuration unavailable; overview unaffected.')
        return
    for f in files:
        try:
            data=sample(f,product)
            body=json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
            key=hashlib.sha256(body).hexdigest()
            req=urllib.request.Request(endpoint.rstrip('/')+'/v1/samples',body,{'Authorization':'Bearer '+token,'Content-Type':'application/json','User-Agent':'baoxianyi-streamlit/1.0','X-Sample-ID':key},method='POST')
            with urllib.request.urlopen(req,timeout=8) as resp:
                result=json.load(resp)
                if not result.get('ok'):raise ValueError('write not confirmed')
        except Exception:
            logging.getLogger(__name__).warning('Reference storage write not confirmed; overview unaffected.')
