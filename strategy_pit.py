"""Point-in-time Granville event study (standard library only). See strategy-input.md."""
import argparse
import hashlib
import json
import math
import operator
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import fmean

OPS = {'>=': operator.ge, '>': operator.gt, '<=': operator.le, '<': operator.lt, '==': operator.eq}
TW = timezone(timedelta(hours=8))

def require(ok, message):
    if not ok: raise ValueError(message)

def number(x):
    return type(x) in (int, float) and math.isfinite(x)

def evaluate(data, split, hold=60, fee=14.25, tax=30, slip=10):
    require(data['version']==1 and data['benchmark'] and data['provenance'], 'missing schema version or provenance')
    require(type(hold) is int and hold>=1 and all(number(x) and x>=0 for x in (fee,tax,slip)) and fee+tax+slip<10000,'invalid costs or hold')
    ds, filters = data['sessions'], data['filters']; dates=[d['date'] for d in ds]
    require(dates==sorted(set(dates)) and split in dates and dates.index(split)>0,'invalid calendar / split')
    cut=dates.index(split); require(cut>hold+1 and len(ds)-cut>hold+1,'insufficient sessions on either side')
    for name,(key,op,value) in filters.items():
        require(name and key and op in OPS and number(value),'invalid filter')
    for d in ds:
        day=date.fromisoformat(d['date']); members=d['members']; rows=d['rows']
        require(day.isoformat()==d['date'] and number(d['benchmark_open']) and d['benchmark_open']>0,'date / benchmark')
        require(len(set(members))==len(members) and set(members)<=rows.keys(),'missing/duplicate member')
        for code,r in rows.items():
            require(type(r['buy_ok']) is bool and type(r['sell_ok']) is bool,'execution flags required')
            require((r['open'] is None and not(r['buy_ok'] or r['sell_ok'])) or (number(r['open']) and r['open']>0),'open invalid')
            require(number(r['factor']) and r['factor']>0,'factor invalid')
            require(isinstance(r['rules'],list) and all(type(x) is int and x in (1,2) for x in r['rules']) and len(set(r['rules']))==len(r['rules']) and (not r['rules'] or code in members),'rules invalid')
            if code in members:
                ts=datetime.fromisoformat(r['known_at']); require(ts.tzinfo is not None and ts.astimezone(TW).date()<=day,'future known_at')
            if r['rules']:
                for key,op,v in filters.values():require(number(r['features'].get(key)),'missing feature '+key)
    variants={'baseline':[], 'all':list(filters)}
    for n in filters:
        variants['only:'+n]=[n];variants['without:'+n]=[k for k in filters if k!=n]
    def empty():return dict(signals=0,filled=0,missed_entry=0,purged=0,right_censored=0,unresolved=0,pairs=[])
    groups={str(r):{p:{v:empty() for v in variants} for p in ('train','holdout')} for r in (1,2)}
    for i,d in enumerate(ds):
        train=i<cut; end=cut if train else len(ds)
        for code in d['members']:
            row=d['rows'][code]
            if not row['rules']:continue
            match={k for k,(key,op,val) in filters.items() if OPS[op](row['features'][key],val)}
            enter=i+1; exit_at=enter+hold; pair=None
            def bar(j):
                require(code in ds[j]['rows'],f'missing execution row {dates[j]} {code}');return ds[j]['rows'][code]
            if exit_at>=end:status='purged' if train else 'right_censored'
            elif not bar(enter)['buy_ok']:status='missed_entry'
            else:
                while exit_at<end and not bar(exit_at)['sell_ok']:exit_at+=1
                if exit_at==end:status='purged' if train else 'unresolved'
                else:
                    entry,exitrow=bar(enter),bar(exit_at)
                    gross=exitrow['open']*exitrow['factor']/(entry['open']*entry['factor']); net=gross*(1-(fee+tax+slip)/10000)/(1+(fee+slip)/10000)-1
                    bench=ds[exit_at]['benchmark_open']/ds[enter]['benchmark_open']-1
                    pair=(net,bench);status='filled'
            for rule in row['rules']:
                for variant,keys in variants.items():
                    if not match.issuperset(keys):continue
                    g=groups[str(rule)]['train' if train else 'holdout'][variant];g['signals']+=1;g[status]+=1
                    if pair:g['pairs'].append(pair)
    for phases in groups.values():
        for variants_out in phases.values():
            for g in variants_out.values():
                pairs=g.pop('pairs'); metrics=[None]*4
                if pairs and not g['unresolved']:
                    metrics=[fmean(x for x,y in pairs),fmean(y for x,y in pairs),fmean(x-y for x,y in pairs),fmean(x>y for x,y in pairs)]
                g.update(zip(('net_mean','benchmark_mean','excess_mean','excess_win_rate'),metrics))
    return dict(groups=groups,hold=hold,split=split,benchmark=data['benchmark'],provenance=data['provenance'],filters=filters,fee_bps=fee,sell_tax_bps=tax,slippage_bps=slip)

def unique(pairs):
    d={}
    for k,v in pairs:
        require(k not in d,'duplicate JSON key: '+k);d[k]=v
    return d

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('--split',required=True);p.add_argument('--hold',type=int,default=60)
    for k,v in [('fee',14.25),('tax',30),('slip',10)]:p.add_argument('--'+k,type=float,default=v,help='basis points')
    a=p.parse_args()
    try:
        blob=a.input.read_bytes();out=evaluate(json.loads(blob,object_pairs_hook=unique),a.split,a.hold,a.fee,a.tax,a.slip);out['input_sha256']=hashlib.sha256(blob).hexdigest();print(json.dumps(out,indent=2,allow_nan=False))
    except (ValueError,KeyError,TypeError,OSError) as e:p.exit(2,'Input error: '+str(e)+'\n')
