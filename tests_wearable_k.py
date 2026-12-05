import os,json
from pathlib import Path
from threading import Thread
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright,expect
srv=ThreadingHTTPServer(('127.0.0.1',0),SimpleHTTPRequestHandler);Thread(target=srv.serve_forever,daemon=True).start()
with sync_playwright() as pw:
 b=pw.chromium.launch(channel='chrome');p=b.new_page();p.goto(os.getenv('DASH_URL',f'http://127.0.0.1:{srv.server_port}/'));p.select_option('#theme','wearables');cards=p.locator('.card.watch');expect(cards).to_have_count(16);expected=json.loads(Path('daily/wearables.json').read_bytes());
 for i in range(16):
  card=cards.nth(i);code=card.locator('.nm').inner_text().split()[0];btn=card.get_by_role('button',name='查看歷史 K 線');expect(btn).to_have_count(1,timeout=2000);card.scroll_into_view_if_needed();expect(card.locator('svg')).to_be_visible();btn.click();expect(p.locator('#decade-status')).to_contain_text(code+'｜實際');expect(p.locator('#decade-plot canvas').first).to_be_visible();
  for unit,word in [('week','週'),('month','月'),('day','日')]:
   p.locator('[data-unit='+unit+']').click();expect(p.locator('#decade-status')).to_contain_text('根'+word+' K');
  p.locator('#close').click()
 print('16 directly clickable previews and daily/weekly/monthly candles verified');b.close()
srv.shutdown()
