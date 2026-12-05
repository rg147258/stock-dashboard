"""Publish verified incremental FinMind bars to a dedicated chart worktree."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import json
import math
from pathlib import Path
import sys

import signals

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from history.refresh import parse, retrieve, window, emerging_bars


def load(path):
    return json.loads(path.read_text(encoding='utf8'))


def store(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)+'\n', encoding='utf8')
    tmp.replace(path)


def checked(path, meta):
    rows = load(path)
    if not rows or (rows[0][0], rows[-1][0], len(rows)) != (meta['first'], meta['last'], meta['count']):
        raise ValueError(f'{path}: manifest mismatch')
    prev = ''
    for day, o, h, l, c, v in rows:
        if not (date.fromisoformat(day).isoformat() == day and prev < day
                and all(type(n) in (int, float) and math.isfinite(n) for n in (o,h,l,c))
                and 0 < l <= min(o,c) <= max(o,c) <= h and type(v) is int and v >= 0):
            raise ValueError(f'{path}: invalid stored bar on {day}')
        prev = day
    return rows


def validated_batch(code, records, since, target, emerging=None):
    seen = set(); omitted = {}; good = []
    for record in records:
        stamp = record['date']
        if (date.fromisoformat(stamp).isoformat() != stamp or not since <= stamp <= target
                or record['stock_id'] != code or stamp in seen):
            raise ValueError('source identity/date mismatch or duplicate')
        seen.add(stamp)
        if emerging is not None:
            bar=emerging.get(stamp)
            if not bar or not record['Trading_Volume'] or bar[1:] != [record[k] for k in ('max','min','close','Trading_Volume')]:
                omitted[stamp]='no independently matched emerging-market bar'; continue
            record=dict(record,open=bar[0])
        try:
            good.extend(parse(code, [record], since, target))
        except ValueError:
            omitted[stamp] = 'invalid OHLCV'
    return sorted(good), omitted


def is_closed(day):
    return signals.holiday(day, signals.fetch(signals.CAL+'?response=json&date='+str(day.year)+'0101'))


def update(out, seed, codes, day, fetch=retrieve, closed=is_closed):
    # The committed offline snapshot provides validated history and listing metadata.
    dest = out/'manifest.json'; seed_meta = load(seed/'manifest.json')
    if set(codes) != set(seed_meta['stocks']):
        raise ValueError('watchlist and committed history differ; refresh the offline snapshot first')
    prev = load(dest) if dest.exists() else None
    manifest = dict(prev or seed_meta); target = day.isoformat()
    if prev and (target < max(prev['latest'], prev.get('targetDate', '')) or
                 (target == prev.get('targetDate') and prev.get('status') in ('complete','closed')
                  and set(codes) == set(prev['stocks']))):
        print('Unchanged: prior coverage/status is newer or already final.'); return prev
    data = out/'data'; data.mkdir(parents=True, exist_ok=True)
    older = target < manifest['latest']
    market_closed = not older and closed(day)
    start = window(day, [])[0]; stocks = {}; issues = {}; sessions = set(); stock_days = {}

    def one(code):
        existing = prev is not None and code in prev['stocks']
        base = out if existing else seed
        meta = dict((prev if existing else seed_meta)['stocks'][code]); path = Path('data')/(code+'.json')
        rows = checked(base/path, meta); changed = not existing; problem = None
        if not older and not market_closed and meta['last'] < target:
            since = max(start, (date.fromisoformat(meta['last']) + timedelta(days=1)).isoformat())
            try:
                fresh, omitted = validated_batch(code, fetch(code, since, target), since, target, emerging_bars(code,since,target) if meta.get("market")=="興櫃" else None)
                meta.setdefault('omitted', {}).update(omitted)
                for bar in fresh: meta['omitted'].pop(bar[0], None)
                if fresh:
                    rows = [r for r in rows if r[0] >= start] + fresh
                    changed = True
                if rows[-1][0] < target: problem = 'no target-date bar'
            except (OSError, RuntimeError, ValueError, KeyError, TypeError, OverflowError) as exc:
                problem = f'source error: {type(exc).__name__}'
        meta.update(first=rows[0][0], last=rows[-1][0], count=len(rows))
        if changed: store(out/path, rows)
        return code, meta, {r[0] for r in rows}, problem

    with ThreadPoolExecutor(max_workers=4) as pool:
        for code, meta, days, problem in pool.map(one, sorted(codes)):
            stocks[code] = meta; sessions.update(days); stock_days[code] = days
            if problem: issues[code] = problem
    for code, meta in stocks.items():
        meta['missingWithinCoverage'] = sorted(d for d in sessions-stock_days[code] if meta['first'] < d < meta['last'])
        meta['omitted'] = {d:v for d,v in meta.get('omitted', {}).items() if d >= min(start,meta['first'])}
    if not older:
        manifest.update(asOf=max(manifest['asOf'],target), start=start, targetDate=target,
                        status='closed' if market_closed else 'partial' if issues else 'complete', issues=issues)
    manifest.update(stocks=stocks, latest=max(sessions)); store(dest, manifest)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--date', type=date.fromisoformat)
    args = parser.parse_args(); now = datetime.now(signals.TZ); day = args.date or now.date()
    if day > now.date(): parser.error('future target date')
    if day == now.date() and (now.hour,now.minute) < (13,45):
        print('Before Taipei 13:45; no chart publication.'); return 0
    codes = [symbol.split('.')[0] for symbol in signals.watchlist(ROOT/'index.html')]
    m = update(args.out, ROOT/'history', codes, day)
    print(f"{day}: {m.get('status','snapshot')} | {len(m['stocks'])} stocks | latest real bar {m['latest']} | {len(m.get('issues',{}))} unresolved")
    return 3 if m.get('status') == 'partial' else 0


if __name__ == '__main__':
    sys.exit(main())
