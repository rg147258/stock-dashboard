from pathlib import Path
import unittest
class Navigation(unittest.TestCase):
    def test_history_links(self):
        s=Path(__file__).with_name('index.html').read_text(encoding='utf8').split('<body>',1)[1].split('const E=',1)[0]
        for href in ('strategy.html','daily/index.html'): self.assertTrue('href="'+href+'"' in s,href)
