import unittest
from decimal import Decimal as D
import signals as s

class Rules(unittest.TestCase):
    def test_new_or_continuing_rise(self):
        for oldest, expected in [(12,'①'), (8,'②')]:
            prices = [D(oldest), D(8)] + [D(10)]*238 + [D(9), D(15)]
            self.assertEqual(s.rule(prices)['variant'], expected)
        self.assertIsNone(s.rule([D(10)] * 242)['variant'])
        with self.assertRaises(ValueError): s.rule([D(10)] * 241)

class Input(unittest.TestCase):
    def test_watchlist(self):
        universe = s.watchlist(s.ROOT/'index.html')
        self.assertEqual(universe['2330.TW'], '台積電')
        self.assertIn('4923.TWO', universe)

    def test_calendar(self):
        from datetime import date
        body={'stat':'ok','date':'20260101','fields':['日期','名稱','說明'], 'data':[['2026-02-23','農曆春節後開始交易日',''],['2026-02-20','農曆除夕及春節','依規定放假']]}
        self.assertTrue(s.holiday(date(2026,2,20),body))
        self.assertFalse(s.holiday(date(2026,2,23),body))
        with self.assertRaises(ValueError): s.holiday(date(2027,2,20),body)

    def test_market_data(self):
        from datetime import date
        raw={'meta':{'symbol':'2330.TW','currency':'TWD','instrumentType':'EQUITY','exchangeTimezoneName':'Asia/Taipei','dataGranularity':'1d'},'timestamp':[1796000400], 'indicators':{'quote':[{'close':[100], 'volume':[100]}]}}
        days=s.bars(raw,'2330.TW'); self.assertEqual(list(days.values()),[D(100)])
        with self.assertRaises(ValueError): s.bars(raw,'9999.TW')
        raw['indicators']['quote'][0]['volume']=[0]; self.assertEqual(list(s.bars(raw,'2330.TW').values()),[None])
        today=date(2026,11,30)
        with self.assertRaises(ValueError): s.window({today:D(100)}, today)
        with self.assertRaises(ValueError): s.corporate({'events':{'splits':{'1':{'date':1796000400}}}},[today])
        with self.assertRaises(ValueError): s.corporate({'events':{'dividends':{'1':{'date':1796000400}}}},[today])

class Publication(unittest.TestCase):
    def test_quote_without_signal_history(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as folder:
            out=Path(folder); s.publish(out,'2026-12-03',{'x':'甲'},{},{'x':'歷史不足'},{'x':D('12.50')})
            r=s.read(out/'latest.json'); self.assertEqual(r['closes'],{'x':12.5}); self.assertEqual(r['status'],'無法判讀')

    def test_retry_and_outage(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); day='2026-11-30'; names={'1.TW':'甲','2.TW':'乙'}
            first={'1.TW':{'variant':'①'}}
            def save(rows, issues): return s.publish(p, day, names, rows, issues)
            self.assertEqual(save(first,{'2.TW':'缺日'}), '部分涵蓋')
            self.assertEqual(save({}, {'整體':'來源中斷'}),'部分涵蓋')
            self.assertEqual(save({'2.TW':{'variant':None}}, {}),'完整')
            before={x:x.read_bytes() for x in p.rglob('*.json')}
            self.assertEqual(save({}, {'整體':'中斷'}),'完整')
            self.assertEqual(before,{x:x.read_bytes() for x in p.rglob('*.json')})
            self.assertEqual(s.publish(p,'2026-12-01',names,{}, {'整體':'無報價'}),'無法判讀')
            self.assertEqual(s.json.loads((p/'latest.json').read_text(encoding='utf-8'))['date'],'2026-12-01')

    def test_no_cross_on_a_missing_session_or_large_jump(self):
        from datetime import date,timedelta
        days=[date(2025,1,1)+timedelta(days=i) for i in range(242)]
        b=dict.fromkeys(days,D(10)); b.pop(days[25]);
        with self.assertRaises(ValueError): s.evaluate(b,{},days)
        b[days[25]]=D(10); b[days[5]]=D(30)
        with self.assertRaises(ValueError): s.evaluate(b,{},days)
        b[days[5]]=D(10); self.assertIsNone(s.evaluate(b,{},days)['variant'])

class Official(unittest.TestCase):
    def test_dated_market_inputs(self):
        from datetime import date
        d=date(2026,11,30); month={'date':'20261101','stat':'OK','fields':['日期','發行量加權股價指數'],'data':[['115/11/30','41,000.1']]}
        self.assertEqual(s.market_month(month,d), {d:D('41000.1')})
        quotes={'date':'20261130','stat':'OK','tables':[{'fields':['代號','收盤','成交股數'],'data':[['4923','45.85','1,023'],['6666','---','0']]}]}
        self.assertEqual(s.official_prices(quotes,d,'TWO'),{'4923.TWO':D('45.85')})
        with self.assertRaises(ValueError): s.official_prices(quotes,date(2026,12,1),'TWO')

    def test_alternative_tpex_requires_exact_roc_date(self):
        from datetime import date
        rows=[dict(Date='1151130',SecuritiesCompanyCode='4923',Close='45.85',TradingShares='67')]
        self.assertEqual(s.tpex_latest(rows,date(2026,11,30)),{'4923.TWO':D('45.85')})
        with self.assertRaises(ValueError): s.tpex_latest(rows,date(2026,12,1))

class Retry(unittest.TestCase):
    def test_market_outage_preserves_known_exclusion(self):
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp); day='2026-11-30'; names={'a':'甲','b':'乙'}
            s.publish(out,day,names,{'a':{'variant':None}},{'b':'已驗證缺價'})
            before=(out/'latest.json').read_bytes()
            s.publish(out,day,names,{}, {'整體':'市場來源中斷'})
            self.assertEqual(before,(out/'latest.json').read_bytes())

    def test_only_completed_official_months_are_cached(self):
        from datetime import date
        from pathlib import Path
        import tempfile
        from unittest.mock import patch
        d=date(2025,11,1); body={'stat':'OK','date':'20251101','fields':['日期','發行量加權股價指數'],'data':[['114/11/03','40,000']]}
        with tempfile.TemporaryDirectory() as tmp, patch.object(s,'fetch',return_value=body) as f:
            for _ in range(2): s.month_data(d,d,Path(tmp))
            self.assertEqual(f.call_count,2)
            for _ in range(2): s.month_data(d,date(2025,12,2),Path(tmp))
            self.assertEqual(f.call_count,3)
