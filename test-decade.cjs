const {test}=require('node:test'), assert=require('node:assert/strict'), fs=require('node:fs');
const H=fs.existsSync(__dirname+'/decade.js') ? require('./decade.js') : {};
const rows=[['2024-12-30',10,15,8,11,5],['2024-12-31',11,20,9,19,0],['2025-01-02',18,22,15,16,9],['2025-01-06',16,18,7,8,6]];
test('weekly candles group Monday–Sunday across year boundary; report observed dates',()=>{
 assert.equal(typeof H.series,'function'); const {bars,short}=H.series(rows,10,'week'); assert.equal(short,true);
 assert.deepEqual(bars.map(b=>[b.time,b.end,b.open,b.high,b.low,b.close,b.volume,b.days]),[['2024-12-30','2025-01-02',10,22,8,16,14,3],['2025-01-06','2025-01-06',16,18,7,8,6,1]]);
});
test('clip before aggregation; clamp leap-day anniversary; do not invent sessions',()=>{
 const ds=['2014-02-27','2019-02-27','2019-03-01','2023-02-27','2023-02-28','2024-02-29'].map(d=>[d,5,5,5,5,2]);
 for (const [n,start] of [[1,'2023-02-28'],[5,'2019-03-01'],[10,'2019-02-27']]) {
  const r=H.series(ds,n,'month'); assert.equal(r.bars[0].time,start); assert.equal(r.short,false);
 }
 assert.equal(H.series(ds,1,'day').bars.length,2);
});
test('reject corrupt, unordered and duplicate rows rather than display misleading OHLCV',()=>{
 assert.equal(typeof H.validate,'function'); assert.equal(H.validate(rows),rows);
 for(const invalid of [[],{},[rows[0],rows[0]],rows.slice().reverse(),[['2025-02-30',1,2,1,2,0]],[['2025-01-01',2,1,1,1,0]],[['2025-01-01',1,2,1,2,null]]]) assert.throws(()=>H.validate(invalid));
});
test('a complete inclusive ten-year window is not flagged as short',()=>{
 const pair=['2016-12-01','2026-11-30'].map(d=>[d,1,1,1,1,1]);assert.equal(H.series(pair,10,'day').short,false);
});
