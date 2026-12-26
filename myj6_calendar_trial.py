"""Offline only: python myj6_calendar_trial.py 2026-12-25
Retrospective split, using final results. No changes to live rankings.
"""
import json
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo


def collect(end):
    history = []
    for i in range(33):
        d = end - timedelta(days=32-i)
        raw = json.loads(Path(f'history/machines/{d}/myj6.json').read_text())
        rows = {r['number']: r['difference'] for r in raw}
        if (len(raw) != 39 or sorted(rows) != list(range(2201,2240))
                or any(r['date'] != str(d) or r['model_id'] != 'myj6' for r in raw)):
            raise ValueError(d)
        prev = history[-3:]
        history.append(rows)
        if i < 3:
            continue
        path = Path(f'history/forecasts/{d}.json')
        f = json.loads(path.read_text()) if path.exists() else {}
        m = f.get('models', {}).get('myj6', {})
        if m.get('status') != 'ready':
            print('excluded', d)
            continue
        stamp = datetime.fromisoformat(f['created_at']).astimezone(ZoneInfo('Asia/Tokyo'))
        if stamp.date()!=d or stamp.time()>time(8,50) or f['date']!=str(d):
            raise ValueError(path)
        rank = [r['number'] for r in m['rankings'][m['selection']['strategy']]]
        if len(rank)<10 or len(set(rank))!=len(rank) or not set(rank)<=set(rows):
            raise ValueError(path)
        high = {n for n in rank if prev[-1][n]>=2000}
        loss = {n for n in rank if all(h[n]<0 for h in prev)}
        variants = {'saved':rank[3:10]}
        for name, p, b in [('avoid',1,0), ('prefer',0,1), ('both',1,1)]:
            variants[name] = sorted(rank[3:], key=lambda n:p*(n in high)-b*(n in loss))[:7]
        special = d.day in (5,15,25,11,22,d.month)
        yield d, special, {k:[rows[n] for n in v] for k,v in variants.items()}, mean(rows.values())


def stats(days, policy):
    vals = [x for _,s,v,_ in days for x in v[policy[s]]]
    return round(mean(vals),2), round(100*mean(x>0 for x in vals),1)


def compare(days):
    mid = len(days)//2
    train, test = days[:mid], days[mid:]
    if not train:
        raise ValueError('Need at least two forecasts')
    print('test starts', test[0][0])
    names = list(train[0][2])
    def choose(sample):
        return max(names, key=lambda k:sum(sum(v[k]) for _,_,v,_ in sample))
    split = {}
    for flag in [True,False]:
        early, late = [[r for r in part if r[1]==flag] for part in (train,test)]
        split[flag] = choose(early) if early else 'saved'
        print('special',flag,len(early),len(late),split[flag])
        for part in [early,late]:
            if part:
                print('all39',round(mean(r[3] for r in part),2),
                      {k:stats(part,{flag:k}) for k in names})
    policies = [dict.fromkeys(split,'saved'),dict.fromkeys(split,choose(train)),split,
                {True:split[True],False:'saved'}, {True:'saved',False:split[False]}]
    for policy in policies:
        delta = [sum(v[policy[s]])-sum(v['saved']) for _,s,v,_ in test]
        print(policy,stats(test,policy), 'better/worse',sum(x>0 for x in delta),sum(x<0 for x in delta))


if __name__ == '__main__':
    compare(list(collect(date.fromisoformat(sys.argv[1]))))
