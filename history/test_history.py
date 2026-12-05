import unittest
from datetime import date
try:
    import refresh as f
except ModuleNotFoundError:
    f = None

class History(unittest.TestCase):
    def test_source_rows(self):
        self.assertTrue(hasattr(f, 'parse'), 'missing source parser')
        rec = dict(date='2026-11-30', stock_id='2330', open=2180, max=2200, min=2170, close=2195, Trading_Volume=77)
        parse = lambda rows: f.parse('2330', rows, '2016-12-01', '2026-12-01')
        self.assertEqual(parse([rec]), [['2026-11-30',2180,2200,2170,2195,77]])
        for bad in [dict(stock_id='1234'), dict(date='2026-12-02'), dict(min=3000),dict(Trading_Volume=-1)]:
            with self.assertRaises(ValueError): parse([{**rec, **bad}])

    def test_incremental_overlap_and_trimming(self):
        self.assertTrue(hasattr(f, 'window'), 'missing incremental window')
        old = [['2016-11-28',1,1,1,1,1],['2026-11-30',3,3,3,3,7]]
        self.assertEqual(f.window(date(2026,12,1), old), ('2016-12-01','2026-11-16'))
        revised = [['2026-11-30',4,4,4,4,8]]
        self.assertEqual(f.merge(old,revised,'2016-12-01','2026-11-16'), revised)
        self.assertEqual(f.window(date(2024,2,29), []), ('2014-02-28','2014-02-28'))

    def test_real_artifacts_cover_watchlist_and_manifest_matches(self):
        import json, pathlib, re
        home = pathlib.Path(__file__).parent
        html = (home.parent/'index.html').read_text('utf8')
        entries, _ = json.JSONDecoder().raw_decode(html, re.search(r'(?m)^const\s+E\s*=\s*',html).end())
        wearables = json.loads((home.parent/'daily'/'wearables.json').read_text('utf8'))
        codes = {entry['code'] for entry in entries + wearables}
        self.assertEqual({p.stem for p in (home/'data').glob('*.json')}, codes)
        m = json.loads((home/'manifest.json').read_text('utf8'))
        self.assertEqual(set(m['stocks']), codes)
        for code, meta in m['stocks'].items():
            rows = json.loads((home/'data'/f'{code}.json').read_text('utf8'))
            dates = [r[0] for r in rows]
            self.assertEqual(dates, sorted(set(dates)))
            self.assertEqual([meta['first'],meta['last'],meta['count']], [dates[0],dates[-1],len(rows)])
            self.assertTrue(m['start'] <= dates[0] <= dates[-1] <= m['asOf'])
            self.assertTrue(all(0 < l <= min(o,c) <= max(o,c) <= h and type(v) is int and v >= 0 for _,o,h,l,c,v in rows))

    def test_esb_identity_and_first_trade(self):
        import json, pathlib
        home = pathlib.Path(__file__).parent
        meta = json.loads((home/'manifest.json').read_text('utf8'))['stocks']['4980']
        self.assertEqual(meta['isin'], 'TW0004980008')
        self.assertEqual(meta['market'], '興櫃')
        # TPEx reports 30.03 as *previous average*, not the opening trade.
        day = '2026-12-04'
        if meta['first'] <= day <= meta['last']:
            rows = json.loads((home/'data/4980.json').read_text('utf8'))
            self.assertIn([day, 30.1, 31, 29.5, 30.1, 17741], [r for r in rows if r[0] == day])

    def test_listing_and_gap_evidence(self):
        import json, pathlib
        home = pathlib.Path(__file__).parent
        m=json.loads((home/'manifest.json').read_text('utf8'))
        self.assertIn('listingSources',m)
        universe = set()
        days = {}
        for code in m['stocks']:
            days[code] = {r[0] for r in json.loads((home/'data'/f'{code}.json').read_text('utf8'))}
            universe.update(days[code])
        for code,meta in m['stocks'].items():
            self.assertRegex(meta['isin'],r'^[A-Z]{2}[A-Z0-9]{9}[0-9]$')
            date.fromisoformat(meta['marketListed'])
            self.assertEqual(set(meta['missingWithinCoverage']), {d for d in universe-days[code] if meta['first'] < d < meta['last']})
            self.assertFalse(days[code].intersection(meta['omitted']))
