import os,re
from pathlib import Path
from threading import Thread
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright,expect
srv=ThreadingHTTPServer(('127.0.0.1',0),SimpleHTTPRequestHandler);Thread(target=srv.serve_forever,daemon=True).start()
with sync_playwright() as pw:
 b=pw.chromium.launch(channel='chrome');p=b.new_page();p.goto(os.getenv('DASH_URL',f'http://127.0.0.1:{srv.server_port}/'));p.select_option('#theme','wearables');
 for code in ('2317','3008'):
  p.locator('.card').filter(has=p.locator('.nm',has_text=code)).first.click();v=p.locator('#decade-visible');expect(v).to_contain_text('視窗：',timeout=12000);expect(p.locator('[data-years="2"]')).to_have_attribute('aria-pressed','true');p.wait_for_timeout(650);first=v.inner_text(); dates=re.findall(r'\d{4}-\d\d-\d\d',first);from datetime import date;assert 722<=(date.fromisoformat(dates[1])-date.fromisoformat(dates[0])).days<=735,dates
  rect=p.locator('#decade-plot').bounding_box();x=rect['x']+rect['width']*.25;y=rect['y']+rect['height']*.5;p.mouse.move(x,y);p.mouse.down();p.mouse.move(x+rect['width']*.45,y,steps=15);p.mouse.up();expect(v).not_to_have_text(first);assert re.findall(r'\d{4}-\d\d-\d\d',v.inner_text())[0]<dates[0];print(code,first,'=>',v.inner_text());p.locator('#close').click()
 b.close()
srv.shutdown()
