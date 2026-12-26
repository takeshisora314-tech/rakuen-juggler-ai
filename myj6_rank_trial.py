"""Offline only: python myj6_rank_trial.py 2026-12-25
Final archives, not historical fetch times. Never write predictions.
Use the first 12 comparable days to pick a variant, then report the rest.
"""
import json
import sys
from datetime import date, datetime, timedelta, time
from pathlib import Path
from statistics import mean, median
from zoneinfo import ZoneInfo


def summarize(days, key):
    values = [v for d in days for v in d[key]]
    delta = [mean(d[key])-mean(d['base']) for d in days]
    return dict(count=len(values), positive=sum(v>0 for v in values),
                avg=round(mean(values),2), gain=round(mean(delta),2),
                median_gain=round(median(delta),2), better=sum(x>0 for x in delta),
                worse=sum(x<0 for x in delta), ties=sum(x==0 for x in delta),
                excluding_best=round(mean(sorted(delta)[:-1]),2))


def evaluate(end, root=Path('history')):
    numbers = list(range(2201,2240))
    history, scores, skipped = [], [], []
    weights = [0.0]*9
    for i in range(45):
        day = end - timedelta(days=44-i)
        data = json.loads((root/'machines'/str(day)/'myj6.json').read_text())
        rows = {r['number']:r for r in data}
        if len(data)!=39 or sorted(rows)!=numbers or any(
            r['date']!=str(day) or r['model_id']!='myj6' or
            any(type(r[k]) is not int for k in ('games','bb','rb','difference')) or
            min(r['games'],r['bb'],r['rb'])<0 or r['bb']+r['rb']>r['games']
            for r in data):
            raise ValueError(f'Bad archive {day}')
        if i<7:
            history.append(rows)
            continue

        def features(n):
            last = history[-1][n]
            week = [h[n] for h in history[-7:]]
            g = sum(r['games'] for r in week)
            diff = last['difference']
            return [diff/2000, last['games']/8000,
                    sum(r['difference'] for r in week[-3:])/6000,
                    sum(r['difference'] for r in week)/10000, g/56000,
                    (sum(r['bb'] for r in week)*270-g)/(g+6000),
                    (sum(r['rb'] for r in week)*320-g)/(g+6000),
                    int(last['games']<=1000 and diff<0), int(diff>=2000)]

        x = {n:features(n) for n in numbers}
        center = list(map(mean,zip(*x.values())))
        x = {n:[max(-2,min(2,v-c)) for v,c in zip(row,center)] for n,row in x.items()}
        pred = {n:sum(a*b for a,b in zip(weights,x[n])) for n in numbers}
        y = {n:rows[n]['difference'] for n in numbers}
        path = root/'forecasts'/f'{day}.json'
        if i>=15:
            f = json.loads(path.read_text()) if path.exists() else {}
            m = f.get('models',{}).get('myj6',{})
            if m.get('status')!='ready':
                skipped.append(str(day))
            else:
                stamp = datetime.fromisoformat(f['created_at']).astimezone(ZoneInfo('Asia/Tokyo'))
                if stamp.date()!=day or stamp.time()>time(8,50) or f['date']!=str(day):
                    raise ValueError(f'Check forecast time {day}')
                rank = [r['number'] for r in m['rankings'][m['selection']['strategy']]]
                if len(set(rank))!=len(rank) or len(rank)<10 or not set(rank)<=set(numbers):
                    raise ValueError(f'Bad ranks {day}')
                pool = rank[3:]
                order = sorted(pool,key=lambda n:-pred[n])
                def blend(fraction):
                    return sorted(pool,key=lambda n:(1-fraction)*pool.index(n)+fraction*order.index(n))[:7]
                picks = dict(base=pool[:7], light=blend(.2), medium=blend(.4))
                scores.append(dict(day=str(day), **{k:[y[n] for n in ids] for k,ids in picks.items()}))
        # Fit relative return only AFTER scoring this day. Clip unusually large residuals.
        mu = mean(y.values())
        error = {n:max(-2,min(2,(y[n]-mu)/1500-pred[n])) for n in numbers}
        for j,w in enumerate(weights):
            weights[j] = .98*w+.25*mean(error[n]*x[n][j] for n in numbers)
        history.append(rows)

    if len(scores)<14:
        raise ValueError('Insufficient paired dates')
    train, test = scores[:12], scores[12:]
    first = {k:summarize(train,k) for k in ('base','light','medium')}
    choice = max(('light','medium'), key=lambda k:first[k]['avg'])
    return dict(excluded=skipped,first=first,choice=choice,
                later_dates=[d['day'] for d in test],
                later={k:summarize(test,k) for k in ('base',choice)})


if __name__=='__main__':
    print(json.dumps(evaluate(date.fromisoformat(sys.argv[1])), indent=2))
