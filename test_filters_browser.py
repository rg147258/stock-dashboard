from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from threading import Thread
import json,os
from playwright.sync_api import sync_playwright,expect
srv=ThreadingHTTPServer(('127.0.0.1',0),SimpleHTTPRequestHandler);Thread(target=srv.serve_forever,daemon=True).start();base=os.getenv('DASH_URL',f'http://127.0.0.1:{srv.server_port}/')
with sync_playwright() as pw:
 b=pw.chromium.launch(channel='chrome');p=b.new_page();p.goto(base);expect(p.locator('#industry')).to_be_visible(timeout=4000);expect(p.locator('.card')).to_have_count(124);p.select_option('#theme','wearables');expect(p.locator('.card')).to_have_count(22);expect(p.locator('.wearable-analysis b')).to_have_count(22,timeout=45000);expect(p.locator('.wearable-analysis[data-code="2317"]')).to_contain_text('報酬風險比');actual=set(p.locator('.card .nm').all_text_contents());a=json.loads(Path('daily/wearables.json').read_bytes());assert actual=={x['code']+' '+x['name'] for x in a};ind=next(x['industry'] for x in a if x['code']=='3008');p.select_option('#industry',ind);expect(p.locator('.card')).to_have_count(sum(x['industry']==ind for x in a));p.locator('#resetCategories').click();expect(p.locator('.card')).to_have_count(124);print('124 unique stocks, 22 theme members, intersection and reset verified',base);b.close()
srv.shutdown()
