import unittest
try: import backfill as b
except ImportError: b=None
class Verification(unittest.TestCase):
 def test_positive_exact_raw_units_only(self):
    self.assertIsNotNone(b, 'missing backfill validator')
    ref=[99,24,23,23.5,15001]
    self.assertEqual(b.match([23,24,23,23.5,15.001],ref,1000), [23,24,23,23.5,15001])
    for r in ([22,24,23,23.5,15.001],[23,24,23,23.5,0],[23,24,23,23.5,15],[23,25,23,23.5,15.001]):
        self.assertIsNone(b.match(r,ref,1000))
 def test_unreliable_open_only_accepted_on_confirmed_single_price_day(self):
    self.assertIsNotNone(b)
    self.assertFalse(b.open_ok([21,22,20,21,500],False))
    self.assertTrue(b.open_ok([21,21,21,21,500],False))

 def test_refresh_keeps_verified_bars_only_inside_window(self):
    import refresh
    self.assertTrue(hasattr(refresh,'retain_verified'))
    a=['2020-01-02',8,10,8,9,1200]; correction=[a[0],9,10,8,9,1200]; later=['2020-01-03',10,10,10,10,200]
    self.assertEqual(refresh.retain_verified([correction,later],{'2019-01-01':{'bar':['2019-01-01',3,3,3,3,1]},a[0]:{'bar':a}},'2020-01-01','2020-01-03'),[a,later])

 def test_vendor_rounded_lots_cannot_supply_exact_shares(self):
    self.assertTrue(hasattr(b,'dj_bar'))
    market=[None,24.1,23.9,None,15025,0,9];ref=[23.91,24.1,23.9,24.,15025]; feed=[24.1,24.1,23.9,24.,15]
    self.assertEqual(b.dj_bar(feed,ref,market),[24.1,24.1,23.9,24.,15025])
    self.assertIsNone(b.dj_bar(feed,ref,[None,24.1,23.9,None,15024,0,9]))
    self.assertIsNone(b.dj_bar([24.1,24.1,23.9,24,0],ref,market))
    self.assertIsNone(b.dj_bar([22.,22.,21.,21.5,15],ref,market))

 def test_positive_official_oddlot_not_zero_vendor_lots(self):
    ref=[23.78,23.7,23.7,23.7,433]; off=[None,23.7,23.7,None,433,0,1]; quote=[23.7,23.7,23.7,23.7,0.0]
    self.assertEqual(b.dj_bar(quote,ref,off),[23.7,23.7,23.7,23.7,433]);self.assertIsNone(b.dj_bar(quote,ref[:-1]+[0],off))

 def test_official_two_execution_evidence_validates_reported_first(self):
    self.assertTrue(hasattr(b,'constrained_first'))
    off=[None,11,10,None,500,0,2]; ref=[9,11,10,11,500]
    self.assertEqual(b.constrained_first([10,10,11,11,1],ref,off),[10,11,10,11,500])
    self.assertIsNone(b.constrained_first([11,11,10,11,1],ref,off))
    self.assertIsNone(b.constrained_first([10,10,11,11,1],ref,off[:-1]+[3]))

 def test_yahoo_identity_and_quote_not_adjusted_close(self):
    j={'chart':{'error':None,'result':[{'meta':{'symbol':'4980.TWO','currency':'TWD','instrumentType':'EQUITY','exchangeTimezoneName':'Asia/Taipei'},'timestamp':[1483405200],'indicators':{'quote':[{'open':[24],'high':[25],'low':[23],'close':[24.5],'volume':[1001]}],'adjclose':[{'adjclose':[17]}]}}]}}
    self.assertEqual(b.decode('yahoo','4980',j,{'market':'興櫃'}),{'2017-01-03':[24,25,23,24.5,1001]})
    with self.assertRaises(ValueError): b.decode('yahoo','1234',j,{'market':'興櫃'})

 def test_published_audit_is_complete_and_every_added_bar_is_traceable(self):
    m,rows,days=b.load();out=b.HOME/'audit';stats=b.read(out/'stocks.json');g=b.read(out/'unresolved.json');a=b.read(out/'additions.json');q=b.read(out/'queries.json')
    self.assertEqual(set(m['stocks']),{s['code'] for s in stats});self.assertEqual(len(stats),len(a));self.assertEqual(set(g),set(a))
    # The audit is a dated snapshot; refresh can publish a newer rolling window.
    same_snapshot=m['asOf']==m['backfillAudit']['asOf']
    for s in stats:
        c=s['code'];self.assertEqual(s['candidates'],s['precoverage']+s['internalGaps']+s['tailGaps']);self.assertEqual(s['added'],len(a[c]));self.assertEqual(s['candidates'],len(a[c])+len(g[c]));self.assertEqual(s['noTrade'],sum(x=='no_trade' for x in g[c].values()));self.assertEqual(s['queries'],sum(z['code']==c for z in q))
        if same_snapshot:self.assertEqual(days-set(rows[c]),set(g[c]))
        for d,item in a[c].items():
            bar=item['bar'];self.assertEqual(bar[0],d);self.assertGreater(bar[5],0);self.assertIs(type(bar[5]),int);self.assertEqual(item['finmind'][1:],bar[2:]);self.assertTrue(item['localOverlap']);self.assertTrue(item['recentOverlap']);self.assertNotIn(d,item['localOverlap'])
            for i in item['queryIds']:
                self.assertEqual(q[i]['code'],c);self.assertNotIn('error',q[i]);self.assertRegex(q[i]['sha256'],'^[0-9a-f]{64}$')
            if same_snapshot:self.assertEqual(rows[c][d],bar[1:])
