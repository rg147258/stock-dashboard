import unittest
from strategy_modes import simulate
class Modes(unittest.TestCase):
 def test_fill_exit_and_duplicate(self):
  template=dict(buy_ok=True,sell_ok=True,open=100,close=101,low=96,factor=1,sector='電子',pullback=98,breakout=100,stop=95,volume_confirmed=True,rules=[],features={}); ds=[]
  for i in range(7):
   r=dict(template,rules=[2] if i in (0,1) else [],close=90 if i==3 else 101,open=82 if i==5 else 100,sell_ok=i!=4);ds.append(dict(rows={'A':r},members=['A'],benchmark_open=100))
  for mode,entry in [('open',100),('pullback',98),('breakout',100)]:
   out=simulate(ds,2,mode,{},hold=6,window=3,slots=2,sector_cap=1);self.assertEqual(out['closed'],1);self.assertEqual(out['duplicates'],1);self.assertEqual(out['trades'][0]['entry'],entry);self.assertEqual(out['trades'][0]['exit'],82);self.assertEqual(out['trades'][0]['entry_day'],2 if mode=='breakout' else 1);self.assertGreater(out['max_drawdown'],0)
