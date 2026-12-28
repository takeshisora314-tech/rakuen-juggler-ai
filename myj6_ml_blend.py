"""Offline only. Run from repository root with scikit-learn 1.8.0 and numpy:
python myj6_ml_blend.py 2026-12-25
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
        chosen = pool[np.argsort(-score[pool], kind='stable')]
        out[name] = np.r_[rank[:3], chosen]
    return out



def collect(end):
    past, dates, xs, ys, results = [], [], [], [], []
    for i in range(45):
        day=end-timedelta(days=44-i)
        today=features(day,past,dates) if i>=7 else None
        rank=saved(day) if i>=15 else None
        if rank is not None:
            pred=predict(xs,ys,today,rank)
        data=read_day(day)
        if rank is not None:
            results.append((str(day),rank,pred,data[:,0]))
        if today is not None:
            xs.append(today)
            ys.append(data[:,0])
        past.append(data)
        dates.append(day)
    return results

def compare(days):
    scores={'saved':[]}
    for day,rank,pred,y in days:
        pool=rank[3:]
        scores['saved'].append(y[pool[:7]])
        for name in ('positive','difference'):
            order=pred[name][3:].tolist()
            assert set(order)==set(pool)
            pos=np.array([order.index(n) for n in pool])
            for w in (10,20,30,40,50):
                mixed=(100-w)*np.arange(len(pool))+w*pos
                choice=pool[np.argsort(mixed,kind='stable')[:7]]
                scores.setdefault(name+str(w),[]).append(y[choice])
    mid=len(days)//2
    if not mid:
        raise ValueError('need development and evaluation days')
    def stats(v):
        a=np.asarray(v)
        return int((a>0).sum()),round(float(a.mean()),2)
    early={k:stats(v[:mid]) for k,v in scores.items()}
    best=max((k for k in early if early[k][0]>=early['saved'][0]),key=lambda k:early[k][1])
    print('Selected using first half:',best,'test starts',days[mid][0])
    for k,v in scores.items():
        print(k,early[k],stats(v[mid:]),stats(v))


if __name__=='__main__':
    compare(collect(date.fromisoformat(sys.argv[1])))
