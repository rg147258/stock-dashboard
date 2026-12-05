"""台股觀察名單：盤後原價訊號。"""
from decimal import Decimal as D
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
import time
try:
    import requests
except ImportError:
    requests = None
from urllib.parse import quote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
TZ = timezone(timedelta(hours=8))
CAL = 'https://www.twse.com.tw/rwd/zh/holidaySchedule/holidaySchedule'
INDEX = '^TWII'



def rule(prices):
    if len(prices) != 242:
        raise ValueError("需要連續 242 個有效交易日")
    a, b, c = (sum(prices[i:i+240]) for i in range(3))
    prev, close = prices[-2:]
    variant = None
    if prev * 240 <= b and close * 240 > c and c > b:
        variant = '①' if b <= a else '②'
    def display(x): return round(float(x), 4)
    return dict(variant=variant, close=display(close), previous=display(prev),
                means=[display(x / 240) for x in (a, b, c)])


def watchlist(path):
    html = path.read_text(encoding='utf-8')
    start = re.search(r'(?m)^const\s+E\s*=\s*', html)
    if not start: raise ValueError('無法辨識歷史頁名單')
    entries, _ = json.JSONDecoder().raw_decode(html, start.end())
    result = {}
    entries += json.loads((ROOT/'daily'/'wearables.json').read_text(encoding='utf8'))
    for row in entries:
        code, name = row['code'], row['name']
        if not re.fullmatch(r'[0-9]{4}', code) or not name: raise ValueError('名單格式不符')
        symbol = code + {'上市':'.TW', '上櫃':'.TWO', '興櫃':'.ESB'}[row['mkt']]
        if result.setdefault(symbol, name) != name: raise ValueError('同代號名稱不一致')
    if not result: raise ValueError('名單為空')
    return dict(sorted(result.items()))


def holiday(day, body):
    if (body['stat'].lower() != 'ok' or body['date'][:4] != str(day.year)
            or body['fields'][:3] != ['日期','名稱','說明'] or not body['data']):
        raise ValueError('無法確認證交所年度行事曆')
    for stamp, label, note in body['data']:
        d = date.fromisoformat(stamp)
        if d.year != day.year: raise ValueError('行事曆年度不符')
        if d == day:
            if '開始交易' in label or '最後交易' in label: return False
            if any(x in label + note for x in ('放假','補假','無交易','休市','假日')): return True
            raise ValueError('無法辨識當日行事曆說明')
    return day.weekday() >= 5


def localday(stamp): return datetime.fromtimestamp(stamp, TZ).date()


def bars(raw, symbol):
    meta = raw['meta']
    if (meta['symbol'] != symbol or meta['currency'] != 'TWD' or meta['exchangeTimezoneName'] != 'Asia/Taipei'
            or meta['dataGranularity'] != '1d' or meta['instrumentType'] != ('INDEX' if symbol == INDEX else 'EQUITY')):
        raise ValueError('來源標的、幣別、市場時區或頻率不符')
    q = raw['indicators']['quote'][0]
    result = {}
    for stamp, price, volume in zip(raw['timestamp'], q['close'], q['volume'], strict=True):
        d = localday(stamp)
        if d in result: raise ValueError('來源含重複交易日')
        p = D(str(price)).quantize(D('0.01')) if price is not None else None
        valid = p is not None and p.is_finite() and p > 0 and (symbol == INDEX or (volume or 0) > 0)
        result[d] = p if valid else None
    return result


def window(index, target):
    days = sorted(d for d in index if d <= target)[-242:]
    if len(days) != 242 or days[-1] != target or not all(index[d] for d in days):
        raise ValueError('加權指數缺少目標日或連續有效日線不足')
    return days


def corporate(raw, days):
    for kind, events in raw.get('events', {}).items():
        for item in events.values():
            d = localday(item['date'])
            if days[0] <= d <= days[-1] and (kind != 'dividends' or d >= days[-5:][0]):
                raise ValueError('視窗內有拆併股等事件，或近五個交易日有配息')


def evaluate(b, raw, days):
    corporate(raw, days)
    values=[b.get(d) for d in days]
    if any(v is None for v in values): raise ValueError('指數交易日缺收盤或無成交；不補值')
    if any(abs(y-x) > x*D('0.105') for x,y in zip(values, values[1:])):
        raise ValueError('視窗內單日價格跳動逾 10.5%，保守排除')
    return rule(values)


