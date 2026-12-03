// 以已保存的實測報告及例外狀態驗證頁面，不依賴外部套件。
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const script = fs.readFileSync(path.join(__dirname,'index.html'),'utf8').match(/<script>([\s\S]*?)<\/script>/)[1];
const data = JSON.parse(fs.readFileSync(path.join(__dirname,'sample','latest.json'),'utf8'));
async function view(report,query='') {
  const nodes = {}; const element=()=>({rows:[],append(li){this.rows.push(li.textContent)},textContent:''});
  const document={getElementById:k=>nodes[k]??=element(),createElement:element};
  await vm.runInNewContext(script,{document,location:{search:query},URLSearchParams,Intl,Date,
    fetch:async()=>({ok:!!report,json:async()=>report})});
  return nodes;
}
(async()=>{
 const live=await view(data,'?sample=1'); assert.match(live.status.textContent,/實測存檔/);
 assert.ok(live.status.textContent.includes(data.date)); assert.match(live.counts.textContent,/可判讀/);
 assert.equal(live.prices.rows.length,Object.keys(data.universe).length);
 const priced=await view({...data,closes:Object.fromEntries(Object.keys(data.missing).map(s=>[s,12.5]))});
 assert.equal(priced.prices.rows.filter(t=>t.includes('12.5 元｜無法判讀')).length,Object.keys(data.missing).length);
 const down=await view(null); assert.match(down.status.textContent,/讀取失敗/);
 const single={version:1,date:'2026-11-30',universe:{a:'甲'},checked:{},missing:{a:'缺漏'},status:'無法判讀'};
 assert.match((await view(single)).message.textContent,/不能解讀為沒有訊號/);
 assert.match((await view({...single,status:'完整',checked:{a:{variant:null}},missing:{}})).message.textContent,/全名單均已判讀/);
 console.log('頁面：實測存檔、來源中斷、無法判讀、完整無訊號均已驗證');
})().catch(e=>{console.error(e);process.exitCode=1});
