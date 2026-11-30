const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(__dirname+'/index.html','utf8');
const data=html.slice(html.indexOf('const E=['),html.indexOf('\n',html.indexOf('const E=[')));
const defs=html.match(/const TABS=.*?;\s*const W3=.*?;/s)[0];
const sandbox=vm.createContext({assert,console});
vm.runInContext(data+'\n'+defs,sandbox);
if(fs.existsSync(__dirname+'/cards.js')) vm.runInContext(fs.readFileSync(__dirname+'/cards.js','utf8'),sandbox);
vm.runInContext(`assert.equal(typeof StockCards,'object','unique-stock view model is missing');
const snapshot=JSON.stringify(E);for(const [id,,matches] of TABS)for(const wave of [false,true])for(const sort of ['dist','bias','biasA','vr','score','conf','confA']){
 const groups=StockCards.groups(id,wave,sort);const eligible=E.map((e,i)=>matches(e)&&(!wave||W3(e))?i:-1).filter(i=>i>=0);
 assert.equal(new Set(groups.map(g=>g.code)).size,groups.length);assert.equal(groups.length,new Set(eligible.map(i=>E[i].code)).size);
 assert.deepEqual(groups.flatMap(g=>g.ids).sort((a,b)=>a-b),eligible);
 const sortVal=e=>({dist:e.kind==='pot'?e.dist:null,bias:-e.bias,biasA:e.bias,vr:-e.lvr.vr,score:e.score==null?null:-e.score,conf:-e.lvr.conf,confA:e.lvr.conf})[sort]??Infinity;
 let prev=-Infinity;for(const g of groups){const val=sortVal(E[g.ids[0]]);assert.ok(val>=prev);prev=val;assert.equal(val,Math.min(...g.ids.map(i=>sortVal(E[i]))));}}
assert.equal(StockCards.groups('all',false,'dist').length,108);assert.equal(JSON.stringify(E),snapshot);console.log('108 檔、116 筆、全部分頁 × 波浪 × 排序通過');`,sandbox);
