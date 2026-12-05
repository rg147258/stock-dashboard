"""Fetch and validate TaiwanStockPrice daily OHLCV; prices in TWD, volume in shares."""
from datetime import date, datetime, timedelta, timezone
import math


def parse(code, records, start, end):
    rows = {}
    for r in records:
        day = date.fromisoformat(r['date']).isoformat()
        o,h,l,c,v = (r[k] for k in ('open','max','min','close','Trading_Volume'))
        if not (r['stock_id'] == code and start <= day <= end and
                all(type(x) in (float,int) and math.isfinite(x) for x in (o,h,l,c)) and
                0 < l <= min(o,c) <= max(o,c) <= h and type(v) is int and v >= 0):
            raise ValueError(f'{code} invalid record: {r}')
        if day in rows: raise ValueError(f'{code} duplicate {day}')
        rows[day] = [day,o,h,l,c,v]
    return [rows[k] for k in sorted(rows)]


def window(end, old):
    try: start = end.replace(year=end.year-10)
    except ValueError: start = end.replace(year=end.year-10, day=28)
    cutoff = max(start, date.fromisoformat(old[-1][0])-timedelta(days=14)) if old else start
    return start.isoformat(), cutoff.isoformat()


def merge(old, fresh, start, cutoff):
    return [r for r in old if start <= r[0] < cutoff] + fresh


import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import time
import requests

HOME = Path(__file__).resolve().parent
URL = 'https://api.finmindtrade.com/api/v4/data'
TZ = timezone(timedelta(hours=8))

def retrieve(code, cutoff, end):
    for attempt in range(3):
        try:
            r = requests.get(URL, params=dict(dataset='TaiwanStockPrice',data_id=code,start_date=cutoff,end_date=end),timeout=50)
            r.raise_for_status()
            b = r.json()
            if b['status'] != 200: raise RuntimeError(str(b)[:500])
            return b['data']
        except (requests.RequestException, RuntimeError):
            if attempt == 2: raise
            time.sleep(2**attempt)


LISTING_URLS = [f'https://isin.twse.com.tw/isin/C_public.jsp?strMode={i}' for i in (2,4,5)]

def listings(codes):
    out = {}
    for url in LISTING_URLS:
        response = requests.get(url,timeout=45)
        response.raise_for_status()
        for tr in re.findall(r'(?is)<tr[^>]*>(.*?)</tr>',response.content.decode('cp950',errors='replace')):
            cells = [re.sub('<[^>]*>', '', td).strip() for td in re.findall(r'(?is)<td[^>]*>(.*?)</td>',tr)]
            if len(cells) < 4 or not cells[0].split(): continue
            code = cells[0].split()[0]
            if code in codes:
                out[code] = dict(isin=cells[1],marketListed=date.fromisoformat(cells[2].replace('/','-')).isoformat(),market=cells[3])
    if set(codes) != set(out): raise ValueError('missing official listing: '+str(set(codes)-set(out)))
    return out


CNYES = 'https://ws.api.cnyes.com/ws/api/v1/charting/history'


def emerging_bars(code, start, end):
    # This API takes the NEWER bound in `from` and caps long windows.
    day = date.fromisoformat(start)
    last = date.fromisoformat(end)
    def epoch(d):
        return int(datetime(d.year, d.month, d.day, tzinfo=TZ).timestamp())
    bars = {}
    while day <= last:
        stop = min(last, day + timedelta(days=364))
        params = {'symbol': f'TWG:{code}:STOCK', 'resolution': 'D',
                  'from': epoch(stop + timedelta(days=1)), 'to': epoch(day - timedelta(days=1))}
        response = requests.get(CNYES, params=params, timeout=50)
        response.raise_for_status()
        payload = response.json()
        batch = payload['data']
        if payload['statusCode'] != 200 or batch['s'] != 'ok':
            raise ValueError(f'{code}: failed Cnyes chart')
        for t,*values in zip(*(batch[k] for k in 'tohlcv'), strict=True):
            d = datetime.fromtimestamp(t, TZ).date()
            if day <= d <= stop:
                if d.isoformat() in bars: raise ValueError(f'{code}: duplicate Cnyes day {d}')
                bars[d.isoformat()] = values
        day = stop + timedelta(days=1)
    if not bars: raise ValueError(f'{code}: empty Cnyes chart')
    return bars


def retain_verified(rows, evidence, start, end):
    by_day = {row[0]: row for row in rows}
    for day, item in evidence.items():
        if start <= day <= end:
            if item['bar'][0] != day: raise ValueError('backfill date mismatch')
            by_day[day] = item['bar']
    return [by_day[d] for d in sorted(by_day)]


