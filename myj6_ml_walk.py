"""Offline only. Run from repository root with scikit-learn 1.8.0 and numpy:
python myj6_ml_walk.py 2026-12-25
No live writes. Final archived records, not point-in-time ingestion timestamps.
Stable 39-machine layout only. The historical period informed feature design.
"""
import json
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from sklearn.ensemble import ExtraTreesClassifier, RandomForestRegressor

NUM = np.arange(2201, 2240)
ROW = NUM >= 2221
ADJ = (abs(NUM[:, None]-NUM)==1) & (ROW[:, None]==ROW)
SAME_ROW = (ROW[:, None]==ROW) & ~np.eye(len(NUM), dtype=bool)
SAME_END = (NUM[:, None]%10==NUM%10) & ~np.eye(len(NUM), dtype=bool)


def special(day):
    return day.day in (5, 11, 15, 22, 25, day.month)


def read_day(day):
    path = Path('history/machines')/str(day)/'myj6.json'
    rows = sorted(json.loads(path.read_text()), key=lambda r:r['number'])
    if [r['number'] for r in rows]!=list(NUM):
        raise ValueError(path)
    values = []
    for r in rows:
        v = [r[k] for k in ('difference','games','bb','rb')]
        if (r['date']!=str(day) or r['model_id']!='myj6' or
                any(type(x)!=int for x in v) or min(v[1:])<0 or sum(v[2:])>v[1]):
            raise ValueError(path)
        values.append(v)
    return np.asarray(values, dtype=float)


def saved(day):
    path = Path('history/forecasts')/(str(day)+'.json')
    if not path.exists():
        return None
    f = json.loads(path.read_text())
    m = f.get('models',{}).get('myj6',{})
    if m.get('status')!='ready':
        return None
    stamp = datetime.fromisoformat(f['created_at'])
    if stamp.tzinfo is None:
        raise ValueError(path)
    stamp = stamp.astimezone(ZoneInfo('Asia/Tokyo'))
    if (stamp.date()!=day or not time(5)<=stamp.time()<time(8,50)
            or f['date']!=str(day) or m['latest_source_date']!=str(day-timedelta(days=1))):
        raise ValueError(path)
    nums = [r['number'] for r in m['rankings'][m['selection']['strategy']]]
    if len(nums)<10 or len(set(nums))!=len(nums) or not set(nums)<=set(NUM):
        raise ValueError(path)
    return np.array(nums)-2201


def features(day, past, dates):
    assert len(past)==len(dates) and dates[-1]<day
    a = np.asarray(past)
    diff = a[:,:,0]
    d,g,b,r = a[-1].T
    cols = [NUM, NUM%10, ROW, ADJ.sum(1), d,g,b,r,
            (g<=1000)&(d<0), d>=2000, (diff[::-1]<0).cumprod(0).sum(0)]
    for span in (3,7):
        net,games,bb,rb = a[-span:].sum(0).T
        cols.extend([net,games,bb,rb,(bb+1)/(games+300),(rb+1)/(games+300),
                     (diff[-span:]>0).mean(0)])
    for mask in (ADJ,SAME_ROW,SAME_END):
        for x in (d, diff[-7:].mean(0), g):
            cols.append(mask @ x / mask.sum(1))
    for test in (special, lambda t:t.weekday()==day.weekday()):
        sub = diff[[test(t) for t in dates]]
        # Shrink small historical groups toward zero relative performance.
        relative = (sub-sub.mean(1,keepdims=True)).sum(0)/(len(sub)+4)
        cols.extend([relative, relative*int(test(day)), sub[-1] if len(sub) else np.zeros(39)])
    for value in (day.weekday(), special(day), day.day%10==5):
        cols.append(np.full(39,value))
    return np.column_stack(cols)


def predict(xs, ys, today, rank):
    x, y = np.vstack(xs), np.concatenate(ys)
    opts = dict(n_estimators=128, max_depth=5, min_samples_leaf=25,
                max_features=0.5, random_state=42, n_jobs=1)
    classifier = ExtraTreesClassifier(**opts).fit(x,y>0)
    regression = RandomForestRegressor(**opts).fit(x,y)
    scores = dict(positive=classifier.predict_proba(today)[:,1],
                  difference=regression.predict(today))
    out = {'saved':rank[:10]}
    pool = rank[3:]
    for name, score in scores.items():
        chosen = pool[np.argsort(-score[pool], kind='stable')[:7]]
        out[name] = np.r_[rank[:3], chosen]
    return out


def evaluate(end):
    past, dates, xs, ys, results, skipped = [], [], [], [], [], []
    for i in range(45):
        day = end-timedelta(days=44-i)
        today = features(day,past,dates) if i>=7 else None
        rank = saved(day) if i>=15 else None
        if rank is not None:
            picks = predict(xs,ys,today,rank)
        elif i>=15:
            skipped.append(str(day))
        # Reveal the target only after ranking. Missing forecast days still
        # contribute training examples for subsequent dates.
        data = read_day(day)
        if rank is not None:
            results.append((str(day),{k:data[v,0] for k,v in picks.items()},
                            float(data[rank[3:],0].mean())))
        if today is not None:
            xs.append(today)
            ys.append(data[:,0])
        past.append(data)
        dates.append(day)
    if not results:
        raise ValueError('No saved eligible mornings')
    print('Skipped:', skipped)
    print('Dates:',results[0][0],results[-1][0],len(results))
    print('Mean of eligible pool below top 3:',round(np.mean([r[2] for r in results]),2))
    for lo,hi in [(3,10),(0,10)]:
        for k in results[0][1]:
            v = np.stack([r[1][k][lo:hi] for r in results])
            base = np.stack([r[1]['saved'][lo:hi] for r in results])
            delta = (v-base).mean(1)
            print(lo+1,hi,k,'hits',int((v>0).sum()),v.size,'rate%',round(100*(v>0).mean(),2),
                  'mean',round(v.mean(),2),'delta',round(delta.mean(),2),
                  'better/worse',int((delta>0).sum()),int((delta<0).sum()),
                  'half deltas',[round(float(p.mean()),2) for p in np.array_split(delta,2) if len(p)])
    return results


if __name__=='__main__':
    evaluate(date.fromisoformat(sys.argv[1]))
