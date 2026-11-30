from pathlib import Path
import unittest
class Sources(unittest.TestCase):
 def test_chart_uses_current_scenario_only(self):
  s=Path(__file__).with_name('index.html').read_text(encoding='utf8').split('function drawK(e)',1)[1].split('const _s=',1)[0]
  for legacy in ('e.zones','e.lvside','o.raw??o.adj'): self.assertFalse(legacy in s,legacy)
