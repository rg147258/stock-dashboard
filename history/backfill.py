"""Audit existing watchlist window. Use --cache DIR to replay cached source responses."""
import argparse, bisect, csv, hashlib, json, math, time, os
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import date,datetime,timedelta
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import threading
TWSE_LOCK=threading.Lock()
TWSE_NEXT=0.0
import requests
from refresh import TZ, URL, CNYES, HOME
YAHOO='https://query1.finance.yahoo.com/v8/finance/chart/'
MONEYDJ='https://www.moneydj.com/z/BCD/czkc1.djbcd'
TPEX='https://www.tpex.org.tw/www/zh-tw/emerging/historical'
TWSE='https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY'
OTC='https://www.tpex.org.tw/www/zh-tw/afterTrading/tradingStock'
def match(row,ref,scale):
    if not row or not ref or any(type(x) not in (float,int) or not math.isfinite(x) for x in row+ref): return None
    o,h,l,c,v=row
    if not (0<l<=min(o,c)<=max(o,c)<=h and [h,l,c]==ref[1:4] and ref[4]>0 and type(ref[4]) is int and Decimal(str(v))*scale==ref[4]): return None
    return [o,h,l,c,ref[4]]
def open_ok(row,reliable): return reliable or row[1]==row[2]
def read(p): return json.loads(p.read_text('utf8'))
def dump(p,x):
    tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n','utf8');tmp.replace(p)
def epoch(d): return int(datetime.combine(d,datetime.min.time(),tzinfo=TZ).timestamp())
def tai(t): return datetime.fromtimestamp(t,TZ).date().isoformat()
def download(job,cache):
    kind,c,url,params=job
    url=requests.Request('GET',url,params=params).prepare().url
    key=hashlib.sha256(url.encode()).hexdigest(); p=cache/(key+'.json')
    if not p.exists():
        for n in range(3):
            try:
                if kind=='twse':
                    global TWSE_NEXT
                    with TWSE_LOCK:
                        time.sleep(max(0,TWSE_NEXT-time.monotonic())); TWSE_NEXT=time.monotonic()+3.2
                r=requests.get(url,headers={'User-Agent':'Mozilla/5.0',**({'Referer':'https://www.moneydj.com/'} if kind.startswith('moneydj') else {})},timeout=30)
                if kind=='yahoo' and r.status_code==404 and r.json()['chart']['error']: break
                r.raise_for_status()
                if not kind.startswith('moneydj'): r.json()
                elif r.content.lstrip().lower().startswith(b'<!doctype'): raise ValueError('unexpected HTML')
                break
            except Exception as e:
                if n==2: return dict(kind=kind,code=c,url=url,error=str(e))
                time.sleep(1+n)
        t=p.with_suffix('.tmp');t.write_bytes(r.content);t.replace(p)
    return dict(kind=kind,code=c,url=url,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),key=key)
def schedule(m,days,existing):
    start=date.fromisoformat(m['start']);end=date.fromisoformat(m['asOf']); out=[]
    for c,meta in m['stocks'].items():
        gaps=days-set(existing[c]); market=meta['market'];sym=c+('.TW' if market=='上市' else '.TWO')
        out.append(('yahoo',c,YAHOO+sym,dict(period1=epoch(start),period2=epoch(end+timedelta(days=1)),interval='1d')))
        if not gaps: continue
        for label,a in [('regular',c),('esb','ASR'+c)]:
            if not (market=='興櫃' or min(gaps)<meta['marketListed'] or c=='5292'): continue
            out.append(('moneydj:'+label,c,MONEYDJ,dict(a=a,b='D',c=9999)))
        out.append(('finmind',c,URL,dict(dataset='TaiwanStockPrice',data_id=c,start_date=m['start'],end_date=m['asOf'])))
        for year in sorted({int(d[:4]) for d in gaps}|{end.year}):
            lo=max(start,date(year,1,1))-timedelta(days=1);hi=min(end,date(year,12,31))+timedelta(days=1)
            for venue in (['TWG'] if market=='興櫃' else ['TWS','TWG']):
                out.append(('cnyes:'+venue,c,CNYES,{'symbol':f'{venue}:{c}:STOCK','resolution':'D','from':epoch(hi),'to':epoch(lo)}))
    return out

