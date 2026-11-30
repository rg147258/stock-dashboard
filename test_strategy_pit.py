import unittest
from pathlib import Path
from importlib.util import find_spec

class Evidence(unittest.TestCase):
 def test_page(self):
    p=Path(__file__).with_name('strategy.html'); self.assertTrue(p.exists()); self.assertIn('未驗證',p.read_text(encoding='utf8'))
 def setUp(self):
    self.days=[]
    for i in range(1,10):
        d=f'2024-01-{i:02}'; self.days.append(dict(date=d,benchmark_open=i+10,members=['A'],rows={'A':dict(open=i+10,buy_ok=True,sell_ok=True,factor=1,rules=[1,2] if i in (1,4,6) else [],features={'vr':1},known_at=d+'T18:00:00+08:00')}))
    self.data=dict(version=1,benchmark='test only',provenance='unit fixture',sessions=self.days,filters={'volume':['vr','>=',1.5]})
 def calc(self):
    self.assertIsNotNone(find_spec('strategy_pit')); from strategy_pit import evaluate
    return evaluate(self.data,'2024-01-06',1,10,30,5)
 def test_fill_split_cost_ablation(self):
    self.days[2]['rows']['A']['sell_ok']=False
    x=self.calc()['groups']; g=x['1']['train']['baseline']; self.assertEqual((g['filled'],g['purged']),(1,1)); self.assertAlmostEqual(g['net_mean'],14*(1-.0045)/(12*(1+.0015))-1); self.assertAlmostEqual(g['benchmark_mean'],14/12-1); self.assertEqual(x['2']['holdout']['all']['signals'],0); self.assertEqual(x['2']['holdout']['without:volume']['filled'],1)
 def test_blocked_entry_not_retried(self):
    self.days[1]['rows']['A']['buy_ok']=False;self.assertEqual(self.calc()['groups']['1']['train']['baseline']['missed_entry'],1)
 def test_unresolved(self):
    for day in self.days[7:]:day['rows']['A']['sell_ok']=False
    g=self.calc()['groups']['2']['holdout']['baseline']; self.assertEqual(g['unresolved'],1);self.assertIsNone(g['net_mean'])
 def test_missing_member(self):
    self.days[2]['members'].append('missing')
    with self.assertRaisesRegex(ValueError,'member'):self.calc()
 def test_future_signal(self):
    self.days[0]['rows']['A']['known_at']=self.days[1]['rows']['A']['known_at']
    with self.assertRaisesRegex(ValueError,'known_at'):self.calc()

if __name__=='__main__':unittest.main()
