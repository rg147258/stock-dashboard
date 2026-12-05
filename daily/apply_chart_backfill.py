"""Merge verified historical additions into live chart files without rolling back newer bars.
Run with the target chart-history-data worktree path. Never changes a previously published price.
"""
import argparse,json
from datetime import date
from pathlib import Path

def read(p): return json.loads(p.read_bytes())
def save(p,v):
 t=p.with_suffix('.tmp');t.write_bytes((json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n').encode());t.replace(p)
def merge(old,seed,start):
 dates={r[0] for r in old};assert len(dates)==len(old)
 add=[r for r in seed if start<=r[0]<=old[-1][0] and r[0] not in dates]; combined=sorted(old+add);assert len(combined)==len({r[0] for r in combined});return combined,len(add)
def apply(src,out):
 m=read(out/'manifest.json'); sm=read(src/'manifest.json'); all_days=set(); seen={}; total=0
 assert set(m['stocks'])==set(sm['stocks'])
 for c,meta in m['stocks'].items():
  p=Path('data')/(c+'.json');old=read(out/p);arr,n=merge(old,read(src/p),m['start']);total+=n;seen[c]={r[0] for r in arr};all_days.update(seen[c]);assert arr[-1][0]==meta['last'];meta.update(first=arr[0][0],count=len(arr));meta['omitted']={d:v for d,v in meta.get('omitted',{}).items() if d not in seen[c]};
  if n: save(out/p,arr)
 for c,meta in m['stocks'].items():meta['missingWithinCoverage']=sorted(x for x in all_days-seen[c] if meta['first']<x<meta['last'])
 save(out/'manifest.json',m);print('Added verified bars to live data:',total,'stocks audited:',len(seen))
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('out',type=Path);a=p.parse_args();apply(Path(__file__).resolve().parents[1]/'history',a.out)