def load():
    m=read(HOME/'manifest.json'); rows={c:{r[0]:r[1:] for r in read(HOME/'data'/(c+'.json'))} for c in m['stocks']};days=set.union(*(set(v) for v in rows.values())); return m,rows,days

def official_jobs(m,days,rows):
    for c,meta in m['stocks'].items():
        jobs={}
        for d in sorted(days-set(rows[c])):
            month=d[:7]; kind=('esb' if meta['market']=='興櫃' or d<meta['marketListed'] else 'twse' if meta['market']=='上市' else 'otc')
            if kind=='twse': url,params=TWSE,dict(stockNo=c,date=month.replace('-','')+'01',response='json')
            else: url,params=(TPEX if kind=='esb' else OTC),dict(code=c,date=month.replace('-','/')+'/01',response='json')
            jobs[kind,month]=(kind,c,url,params)
        yield from jobs.values()

def num(x):
    try: return float(str(x).replace(',',''))
    except ValueError: return None

def decode(k,c,b,meta):
    out={}
    if k=='finmind':
        if b['status']!=200: raise ValueError(str(b)[:200])
        for r in b['data']:
            if r['stock_id']!=c or r['date'] in out: raise ValueError('identity/duplicate')
            out[r['date']]=[r[x] for x in ('open','max','min','close','Trading_Volume')]
    elif k.startswith('cnyes'):
        if b['statusCode']!=200 or b['data']['s']!='ok': raise ValueError(str(b)[:160])
        for t,*a in zip(*(b['data'][x] for x in 'tohlcv'),strict=True): out[tai(t)]=a
    elif k.startswith('moneydj'):
        if '無資料' in b: return out
        columns=b.split()[:6]
        if len(columns)!=6: raise ValueError('unexpected MoneyDJ format')
        for d,*values in zip(*(x.split(',') for x in columns),strict=True):
            day=date.fromisoformat(d.replace('/','-')).isoformat()
            if day in out: raise ValueError('duplicate MoneyDJ date')
            out[day]=[num(x) for x in values]
    elif k=='yahoo':
        if b['chart']['error']: raise ValueError(str(b['chart']['error']))
        j=b['chart']['result'][0]; m=j['meta'];sym=c+('.TW' if meta['market']=='上市' else '.TWO')
        if (m['symbol'],m['currency'],m['instrumentType'],m['exchangeTimezoneName'])!=(sym,'TWD','EQUITY','Asia/Taipei'): raise ValueError('identity/units mismatch')
        quotes=j['indicators']['quote'][0]
        for t,*a in zip(j.get('timestamp',[]),*(quotes.get(x,[]) for x in ('open','high','low','close','volume')),strict=True):
            # Yahoo encodes exchange decimal prices as IEEE single-precision.
            if None not in a: out[tai(t)]=[round(x,2) if abs(x-round(x,2))<=max(1e-6,x*6e-8) else x for x in a[:4]]+[a[4]]
    else:
        if str(b.get('stat')).lower()!='ok':
            if '沒有' in str(b.get('stat')) or '無資料' in str(b.get('stat')) or str(b.get('stat')).startswith('查無股票代碼'): return out
            raise ValueError(str(b)[:180])
        table=b if k=='twse' else b['tables'][0]; title=table.get('subtitle',table.get('title',''))
        if not table.get('data'): return out
        if c not in title.split() or meta['name'].rstrip('*') not in title: raise ValueError('official identity mismatch: '+title)
        for r in table['data']:
            year,month,dd=r[0].strip('* ').split('/'); d=date(int(year)+1911,int(month),int(dd)).isoformat(); n=[num(x) for x in r[1:]]
            if k=='esb':
                if table['fields'][1:7]!=['成交股數','成交金額(元)','成交最高','成交最低','成交均價','筆數']: raise ValueError('unrecognized ESB units')
                out[d]=[None,n[2],n[3],None,int(n[0]),int(n[6]),int(n[5])]
            else:
                if k=='twse' and table['fields'][1]!='成交股數': raise ValueError('unrecognized TWSE units')
                if k=='otc' and table['fields'][1] not in ('成交張數','成交仟股'): raise ValueError('unrecognized OTC units')
                out[d]=n[2:6]+[int(n[0]) if n[0] is not None else None]
    return out