def build(end, full=False, fetch=retrieve):
    html = (HOME.parent/'index.html').read_text('utf8')
    entries,_ = json.JSONDecoder().raw_decode(html,re.search(r'(?m)^const\s+E\s*=\s*',html).end())
    wearables = json.loads((HOME.parent/'daily'/'wearables.json').read_text('utf8'))
    codes = {e['code']:e['name'] for e in entries + wearables}
    if not codes or any(not re.fullmatch('[0-9]{4}',c) for c in codes): raise ValueError('invalid watchlist')
    path = HOME/'manifest.json'
    prev = json.loads(path.read_text('utf8'))['stocks'] if path.exists() and not full else {}
    start,_ = window(end,[])
    endstr = end.isoformat()
    archive = HOME/'audit'/'additions.json'
    verified = json.loads(archive.read_text('utf8')) if archive.exists() else {}
    listed = listings(codes)
    def one(code):
        target = HOME/'data'/f'{code}.json'
        old = json.loads(target.read_text('utf8')) if code in prev and target.exists() else []
        esb = listed[code]['market'] == '興櫃'
        if esb and not prev.get(code, {}).get('openSource'):
            old = []  # Do not reuse an ESB history built with reference prices as opens.
        _,cutoff = window(end,old)
        records = fetch(code,cutoff,endstr)
        if not records: raise ValueError(f'{code}: empty response')
        omitted = {k:v for k,v in prev.get(code,{}).get('omitted',{}).items() if start <= k < cutoff}
        chart = emerging_bars(code, cutoff, endstr) if esb else {}
        good = []
        for r in records:
            if r['stock_id'] != code or not cutoff <= r['date'] <= endstr: raise ValueError('source identity/date mismatch')
            o,h,l,c=(r[k] for k in ('open','max','min','close'))
            if esb:
                bar = chart.get(r['date'])
                if not bar or bar[1:] != [h,l,c,r['Trading_Volume']] or not r['Trading_Volume']:
                    omitted[r['date']] = 'no independently matched emerging-market bar'
                    continue
                o = bar[0]
                r = dict(r, open=o)
            if not (0 < l <= min(o,c) <= max(o,c) <= h):
                omitted[r['date']] = 'invalid price range' if min(o,h,l,c)>0 else 'no complete OHLC'
            else: good.append(r)
        rows = merge(old,parse(code,good,cutoff,endstr),start,cutoff)
        rows = retain_verified(rows, verified.get(code,{}), start, endstr)
        omitted = {d:v for d,v in omitted.items() if d not in verified.get(code,{})}
        if not rows or (old and rows[-1][0] < old[-1][0]): raise ValueError(f'{code}: no usable or regressing coverage')
        if esb and not good: raise ValueError(f'{code}: no verified emerging-market bars')
        return code,rows,dict(name=codes[code],first=rows[0][0],last=rows[-1][0],count=len(rows),omitted=omitted)
    with ThreadPoolExecutor(5) as pool: result = sorted(pool.map(one,codes))
    sessions = sorted({row[0] for _,rows,_ in result for row in rows})
    manifest = dict(listingSources=LISTING_URLS,source='FinMind TaiwanStockPrice',url=URL,asOf=endstr,start=start,latest=sessions[-1],stocks={})
    if path.exists():
        audit = json.loads(path.read_text('utf8')).get('backfillAudit')
        if audit: manifest['backfillAudit'] = audit  # dated snapshot, not today's coverage
    def save(file,obj):
        tmp = file.with_suffix('.tmp'); tmp.write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n',encoding='utf8'); tmp.replace(file)
    (HOME/'data').mkdir(exist_ok=True)
    for code,rows,meta in result:
        days = {r[0] for r in rows}
        meta['missingWithinCoverage'] = [d for d in sessions if meta['first'] < d < meta['last'] and d not in days]
        meta.update(listed[code])
        if verified: meta['backfillAdded'] = sum(d in days for d in verified.get(code,{}))
        if listed[code]['market'] == '興櫃':
            meta.update(openSource='Cnyes daily OHLCV', openSourceUrl=CNYES, symbol=f'TWG:{code}:STOCK')
        manifest['stocks'][code] = meta
        save(HOME/'data'/f'{code}.json',rows)
    save(path,manifest)
    print(f"{len(result)} symbols, {sum(len(rows) for _,rows,_ in result)} rows, {start} through {sessions[-1]}")

if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--full',action='store_true',help='download full window, including old corrections')
    build(datetime.now(TZ).date(),cli.parse_args().full)
