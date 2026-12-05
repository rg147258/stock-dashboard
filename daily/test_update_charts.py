import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import update_charts as charts


class ChartPublication(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)/'out'; self.seed = Path(temp.name)/'seed'
        (self.seed/'data').mkdir(parents=True)
        self.codes = ['1111', '2222']; self.day = date(2026, 12, 4)
        stocks = {}
        for code in self.codes:
            row = ['2026-12-01',10,12,9,11,100]
            (self.seed/'data'/f'{code}.json').write_text(json.dumps([row]))
            stocks[code] = dict(name=code, first=row[0], last=row[0], count=1, omitted={})
        (self.seed/'manifest.json').write_text(json.dumps(dict(stocks=stocks,latest=row[0],asOf=row[0],start='2016-12-01')))

    def update(self, fetch, closed=False):
        return charts.update(self.out, self.seed, self.codes, self.day, fetch, lambda day: closed)

    def record(self, code, day='2026-12-04'):
        return dict(date=day, stock_id=code, open=11,max=13,min=10,close=12,Trading_Volume=25)

    def test_partial_retry_then_no_download(self):
        calls=[]
        def fetch(code,start,end):
            calls.append((code,start,end)); return [self.record(code)] if code=='1111' else []
        m=self.update(fetch)
        self.assertEqual(m['status'],'partial'); self.assertEqual(m['stocks']['2222']['last'],'2026-12-01')
        self.assertEqual(sorted(calls),[(c,'2026-12-02','2026-12-04') for c in self.codes]); calls.clear()
        def retry(code,start,end):
            calls.append(code); return [self.record(code)]
        m=self.update(retry); self.assertEqual(calls,['2222']); self.assertEqual(m['status'],'complete')
        before=(self.out/'manifest.json').read_bytes(); self.update(lambda *args: self.fail('redundant download'))
        self.assertEqual(before,(self.out/'manifest.json').read_bytes())
    def test_invalid_bar_does_not_poison_later_days(self):
        def fetch(code, start, end):
            bad=self.record(code,'2026-12-02'); bad['min']=0
            return [bad, self.record(code)]
        m=self.update(fetch)
        self.assertEqual(m['stocks']['1111']['last'],'2026-12-04')
        self.assertIn('2026-12-02',m['stocks']['1111']['omitted'])

    def test_wrong_symbol_and_failed_source_keep_verified_rows(self):
        def fetch(code, start, end):
            if code=='1111': raise OSError('offline')
            return [self.record('3333')]
        m=self.update(fetch); self.assertEqual(set(m['issues']),set(self.codes))
        for code in self.codes:
            self.assertEqual(m['stocks'][code]['count'],1)
            self.assertEqual(m['stocks'][code]['last'],'2026-12-01')

    def test_holiday_and_old_dispatch_do_not_fabricate_or_regress(self):
        m=self.update(lambda *a: self.fail('holiday download'), True)
        self.assertEqual((m['status'],m['latest']),('closed','2026-12-01'))
        original=(self.out/'manifest.json').read_bytes(); self.day=date(2026,12,2)
        self.update(lambda *a:self.fail('older target'))
        self.assertEqual(original,(self.out/'manifest.json').read_bytes())
