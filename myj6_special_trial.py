"""Offline only: python myj6_special_trial.py 2026-12-25
Final historical results, not publication timestamps. Exploratory: fixed 5/6
was chosen after viewing this sample. Use only saved eligible candidates.
"""
import json
import sys
from datetime import date, datetime, time
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo
from myj6_special import load, top, NUM, ROWS


def trial(end, weight=4):
    days, _ = load(end)
    prior, samples = [], []
    for d, actual in days:
        path = Path(f'history/forecasts/{d}.json')
        f = json.loads(path.read_text()) if path.exists() else {}
        m = f.get('models', {}).get('myj6', {})
        if not prior or m.get('status') != 'ready':
            print('excluded', d)
            prior.append(actual)
            continue
        stamp = datetime.fromisoformat(f['created_at']).astimezone(ZoneInfo('Asia/Tokyo'))
        rank = [r['number'] for r in m['rankings'][m['selection']['strategy']]]
        if (stamp.date()!=d or stamp.time()>=time(8,50) or f['date']!=str(d)
                or len(rank)<10 or len(set(rank))!=len(rank) or not set(rank)<=set(NUM)):
            raise ValueError(path)
        avg = {n:mean(day[n] for day in prior) for n in NUM}
        hot, last = top(avg), top(prior[-1])
        suffix = sorted(range(10), key=lambda i:-mean(avg[n] for n in NUM if n%10==i))[:2]
        nearby = {n for row in ROWS for n in row if any(
            j in row and j in rank[:3] for j in (n-1,n+1))}
        flags = {'fixed':{n for n in NUM if n%10 in (5,6)},
                 'history':hot, 'adjacent':nearby, 'avoid':last,
                 'rolling':{n for n in NUM if n%10 in suffix}}
        rules = {'saved':[], **{k:[k] for k in flags},
                 'combined':['fixed','history','adjacent','avoid'],
                 'rolling_mix':['rolling','history','adjacent','avoid']}
        picked = {}
        for name, keys in rules.items():
            def score(n):
                return rank.index(n)-weight*sum((-1 if k=='avoid' else 1)
                                                for k in keys if n in flags[k])
            picked[name] = sorted(rank[3:], key=score)[:7]
        samples.append((d, picked, actual))
        prior.append(actual)
    if not samples:
        raise ValueError('No comparable days')
    print('day saved combined rolling_mix all39')
    for d,p,x in samples:
        print(d, *(round(mean(x[n] for n in p[k])) for k in ('saved','combined','rolling_mix')),
              round(mean(x.values())))
    print('rule mean positive% changed_slots better worse delta_excluding_best_day')
    for k in samples[0][1]:
        vals = [x[n] for _,p,x in samples for n in p[k]]
        delta = [sum(x[n] for n in p[k])-sum(x[n] for n in p['saved']) for _,p,x in samples]
        print(k,round(mean(vals),2),round(100*mean(v>0 for v in vals),1),
              sum(len(set(p[k])-set(p['saved'])) for _,p,x in samples),
              sum(v>0 for v in delta),sum(v<0 for v in delta),
              round((sum(delta)-max(delta))/(7*(len(delta)-1)),2) if len(delta)>1 else None)


if __name__ == '__main__':
    trial(date.fromisoformat(sys.argv[1]), int(sys.argv[2]) if len(sys.argv)>2 else 4)
