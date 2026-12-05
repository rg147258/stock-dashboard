(function (root) {
  'use strict';
  const iso = date => date.toISOString().slice(0,10);
  function period(date, unit) {
    if (unit !== 'week') return unit === 'month' ? date.slice(0,7) : date;
    const d = new Date(date); d.setUTCDate(d.getUTCDate() - (d.getUTCDay()+6)%7); return iso(d);
  }
  function series(rows, years, unit) {
    const last = new Date(rows[rows.length-1][0]);
    const d = new Date(last); d.setUTCFullYear(d.getUTCFullYear()-years);
    if (d.getUTCMonth() !== last.getUTCMonth()) d.setUTCDate(0);
    const cutoff = iso(d);
    const bars = []; let key, bar;
    for (const [date,open,high,low,close,volume] of rows) {
      if (date < cutoff) continue;
      const next = period(date,unit);
      if (next !== key) { bar={time:date,end:date,open,high,low,close,volume,days:1}; bars.push(bar); key=next; }
      else { bar.end=date; bar.high=Math.max(bar.high,high); bar.low=Math.min(bar.low,low); bar.close=close; bar.volume+=volume; bar.days++; }
    }
    // Both observed edge dates are inclusive (Dec 1 through Nov 30 spans ten calendar years).
    d.setUTCDate(d.getUTCDate()+1);
    return {bars,short:rows[0][0]>iso(d)};
  }
  function validate(rows) {
    if (!Array.isArray(rows)) throw Error('歷史檔格式錯誤');
    if (!rows.length) throw Error('尚無歷史行情');
    let previous='';
    for (const r of rows) {
      if (!Array.isArray(r) || r.length!==6) throw Error('歷史檔格式錯誤');
      const [t,o,h,l,c,v]=r;
      if (!/^\d{4}-\d{2}-\d{2}$/.test(t) || !Number.isFinite(Date.parse(t)) || iso(new Date(t))!==t || t<=previous ||
          ![o,h,l,c,v].every(Number.isFinite) || Math.max(o,c)>h || Math.min(o,c)<l || v<0) throw Error('歷史檔日期或行情異常');
      previous=t;
    }
    return rows;
  }
  // Install once, after the dashboard's classic scripts (draw/setVM/closeM).
  function init() {
    const $ = id => document.getElementById(id);
    if ($('vhistory')) return;
    const modal=$('modal'), toggle=document.createElement('button'), panel=document.createElement('section');
    toggle.id='vhistory'; toggle.type='button'; toggle.textContent='歷史 K 線';
    toggle.setAttribute('aria-controls','decade-panel'); toggle.setAttribute('aria-pressed','false'); $('vtv').before(toggle);
    panel.id='decade-panel'; panel.hidden=true; panel.setAttribute('aria-label','歷史 K 線');
    panel.innerHTML=`<div class="decade-tools"><span>顯示範圍</span><button data-years="1">1 年</button><button data-years="2">2 年</button><button data-years="5">5 年</button><button data-years="10">10 年</button>
      <span>週期</span><button data-unit="day">日</button><button data-unit="week">週</button><button data-unit="month">月</button>
      <button data-zoom="in" aria-label="放大圖表">＋</button><button data-zoom="out" aria-label="縮小圖表">－</button><button data-zoom="reset">重設視窗</button></div>
      <p id="decade-status" role="status"></p><button id="decade-retry" hidden>重新載入</button>
      <p id="decade-legend"></p><div id="decade-plot" aria-label="歷史價格及成交量"></div>
      <small id="decade-visible"></small><small>拖曳平移，滾輪或雙指縮放。週／月只彙總區間內有資料的交易日，首尾可能不是完整週／月。此圖不套用標註或畫線。資料：FinMind TaiwanStockPrice（未還原價，新臺幣／股）。</small>`;
    $('side').before(panel);
    const status=$('decade-status'), legend=$('decade-legend'), plot=$('decade-plot'), retry=$('decade-retry');
    const cache=new Map(); let active=false, code='', years=2, unit='day', token=0, rows=null, chart=null;
    const labels={day:'日',week:'週',month:'月'}, up='#ff6266', down='#30c891';
    function clear() { if (chart) {chart.remove(); chart=null;} legend.textContent=''; $('decade-visible').textContent=''; }
    let resetView=()=>{};
    function render() {
      panel.querySelectorAll('[data-years],[data-unit]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.unit===unit || +b.dataset.years===years)));
      if (!rows) return;
      clear(); const {bars,short}=series(rows,10,unit), first=bars[0], last=bars[bars.length-1];
      status.textContent=`${code}｜實際 ${first.time} 至 ${last.end}｜${bars.length} 根${labels[unit]} K · ${ChartFeed.source.get(code)||""}` + (short?`｜可用歷史不足 10 年`:'');
      chart=LightweightCharts.createChart(plot,{autoSize:true,localization:{locale:'zh-TW'},layout:{background:{color:'#111722'},textColor:'#d9e2ef'},
        grid:{vertLines:{color:'#202938'},horzLines:{color:'#202938'}},crosshair:{mode:0},rightPriceScale:{scaleMargins:{top:.08,bottom:.26}},
        timeScale:{minBarSpacing:.05,fixLeftEdge:true,fixRightEdge:true},handleScroll:true,handleScale:true});
      const cs=chart.addCandlestickSeries({upColor:up,downColor:down,borderUpColor:up,borderDownColor:down,wickUpColor:up,wickDownColor:down});
      const vs=chart.addHistogramSeries({priceScaleId:'vol',priceFormat:{type:'volume'},priceLineVisible:false,lastValueVisible:false});
      chart.priceScale('vol').applyOptions({scaleMargins:{top:.8,bottom:0}});
      cs.setData(bars.map(({time,open,high,low,close})=>({time,open,high,low,close})));
      vs.setData(bars.map(b=>({time:b.time,value:b.volume,color:b.close>=b.open?up:down})));
      const lookup=new Map(bars.map(b=>[b.time,b]));
      function show(b) { legend.textContent=`${b.time}${unit==='day'?'':` 至 ${b.end}（${b.days} 個交易日）`}　開 ${b.open}　高 ${b.high}　低 ${b.low}　收 ${b.close}　量 ${b.volume.toLocaleString('zh-TW')} 股`; }
      chart.timeScale().subscribeVisibleLogicalRangeChange(r=>{
        if(!r)return;const a=bars[Math.max(0,Math.floor(r.from))],z=bars[Math.min(bars.length-1,Math.ceil(r.to))];
        if(a&&z) $('decade-visible').textContent=`視窗：${a.time} 至 ${z.end}`;
      });
      chart.subscribeCrosshairMove(p=>show(lookup.get(p.time)||last));show(last);resetView=()=>{const cutoff=new Date(last.end);cutoff.setUTCFullYear(cutoff.getUTCFullYear()-years);const i=bars.findIndex(b=>b.end>=iso(cutoff));chart.timeScale().setVisibleLogicalRange({from:Math.max(0,i)-.5,to:bars.length-.5})};const readyChart=chart;requestAnimationFrame(()=>requestAnimationFrame(()=>{if(chart===readyChart)resetView()}));
    }
    async function load(next) {
      const request=++token; code=String(next); rows=null; clear(); retry.hidden=true; render();
      status.textContent=`${code}｜載入歷史行情中…`;
      try {
        if (!/^[A-Za-z0-9]+$/.test(code)) throw Error('代號無效');
        let pending=cache.get(code);
        if (!pending) {
          const key=code;
          pending=(async()=>{
            return ChartFeed.load(key);
          })().catch(e=>{cache.delete(key);throw e;}); cache.set(key,pending);
        }
        const result=await pending;if(request!==token) return;rows=result;render();
      } catch(e) { if(request!==token)return;clear();rows=null;status.textContent=`${code}｜${e.message}`;retry.hidden=false; }
    }
    const originalOpen=root.openM;root.openM=function(i){const fresh=modal.style.display!=='block';if(fresh){years=2;unit='day'}originalOpen(i);if(fresh&&!active)root.setVM('history')};
    const originalMode=root.setVM, originalDraw=root.draw, originalClose=root.closeM;
    root.setVM=function(m) {
      active=m==='history'; panel.hidden=!active; toggle.classList.toggle('on',active); toggle.setAttribute('aria-pressed',String(active));
      modal.classList.toggle('decade-active',active); originalMode(m);
      if(active) load(E[cur].code); else {++token;clear();rows=null;code='';}
    };
    // Both openM and step ultimately call draw. Preserve its title, side panel and annotated chart.
    root.draw=function(e) {const only=e.kind==='watch';modal.classList.toggle('only-history',only);if(only){$('mt').textContent=e.code+' '+e.name+'｜歷史行情';$('side').textContent='';root.setVM('history');return}originalDraw(e);if(active && code!==String(e.code)) load(e.code);};
    root.closeM=function() {if(active) root.setVM('k');originalClose();};
    $('close').onclick=root.closeM; toggle.onclick=()=>root.setVM('history'); retry.onclick=()=>load(code);
    panel.querySelector('.decade-tools').onclick=e=>{
      const b=e.target.closest('button');if(!b)return;
      if(b.dataset.years || b.dataset.unit){years=Number(b.dataset.years)||years;unit=b.dataset.unit||unit;render();return;}
      if(!chart)return; const scale=chart.timeScale(), r=scale.getVisibleLogicalRange();
      if(b.dataset.zoom==='reset'){resetView();return;} if(!r)return;
      const center=(r.from+r.to)/2, half=Math.max(2,(r.to-r.from)*(b.dataset.zoom==='in'?.32:.8));
      scale.setVisibleLogicalRange({from:center-half,to:center+half});
    };
  }
  const api={series,validate,init};
  if (typeof module==='object' && module.exports) module.exports=api; else root.DecadeChart=api;
})(globalThis);