def constrained_first(raw,ref,off):
    # Read the vendor's actual O and C. Prove them from the official execution
    # count/range; never assign either endpoint from the close or an average.
    if not raw or not off or not ref or off[5]!=0 or off[6]<=0 or off[4]!=ref[4] or off[1:3]!=ref[1:3] or ref[4]<=0: return None
    o,_,_,c,lots=raw;h,l=off[1:3]
    if None in raw or c!=ref[3] or not (h>=l>0) or abs(lots*1000-ref[4])>1000: return None
    if h==l and o==l==c or off[6]==2 and h>l and {o,c}=={h,l}:return [o,h,l,c,ref[4]]
    return None


def dj_bar(row,ref,off):
    # Source volume is rounded lots, never the output share count.
    if not row or not ref or not off or any(x is None for x in row) or row[4]<0 or abs(row[4]*1000-ref[4])>500: return None
    if off[1:3]!=row[1:3] or off[4]!=ref[4] or off[5]!=0 or off[6]<=0: return None
    return match(row[:4]+[ref[4]],ref,1)


def market_evidence(d,bar,ref,official):
    if not official: return False
    if len(official)==7: return official[1:3]==bar[1:3] and official[4]==ref[4] and official[5]==0
    return False

def evaluate(c,meta,base,ds,src,ids):
    fm=src.get('finmind',{}); accepted={}; gaps={}; provenance={}
    kinds=('cnyes:TWG','cnyes:TWS','yahoo'); anchors={}; recent={}
    for k in kinds:
        q=src.get(k,{})
        for scale in ([1] if k=='yahoo' else [1,1000]):
            matches={d:match(row,fm.get(d),scale) for d,row in q.items()}; good=sorted(d for d,v in matches.items() if v)
            diverse=sorted(d for d in good if matches[d][0]!=matches[d][3] and matches[d][0]!=fm[d][0])
            anchors[k,scale]=(good,diverse)
        # Distinct recent price anchors even where older vendor units differ.
        recent[k]=[d for d in sorted(set(q)&set(base),reverse=True) if any(match(q[d],base[d],s) for s in (1,1000))][:3]
    dj_anchors={};dj_recent={}
    for k in ('moneydj:esb','moneydj:regular'):
        chart=src.get(k,{}); good=[]
        for day,row in chart.items():
            ref=fm.get(day); refbar=src.get('esb',{}).get(day)
            if not dj_bar(row,ref,refbar): continue
            if row[0]==row[3] or row[0]==ref[0]: continue  # informative first-price anchors only
            for vkind in ('cnyes:TWG','cnyes:TWS'):
                other=src.get(vkind,{}).get(day)
                if not other: continue
                # Earlier TWG responses report [low, first, high, last].
                # Only use as corroboration of explicitly labeled MoneyDJ OHLC.
                mapped=([other[1],other[2],other[0],other[3]] if day<'2019-03-18' and c=='4980' else other[:4])
                if row[:4]==mapped: good.append(day);break
        dj_anchors[k]=sorted(good)
        dj_recent[k]=[day for day in sorted(set(chart)&set(base),reverse=True) if chart[day][:4]==base[day][:4] and chart[day][4] is not None and abs(chart[day][4]*1000-base[day][4])<=500][:3]
    for d in sorted(ds-set(base)):
        ref=fm.get(d); early=d<meta['marketListed'] or meta['market']=='興櫃'; okind=next((s for s in ('esb','twse','otc') if d in src.get(s,{})), 'esb' if early else ('twse' if meta['market']=='上市' else 'otc')); early=okind=='esb'; off=src.get(okind,{}).get(d); why='no dated record; listing history not inferred'
        if ref or off: why='incomplete or conflicting trade evidence'
        if (off and ((early and off[4]==0 and off[5]==0) or (okind=='twse' and off[4]==0))) or (ref and ref[4]==0 and not (off and (off[4] or (early and off[5])))):
            if not (ref and ref[4]>0) and not any((src.get(k,{}).get(d) or [0])[-1] for k in (*kinds,'moneydj:esb','moneydj:regular')):
                gaps[d]='no_trade';continue
            why='conflicting zero and positive volume'
        if early and ref and ref[4]>0: why='no verified first trade on raw price/share scale'
        if c=='6526' and d<'2022-06-22' and ref and ref[4]>0:
            gaps[d]='predecessor identity not spliced';continue
        for k in kinds:
            row=src.get(k,{}).get(d)
            if not ref or not row or not recent[k]: continue
            for scale in ((1,) if k=='yahoo' else (1,1000)):
                v=match(row,ref,scale)
                if not v: continue
                good,diverse=anchors[k,scale]; day=date.fromisoformat(d)
                lo=(day-timedelta(days=45)).isoformat();hi=(day+timedelta(days=45)).isoformat(); neighbors=[dd for dd in good[bisect.bisect_left(good,lo):bisect.bisect_right(good,hi)] if dd!=d]
                if len(neighbors)<2: continue
                if early:
                    if not market_evidence(d,v,ref,off): continue
                    # Legacy emerging feeds can alias OHLC. Reject ambiguous opens;
                    # even modern Yahoo emerging series often encode open == close.
                    diverse_local=[dd for dd in diverse[bisect.bisect_left(diverse,lo):bisect.bisect_right(diverse,hi)] if dd!=d]
                    reliable=k.startswith('cnyes') and d>='2019-03-18' and len(diverse_local)>=3
                    if k=='yahoo' and v[0] not in (v[3],ref[0]):
                        corroborating=[dd for dd in diverse_local if any(src.get(kk,{}).get(dd,[])[:4]==src[k][dd][:4] for kk in ('cnyes:TWG','cnyes:TWS'))]
                        reliable=len(corroborating)>=3
                    if not open_ok(v,reliable): continue
                elif not off or off[:4]!=v[:4] or (okind=='twse' and off[4]!=v[4]): continue
                elif okind=='otc' and (off[4] is None or abs(off[4]*1000-v[4])>=1000): continue
                near=sorted(neighbors,key=lambda x:abs((date.fromisoformat(x)-day).days))[:2]
                accepted[d]=v;provenance[d]=dict(bar=[d]+v,chart=k,scale=scale,raw=row,finmind=ref,exchange=off,queryIds=[ids[k][d],ids['finmind'][d],ids[okind][d]],localOverlap=near,recentOverlap=recent[k],openCheck=('confirmed single traded price' if v[1]==v[2] else 'reported chart open; local distinct opens' if early else 'exchange open'))
                break
            if d in accepted:break
        if d not in accepted and early and off and ref and ref[4]>0:
            for k in ('moneydj:esb','moneydj:regular'):
                row=src.get(k,{}).get(d); v=dj_bar(row,ref,off)
                if not v or len(dj_recent[k])<2: continue
                day=date.fromisoformat(d); dates=dj_anchors[k]; lo=(day-timedelta(days=45)).isoformat();hi=(day+timedelta(days=45)).isoformat(); near=[dd for dd in dates[bisect.bisect_left(dates,lo):bisect.bisect_right(dates,hi)] if dd!=d]
                if len(near)<2:continue
                other=src.get('cnyes:TWG',{}).get(d);other_id=ids.get('cnyes:TWG',{}).get(d)
                if c=='4980' and d<'2019-03-18' and (not other or [other[1],other[2],other[0],other[3]]!=v[:4]):continue
                supporting=[]
                if other and d>='2019-03-18' and other[0]!=v[0]:
                    legacy_confirmed=(c=='4980' and other[2]>other[0] and [other[1],other[2],other[0],other[3]]==v[:4])
                    if not legacy_confirmed:
                        yh=src.get('yahoo',{}).get(d)
                        if not yh or yh[:4]!=v[:4] or yh[0]==yh[3] or not (0<yh[4]<=v[4] and v[4]-yh[4]<1000): continue
                        if not any(src.get('yahoo',{}).get(dd,[])[:4]==src[k][dd][:4] for dd in near): continue
                        supporting=[ids['yahoo'][d]]
                near=sorted(near,key=lambda dd:abs((date.fromisoformat(dd)-day).days))[:2]
                accepted[d]=v;provenance[d]=dict(bar=[d]+v,chart=k,raw=row,finmind=ref,exchange=off,volumeSource='TPEx exact shares = FinMind; MoneyDJ rounded lots only for cross-check',queryIds=[ids[k][d],ids['finmind'][d],ids[okind][d]]+([other_id] if other_id is not None else [])+supporting,localOverlap=near,recentOverlap=dj_recent[k],openCheck='MoneyDJ reported open; Cnyes neighboring distinct opens',otherChart=other)
                break
        if d not in accepted and early and off and ref:
            for k in ('cnyes:TWG','cnyes:TWS'):
                raw=src.get(k,{}).get(d);v=constrained_first(raw,ref,off)
                if not v or not recent[k]:continue
                near=sorted(dd for dd in src[k] if dd!=d and abs((date.fromisoformat(d)-date.fromisoformat(dd)).days)<=45 and constrained_first(src[k][dd],fm.get(dd),src.get('esb',{}).get(dd)))
                if len(near)<2:continue
                accepted[d]=v;provenance[d]=dict(bar=[d]+v,chart=k,raw=raw,finmind=ref,exchange=off,queryIds=[ids[k][d],ids['finmind'][d],ids[okind][d]],localOverlap=sorted(near,key=lambda dd:abs((date.fromisoformat(d)-date.fromisoformat(dd)).days))[:2],recentOverlap=recent[k],openCheck='reported first/last proven by official one-price range or exactly two executions at distinct endpoints',volumeSource='TPEx exact on-system shares = FinMind')
                break
        if d not in accepted:
            if off and not early and ref and ref[4]>0 and None in off[:4]:why='positive volume but exchange regular-session OHLC unavailable'
            if off and early and off[5]>0:why='separate off-system trades; volume scope unresolved'
            gaps[d]=why
    return accepted,gaps,provenance

