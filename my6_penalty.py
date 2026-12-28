"""Offline only. Apply the existing 10-point penalty to all ranks, including the top three."""
from datetime import timedelta
from statistics import mean
from math import isfinite


def rerank(rows, prior, ai=False):
    numbers = [r['number'] for r in rows]
    if len(numbers)<3 or len(numbers)!=len(set(numbers)) or not set(numbers)<=set(prior):
        return None
    field = 'probability' if ai else 'score'
    if any(not isfinite(r[field]) or type(prior[r['number']]) is not int for r in rows):
        return None
    scale = 100 if ai else 1
    points = {r['number']:round(scale*r[field]-(10 if prior[r['number']]>=2000 else 0),6)
              for r in rows}
    # Stable sort preserves original tie order. Never change the fitted probability.
    return numbers[:3], sorted(numbers,key=lambda n:-points[n])[:3]


def add(log, day, rows, prior, truth, ai=False):
    pair = rerank(rows,prior,ai)
    if pair and all(n in truth for group in pair for n in group):
        log[day] = (pair, truth, [n for n in pair[0] if prior[n]>=2000])


def summarize(log, days):
    days = sorted(days)
    if not days:
        return {'days':0}
    result = dict(days=len(days),first=str(days[0]),last=str(days[-1]))
    for i,key in enumerate(('base','penalty')):
        vals = [log[d][1][n] for d in days for n in log[d][0][i]]
        result[key] = dict(count=len(vals),hits=sum(x>0 for x in vals),mean=round(mean(vals),1))
    result['exposed_days'] = sum(bool(log[d][2]) for d in days)
    result['exposed_picks'] = sum(len(log[d][2]) for d in days)
    swaps = []
    for day in days:
        (a,b),truth = log[day][:2]
        removed = [n for n in a if n not in b]
        added = [n for n in b if n not in a]
        if removed:
            swaps.append(dict(date=str(day),removed=removed,added=added,
                              delta=sum(truth[n] for n in added)-sum(truth[n] for n in removed)))
    result.update(changed=len(swaps),swaps=sum(len(s['removed']) for s in swaps),
                  improved=sum(s['delta']>0 for s in swaps),worse=sum(s['delta']<0 for s in swaps),
                  delta=round(sum(s['delta'] for s in swaps)/(3*len(days)),1),
                  changes=swaps)
    return result


def report(normal,ai,target):
    same=set(normal)&set(ai)
    recent={d for d in same if target-timedelta(days=21)<=d<target}
    return dict(normal_all=summarize(normal,normal),normal=summarize(normal,same),
                combined=summarize(ai,same),recent_normal=summarize(normal,recent),
                recent_combined=summarize(ai,recent))
