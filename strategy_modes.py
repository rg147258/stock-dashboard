"""Position-level comparison; see strategy-modes.md. No orders are sent."""
import argparse,json
from pathlib import Path
from strategy_pit import OPS,evaluate,number,require,unique

def simulate(ds,rule,mode,filters,hold=60,window=5,slots=10,sector_cap=3,fee=14.25,tax=30,slip=10):
    cash=1.; peak=1.; dd=0.; pos={}; pending={}; trades=[]; stats=dict(signals=0,filled=0,duplicates=0,expired=0,capacity=0); sector_peak={}
    for i,d in enumerate(ds):
        rows=d['rows']
        def bar(c):
            r=rows[c];require(number(r['close']) and r['close']>0 and number(r['factor']) and r['factor']>0,'missing closing valuation '+c);return r
        for c,p in list(pos.items()):
            r=bar(c)
            if (p['stop_hit'] or i-p['day']>=hold) and r['sell_ok']:
                proceeds=p['units']*r['open']*r['factor']*(1-(fee+tax+slip)/10000);cash+=proceeds
                net=proceeds/p['cost']-1;bench=d['benchmark_open']/ds[p['day']]['benchmark_open']-1
                trades.append(dict(code=c,entry_day=p['day'],exit_day=i,entry=p['entry'],exit=r['open'],net=net,excess=net-bench));del pos[c]
        # Deterministic allocation; no future close is used to size a fill.
        opening=cash+sum(p['units']*p['mark'] for p in pos.values())
        for c,o in sorted(list(pending.items())):
            r=bar(c); age=i-o['day']; factor=r['factor'];px=None
            if mode=='breakout' and not o['confirmed']:
                if age<=window and r['close']*factor>o['breakout'] and r['volume_confirmed'] is True:o['confirmed']=True;continue
                if age<window:continue
            elif mode=='pullback':
                limit=o['pullback']/factor
                if r['buy_ok'] and number(r['low']) and r['low']<limit:px=min(limit,r['open'])
                elif age<window:continue
            elif r['buy_ok']:px=r['open']
            del pending[c]
            if px is None:stats['expired']+=1;continue
            cost=min(cash,opening/slots);sec=o['sector']
            if len(pos)>=slots or sum(p['sector']==sec for p in pos.values())>=sector_cap or cost<1e-9:stats['capacity']+=1;continue
            units=cost/(px*factor*(1+(fee+slip)/10000));cash-=cost;stats['filled']+=1
            pos[c]=dict(day=i,entry=px,cost=cost,units=units,sector=sec,stop=o['stop'],stop_hit=False,mark=px*factor)
        sectors={};nav=cash
        for c,p in pos.items():
            r=bar(c);p['mark']=r['close']*r['factor'];value=p['units']*p['mark'];nav+=value;sectors[p['sector']]=sectors.get(p['sector'],0)+value
            p['stop_hit'] |= p['mark']<p['stop']
        peak=max(peak,nav);dd=max(dd,1-nav/peak)
        for sec,value in sectors.items():sector_peak[sec]=max(sector_peak.get(sec,0),value/nav)
        for c in sorted(d['members']):
            r=rows[c]
            if rule not in r['rules'] or not all(OPS[op](r['features'][key],v) for key,op,v in filters.values()):continue
            stats['signals']+=1
            if c in pending or c in pos:stats['duplicates']+=1;continue
            require(all(number(r[k]) and r[k]>0 for k in ('pullback','breakout','stop')) and r['sector'],'missing signal terms')
            pending[c]=dict(day=i,confirmed=False,sector=r['sector'],**{k:r[k]*r['factor'] for k in ('pullback','breakout','stop')})
    return dict(**stats,fill_rate=stats['filled']/stats['signals'] if stats['signals'] else None,closed=len(trades),pending=len(pending),open_positions=len(pos),max_drawdown=dd,marked_net_return=nav-1,closed_mean_excess=sum(x['excess'] for x in trades)/len(trades) if trades else None,sector_peak_weight=sector_peak,trades=trades)

def compare(data,split,hold):
    evaluate(data,split,hold) # validates chronology, membership, benchmark and data contract
    cut=next(i for i,d in enumerate(data['sessions']) if d['date']==split);f=data['filters'];variants={'baseline':{},'all':f,**{'only:'+n:{n:v} for n,v in f.items()},**{'without:'+n:{k:v for k,v in f.items() if k!=n} for n in f}}
    return {phase:{str(rule):{m:{v:simulate(ds,rule,m,features,hold) for v,features in variants.items()} for m in ('open','pullback','breakout')} for rule in (1,2)} for phase,ds in [('train',data['sessions'][:cut]),('holdout',data['sessions'][cut:])]}
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('input',type=Path);a.add_argument('--split',required=True);a.add_argument('--hold',type=int,default=60);p=a.parse_args();print(json.dumps(compare(json.loads(p.input.read_bytes(),object_pairs_hook=unique),p.split,p.hold),allow_nan=False))