def read(path): return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}


def store(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    text=json.dumps(data,ensure_ascii=False,sort_keys=True,indent=1)+'\n'
    if path.exists() and path.read_bytes()==text.encode(): return
    tmp=path.with_suffix('.tmp'); tmp.write_text(text,encoding='utf-8',newline='\n'); tmp.replace(path)


def publish(out, day, names, rows, issues, closes=None):
    dest=out/'days'/(day+'.json'); old=read(dest)
    if old and (old['universe'] != names or old['version'] != 1):
        raise ValueError('同日名單或版本已變動，停止合併')
    if old.get('checked') and '整體' in issues and not rows: return old['status']
    checked={**rows, **old.get('checked',{})}  # 已驗證的日線判讀不重複發出。
    if not checked.keys() <= names.keys(): raise ValueError('代號不在名單中')
    missing={k: issues.get(k,issues.get('整體',old.get('missing',{}).get(k,'尚未取得'))) for k in names if k not in checked}
    status='完整' if not missing else '部分涵蓋' if checked else '無法判讀'
    report=dict(version=1,date=day,status=status,universe=names,checked=checked,missing=missing)
    prices={**old.get('closes',{}), **{k:float(v) for k,v in (closes or {}).items() if k in names}}
    prices.update({k:v['close'] for k,v in checked.items() if 'close' in v})
    report['closes']=prices
    store(dest,report)
    if read(out/'latest.json').get('date','') <= day: store(out/'latest.json',report)
    return status


def fetch(url):
    req=Request(url,headers={'User-Agent':'Mozilla/5.0','Accept':'application/json'})
    for attempt in range(2):
        try:
            if requests is not None:
                with requests.get(url,headers=dict(req.header_items()),timeout=15) as response:
                    response.raise_for_status(); return response.json()
            with urlopen(req,timeout=15) as resp: return json.loads(resp.read(8_000_000))
        except (OSError,ValueError):
            if attempt: raise
            time.sleep(1)


def chart(symbol):
    for domain in ('query1','query2'):
        try:
            data=fetch(f'https://{domain}.finance.yahoo.com/v8/finance/chart/{quote(symbol,safe="")}?range=2y&interval=1d&events=div%2Csplits')
            return data['chart']['result'][0]
        except (OSError, ValueError, KeyError, TypeError, IndexError): time.sleep(0.5)
    raise OSError('兩個報價端點均無可辨識資料')


def reason(e):
    return str(e) if type(e) is ValueError and any('\u4e00' <= c <= '\u9fff' for c in str(e)) else '資料來源連線、內容或欄位異常'



def market_month(body,month):
    if body['stat'].upper()!='OK' or body['date'][:6]!=month.strftime('%Y%m') or not body['data']:
        raise ValueError('證交所市場成交資訊年度月份不符或未發布')
    idx=body['fields'].index('發行量加權股價指數'); di=body['fields'].index('日期'); out={}
    for row in body['data']:
        y,m,d=map(int,row[di].split('/')); day=date(y+1911,m,d)
        if day in out or (day.year,day.month)!=(month.year,month.month): raise ValueError('市場日期重複或月份不符')
        value=D(row[idx].replace(',',''))
        if not value.is_finite() or value<=0: raise ValueError('指數資料異常')
        out[day]=value
    return out


def month_data(month, day, cache):
    path=cache/(month.strftime('%Y-%m')+'.json') if cache and month<day.replace(day=1) else None
    if path and path.exists(): return market_month(read(path),month)
    body=fetch('https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?response=json&date='+month.strftime('%Y%m%d'))
    result=market_month(body,month)
    if path: store(path,body)
    return result


def market_window(day,cache=None):
    month=day.replace(day=1); observed={}
    for _ in range(15):
        observed.update(month_data(month,day,cache))
        if day not in observed: raise ValueError('證交所尚無目標日市場成交資料')
        if sum(d<=day for d in observed)>=242: return window(observed,day)
        month=(month-timedelta(days=1)).replace(day=1)
    raise ValueError('證交所可驗證交易日不足')


def official_prices(body,day,market):
    if body['date']!=day.strftime('%Y%m%d') or body['stat'].upper()!='OK': raise ValueError('交易所收盤行情日期不符')
    code,price=('證券代號','收盤價') if market=='TW' else ('代號','收盤')
    table,=[t for t in body['tables'] if {code,price,'成交股數'}<=set(t.get('fields',[]))]
    ci,pi,vi=(table['fields'].index(x) for x in (code,price,'成交股數')); out={}
    for row in table['data']:
        if not re.fullmatch(r'[0-9]{4}',row[ci]): continue
        p=row[pi].strip().replace(',',''); v=row[vi].strip().replace(',','')
        if not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',p) or not v.isdigit() or not int(v): continue
        sym=row[ci]+'.'+market
        if sym in out: raise ValueError('交易所報價代號重複')
        if D(p)>0: out[sym]=D(p)
    if not out: raise ValueError('無有效官方收盤行情')
    return out


def tpex_latest(rows,day):
    expected=f'{day.year-1911:03}{day:%m%d}'
    if not rows or any(x['Date']!=expected for x in rows): raise ValueError('櫃買最新報表非目標交易日')
    table=dict(fields=['代號','收盤','成交股數'],data=[[x['SecuritiesCompanyCode'],x['Close'],x['TradingShares']] for x in rows])
    return official_prices(dict(date=day.strftime('%Y%m%d'),stat='OK',tables=[table]),day,'TWO')


def official(day,market):
    url=('https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date='+day.strftime('%Y%m%d')+'&type=ALLBUT0999&response=json' if market=='TW' else
         'https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes?date='+day.strftime('%Y/%m/%d')+'&response=json')
    try: return official_prices(fetch(url),day,market)
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        if market!='TWO': raise
        return tpex_latest(fetch('https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes'),day)

def collect(day,out,cache=None):
    names=watchlist(ROOT/'index.html'); key=day.isoformat(); dest=out/'days'/(key+'.json'); old=read(dest)
    if old and old['universe']==names and old['version']==1 and old['status']=='完整':
        print(key,'當日名單已完整處理'); return 0
    try:
        body=fetch(CAL+'?response=json&date='+str(day.year)+'0101')
        if holiday(day,body): print(key,'證交所休市，不產生交易日報告'); return 0
        days=market_window(day,cache)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as e:
        publish(out,key,names,{}, {'整體':reason(e)}); print(key,'市場資料無法驗證：',reason(e)); return 2
    closes={}; failures={}
    for market in ('TW','TWO'):
        try: closes.update(official(day,market))
        except (OSError, ValueError, KeyError, TypeError, IndexError) as e: failures[market]=reason(e)
    def check(symbol):
        try:
            market=symbol.split('.')[1]
            if market=='ESB': return symbol,None,'興櫃議價交易，另列觀察，不套用上市櫃收盤訊號'
            if market in failures: return symbol,None,'官方市場行情未取得：'+failures[market]
            if symbol not in closes: raise ValueError('官方當日無有效收盤成交')
            raw=chart(symbol); history=bars(raw,symbol)
            if history.get(day) not in (None,closes[symbol]): raise ValueError('歷史來源與官方當日收盤不一致')
            history[day]=closes[symbol]
            return symbol,evaluate(history,raw,days),None
        except (OSError, ValueError, KeyError, TypeError, IndexError, ArithmeticError) as e:
            return symbol,None,reason(e)
    rows={}; issues={}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for symbol, row, problem in pool.map(check, sorted(names.keys()-old.get('checked',{}).keys())):
            if problem: issues[symbol]=problem
            else: rows[symbol]=row
    status=publish(out,key,names,rows,issues,closes)
    report=read(dest)
    print(key,status,'可判讀',len(report['checked']),'／',len(names),'；符合',sum(bool(v['variant']) for v in report['checked'].values()))
    return 2 if failures or not report['checked'] or '資料來源連線、內容或欄位異常' in issues.values() else 0


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--out',type=Path,required=True,help='指定報告資料夾'); p.add_argument('--date',type=date.fromisoformat,help='本機驗證用交易日，格式為年-月-日')
    p.add_argument('--cache',type=Path,help='已結束月份的官方市場成交資訊快取')
    args=p.parse_args(); now=datetime.now(TZ); day=args.date or now.date()
    if day>now.date(): p.error('不可指定未來交易日')
    if day==now.date() and (now.hour,now.minute)<(13,45): print('臺北時間未到 13:45，不產生當日報告'); return 0
    return collect(day,args.out,args.cache)

if __name__=='__main__': sys.exit(main())