def audit(cache):
    m,rows,ds=load(); out=HOME/'audit';out.mkdir(exist_ok=True);cache.mkdir(parents=True,exist_ok=True)
    baseline={c:dict(v) for c,v in rows.items()}; previous={}
    if (out/'additions.json').exists():
        previous=read(out/'additions.json')
        for c,items in previous.items():
            for day,item in items.items():
                if day in baseline[c]:
                    if baseline[c][day]!=item['bar'][1:]: raise ValueError(f'published bar changed since audit: {c} {day}')
                    del baseline[c][day]
    jobs=schedule(m,ds,baseline)+list(official_jobs(m,ds,baseline)); print(f'{len(jobs)} dated source queries across {len(rows)} codes',flush=True)
    with ThreadPoolExecutor(5) as p: logs=list(p.map(lambda j:download(j,cache),jobs))
    # The date in the current ISIN register need not mark a venue transfer.
    # Look for a previous venue wherever FinMind has a dated candidate record.
    extra={}; known={(k,c,tuple(p.items())) for k,c,u,p in jobs}
    primary={}
    for z in logs:
        if z['kind'] not in ('esb','twse','otc') or 'error' in z: continue
        c=z['code']
        try: primary.setdefault(c,set()).update(decode(z['kind'],c,read(cache/(z['key']+'.json')),m['stocks'][c]))
        except (ValueError,IndexError,KeyError,TypeError): pass
    for z in logs:
        if z['kind']!='finmind' or 'error' in z: continue
        c=z['code']; ref=decode('finmind',c,read(cache/(z['key']+'.json')),m['stocks'][c]); meta=m['stocks'][c]
        for d in sorted(((ds-set(baseline[c]))&set(ref))-primary.get(c,set())):
            for kind,url in (('esb',TPEX),('otc',OTC)):
                params=dict(code=c,date=d[:7].replace('-','/')+'/01',response='json');key=(kind,c,tuple(params.items()))
                if key not in known: extra[key]=(kind,c,url,params)
    with ThreadPoolExecutor(5) as p: logs+=list(p.map(lambda j:download(j,cache),extra.values()))
    # A change between TWSE boards can be recorded as a new listing date.
    # Ask TWSE for active pre-registration dates not explained by TPEx.
    active={};covered={}
    for z in logs:
        k=z['kind'];c=z['code']
        if 'error' in z or k not in ('finmind','esb','otc'): continue
        try: decoded=decode(k,c,read(cache/(z['key']+'.json')),m['stocks'][c])
        except (ValueError,KeyError,IndexError,TypeError): continue
        if k=='finmind': active[c]={d for d,x in decoded.items() if x[4]>0}
        else: covered.setdefault(c,set()).update(decoded)
    prior={}
    for c,dates in active.items():
        for d in sorted((dates & ds)-set(baseline[c])-covered.get(c,set())):
            if d>=m['stocks'][c]['marketListed'] or m['stocks'][c]['market']!='上市':continue
            params=dict(stockNo=c,date=d[:7].replace('-','')+'01',response='json');prior[c,d[:7]]=('twse',c,TWSE,params)
    with ThreadPoolExecutor(5) as p: logs+=list(p.map(lambda j:download(j,cache),prior.values()))
    report=[];classified={};provs={};all_rows={}
    for c,meta in m['stocks'].items():
        src={}; ids={}; errors=[]; checks=0
        for i,z in enumerate(logs):
            if z['code']!=c: continue
            checks+=1;k=z['kind'];
            if 'error' not in z:
                try:
                    file=cache/(z['key']+'.json');body=file.read_bytes().decode('cp950') if k.startswith('moneydj') else read(file)
                    result=decode(k,c,body,meta);z['records']=len(result);src.setdefault(k,{}).update(result);ids.setdefault(k,{}).update(dict.fromkeys(result,i))
                except (KeyError,ValueError,IndexError,TypeError) as e: z['error']=str(e)
            if 'error' in z: errors.append(i)
        base=baseline[c];first=min(base);last=max(base);gains,gaps,prov=evaluate(c,meta,base,ds,src,ids)
        for d in previous.get(c,{}):
            if d in rows[c] and gains.get(d)!=rows[c][d]: raise ValueError(f'revalidation failed, refusing overwrite: {c} {d}')
        merged={**base,**gains};all_rows[c]=merged
        provs[c]=prov; classified[c]=gaps
        pre={d for d in ds if d<first};internal={d for d in ds if first<d<last and d not in base};tail={d for d in ds if d>last}
        no=sum(x=='no_trade' for x in gaps.values());remaining=len(gaps);assert len(gains)+remaining==len(pre)+len(internal)+len(tail)
        stock=dict(code=c,name=meta['name'],isin=meta['isin'],market=meta['market'],listed=meta['marketListed'],baselineFirst=first,baselineLast=last,baselineBars=len(base),precoverage=len(pre),internalGaps=len(internal),tailGaps=len(tail),candidates=len(gains)+remaining,added=len(gains),addedPrecoverage=len(pre&gains.keys()),noTrade=no,unknown=remaining-no,first=min(merged),last=max(merged),bars=len(merged),queries=checks,queryErrors=len(errors))
        report.append(stock)
        meta.update(first=min(merged),last=max(merged),count=len(merged),missingWithinCoverage=sorted(d for d in ds-set(merged) if min(merged)<d<max(merged)),omitted={d:v for d,v in meta['omitted'].items() if d not in gains},backfillAdded=len(gains))
    # Validation above completes for every code before any history file is replaced.
    for c,merged in all_rows.items():
        if rows[c]!=merged:dump(HOME/'data'/(c+'.json'),[[d]+merged[d] for d in sorted(merged)])
    m['backfillAudit']={'asOf':m['asOf'],'summary':'audit/stocks.json','unresolved':'audit/unresolved.json','provenance':'audit/additions.json','requests':'audit/queries.json'}
    dump(out/'stocks.json',report);dump(out/'unresolved.json',classified);dump(out/'additions.json',provs);dump(out/'queries.json',logs)
    with (out/'stocks.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=report[0]);w.writeheader();w.writerows(report)
    with (out/'candidates.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['code','name','date','baselinePosition','outcome']);
        for r in report:
            c=r['code'];g=classified[c];a=provs[c]
            for d in sorted(set(g)|set(a)):w.writerow([c,r['name'],d,'precoverage' if d<r['baselineFirst'] else 'tail' if d>r['baselineLast'] else 'internal','added' if d in a else g[d]])
    dump(HOME/'manifest.json',m)
    print({k:sum(r[k] for r in report) for k in ('baselineBars','precoverage','internalGaps','tailGaps','candidates','added','noTrade','unknown','bars','queryErrors')});print('4980:',next(r for r in report if r['code']=='4980'))

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument('--cache',type=Path,help='reuse immutable raw query responses (use an empty directory for a fresh audit)');args=cli.parse_args()
    if args.cache: audit(args.cache)
    else:
        with TemporaryDirectory(dir=HOME) as temp: audit(Path(temp))
