"""Real modal integration: uv run --with playwright python test_decade_browser.py
Requires Chrome (or set CHROME_PATH). Fixtures come from the dashboard's own daily bars.
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os, unittest
try:
    from playwright.sync_api import sync_playwright, expect
except ImportError:
    sync_playwright = None
ROOT = Path(__file__).resolve().parent

@unittest.skipUnless(sync_playwright, 'requires playwright')
class HistoryModal(unittest.TestCase):
    def test_modal(self):
        srv = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=str(ROOT)))
        Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', executable_path=os.getenv('CHROME_PATH'), headless=True)
            page = browser.new_page(viewport={'width':1400,'height':900}); errors=[]
            page.on('pageerror', lambda e: errors.append(str(e)))
            # Isolate modal network behaviour; preview fetches have their own browser test.
            page.route('**/chart-feed.js',lambda route: route.fulfill(content_type='application/javascript',body=(ROOT/'chart-feed.js').read_text(encoding='utf8')+';watchPreview=()=>{};'))
            page.goto(f'http://127.0.0.1:{srv.server_port}/index.html'); page.wait_for_selector('.card')
            page.select_option('#theme','other')  # exercise original annotated-card navigation
            if not page.locator('#vhistory').count():
                if (ROOT/'decade.css').exists(): page.add_style_tag(path=str(ROOT/'decade.css'))
                page.add_script_tag(path=str(ROOT/'decade.js'))
                page.evaluate('window.DecadeChart.init?.()')
            self.assertEqual(page.locator('#vhistory').count(),1,'missing historical mode control')
            calls=[]; failure=[None]
            codes=page.evaluate('list.slice(0,4).map(i=>E[i].code)'); self.assertEqual(len(set(codes)),4)
            data=page.evaluate('Object.fromEntries(list.slice(0,4).map(i=>{const code=E[i].code,d=P[code];return [code,d.x.map((date,k)=>[date,d.o[k],d.h[k],d.l[k],d.c[k],d.v[k]])]}))')
            def history(route):
                code=route.request.url.split('/')[-1].split('.')[0]; calls.append(code)
                if failure[0]=='network': return route.abort()
                if failure[0]=='missing': return route.fulfill(status=404,body='')
                route.fulfill(json=data[code])
            page.route('**/history/data/*.json', history)
            page.locator('.card').first.click();expect(page.locator('#decade-legend')).to_contain_text('收');page.click('#vk')
            page.evaluate('drAdd({t:"h",p:E[cur].close})'); saved=page.evaluate('localStorage.getItem(drKey(E[cur].code))')
            original=page.evaluate_handle('LWc'); page.click('#vhistory')
            status=page.locator('#decade-status'); legend=page.locator('#decade-legend')
            expect(status).to_contain_text(data[codes[0]][0][0]);expect(status).to_contain_text('不足'); expect(legend).to_contain_text('開');expect(legend).to_contain_text('量')
            self.assertTrue(page.evaluate('(o)=>LWc===o',original));expect(page.locator('#drbar')).to_be_hidden()
            page.click('[data-unit=month]');expect(legend).to_contain_text('交易日');page.click('[data-years="1"]');page.click('[data-unit=day]');
            visible=page.locator('#decade-visible'); expect(visible).to_contain_text(data[codes[0]][-1][0]); full_range=visible.inner_text()
            page.click('[data-zoom=in]'); expect(visible).not_to_have_text(full_range); zoomed=visible.inner_text()
            rect=page.locator('#decade-plot').bounding_box(); x,y=rect['x']+rect['width']*.4,rect['y']+rect['height']*.35
            latest=legend.inner_text(); page.mouse.move(x,y); expect(legend).not_to_have_text(latest)
            page.mouse.down();page.mouse.move(x+120,y,steps=8);page.mouse.up();expect(visible).not_to_have_text(zoomed)
            page.click('[data-zoom=reset]');expect(visible).to_have_text(full_range)
            self.assertEqual(calls,[codes[0]]);page.click('#next');expect(status).to_contain_text(codes[1]);expect(legend).to_contain_text('收');self.assertEqual(calls,codes[:2]);
            failure[0]='missing';page.click('#next');expect(status).to_contain_text('歷史檔');expect(legend).to_have_text('');failure[0]='network';page.click('#decade-retry');expect(status).to_contain_text('網路');failure[0]=None;page.click('#decade-retry');expect(legend).to_contain_text('收');
            page.click('#prev');page.click('#prev');expect(status).to_contain_text(codes[0]);page.click('#vk');expect(page.locator('#big')).to_be_visible();expect(page.locator('#drbar')).to_be_visible();self.assertEqual(page.evaluate('localStorage.getItem(drKey(E[cur].code))'),saved)
            page.click('#vhistory');page.keyboard.press('Escape');expect(page.locator('#modal')).to_be_hidden();page.locator('.card').nth(3).click();expect(page.locator('#decade-panel')).to_be_visible();expect(legend).to_contain_text('收');self.assertIn(codes[3],calls)
            page.route('https://s3.tradingview.com/tv.js',lambda r:r.fulfill(content_type='text/javascript',body='window.TradingView={widget:function(opts){window.widgetSymbol=opts.symbol}}'))
            page.click('#vtv');expect(page.locator('#tv')).to_be_visible();page.wait_for_function('window.widgetSymbol?.endsWith(E[cur].code)');page.click('#vk')
            page.unroute('**/history/data/*.json');page.click('#close')
            for code in ['2330','7704']:
                import json
                bars=json.loads((ROOT/'history'/'data'/f'{code}.json').read_text(encoding='utf-8'))
                page.evaluate('(c)=>openM(E.findIndex(e=>e.code===c))',code);page.click('#vhistory');page.click('[data-years="10"]');page.click('[data-unit=week]');expect(status).to_contain_text(bars[0][0]);expect(status).to_contain_text(bars[-1][0]);expect(legend).to_contain_text('股');page.click('#close');print(code,bars[0][0],bars[-1][0],len(bars))
            self.assertEqual(errors,[]);print('Verified ticker navigation:',codes)
            browser.close()

if __name__=='__main__': unittest.main()
