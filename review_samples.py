"""Weekly local evidence audit; read-only API, no automatic code or database writes."""
import json, urllib.request, urllib.parse
from pathlib import Path
from collections import defaultdict
from statistics import median
import estimates

ENDPOINT='https://baoxianyi-samples.hongkanshang1.workers.dev'
SECRET=Path.home()/'.config/baoxianyi-samples/secrets.json'

def request(path, query=None):
    token=json.loads(SECRET.read_text())['READ_TOKEN']
    req=urllib.request.Request(ENDPOINT+path+('?' + urllib.parse.urlencode(query) if query else ''),headers={'Authorization':'Bearer '+token,'User-Agent':'baoxianyi-sample-review/1.0'})
    with urllib.request.urlopen(req,timeout=20) as r: data=json.load(r)
    if not data.get('ok'):raise RuntimeError('sample read failed')
    return data

def all_samples(product):
    cursor='';seen=set()
    while True:
        data=request('/v1/samples',{'product':product,'after':cursor})
        for row in data['rows']:
            if row['sample_id'] in seen:raise RuntimeError('duplicate cursor')
            seen.add(row['sample_id']);yield row
        if not data['next']:break
        cursor=data['next']

def stats(vals):
    return {'n':len(vals),'median_relative_error_pct':round(median(vals)*100,4) if vals else None}

def audit():
    groups=request('/v1/stats')['groups'];out={'groups':groups,'products':{}}
    for c in ['TRST','CIP2','CIM3']:
        if not any(g['product_code']==c for g in groups):continue
        points=defaultdict(list);exact=defaultdict(set);uncovered=0
        for row in all_samples(c):
            if row['product_version']!=c:continue # do not compare future product/edition with old model
            d=row['payload'];a=d['age'];t=d['term'];p=d['annual_premium']
            def error(label,pred,actual):
                if pred is not None and actual and actual>0:points[label].append(abs(pred-actual)/actual)
            if c=='TRST':
                if t!=5:uncovered+=1;continue
                v=estimates.savings(a,p)
                for target,key in zip(estimates.AGES,'ijklm'):
                    if key in d['summary']:error('no_withdrawal',v.get(target),d['summary'][key])
                if d['withdrawal_periods'] and d['withdrawal_totals']:
                    pred=estimates.project(a,p,d['withdrawal_periods'])
                    if pred:
                        error('withdrawal_end',pred[0],d['withdrawal_totals'][1]);error('withdrawal_101',pred[1],d['withdrawal_totals'][2])
                    else:uncovered+=1
            else:
                s=d['sex'];b=d['smoker'];n=d['insured_amount'];e=d['bonus'];values=[v for _,v in d['benefit_points']]
                pp,vv=estimates.health(c,a,s,t,n,b,e)
                label=s+(' smoker' if b else ' non_smoker');error(label+' premium',pp,p)
                for x,y in zip(vv,values):error(label+' benefit',x,y)
                if pp is None or any(v is None for v in vv):uncovered+=1
                key=f'{a}-{t}-{s}-{n}-{int(b)}-{int(e)}'
                exact[key].add((p,tuple(values)))
        candidates={k:[next(iter(v))[0],list(next(iter(v))[1])] for k,v in exact.items() if len(v)==1 and k not in estimates.HEALTH_OBSERVATIONS.get(c,{}) and k.split('-')[-2]=='1'}
        out['products'][c]={'errors':{k:stats(v) for k,v in points.items()},'uncovered':uncovered,'unambiguous_smoker_exact_candidates':candidates,'conflicting_conditions':sum(len(v)>1 for v in exact.values())}
    return out

if __name__=='__main__':
    import sys
    if '--stats' in sys.argv:print(json.dumps(request('/v1/stats'),ensure_ascii=False))
    else:print(json.dumps(audit(),ensure_ascii=False,indent=2))
