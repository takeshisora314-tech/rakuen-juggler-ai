"""My VI next-day results conditional on short losing sessions. Research only."""
from datetime import timedelta
from statistics import mean, median
from random import Random
from collections import defaultdict
from collect_sources import layout_on
from forecast_engine import valid_record, record_index

DAY = timedelta(days=1)


BANDS = {'low': (1,1000), 'mid': (1001,2000), 'high': (2001,3000)}


def selected(row,band=BANDS['low']):
    return band[0] <= row['games'] <= band[1] and row['difference'] < 0


def layout(config,day):
    return next((set(m['numbers']) for m in layout_on(config,str(day))
                 if m['model_id']=='myj6'),set())


def stats(values):
    if not values:
        return dict(count=0)
    return dict(count=len(values),hits=sum(v>0 for v in values),
                mean=round(mean(values),1),median=median(values))


def aggregate(days):
    active = [d for d in days if d['low']]
    out = dict(complete_days=len(days),matched_days=len(active))
    if not active:
        return out
    out.update(first=active[0]['day'],last=active[-1]['day'])
    out['low'] = stats([v for d in active for v in d['low']])
    out['others'] = stats([v for d in active for v in d['others']])
    out['unique'] = len({n for d in active for n in d['numbers']})
    # Weight the controls by the number of exposed machines on each day.
    matched = [d for d in active if d['others']]
    if matched:
        weights = [len(d['low']) for d in matched]
        out['comparison_count'] = sum(weights)
        out['other_mean'] = round(sum(w*mean(d['others']) for w,d in zip(weights,matched))/sum(weights),1)
        out['other_rate'] = round(100*sum(w*mean(v>0 for v in d['others']) for w,d in zip(weights,matched))/sum(weights),1)
        clusters = [(sum(d['low'])-len(d['low'])*mean(d['others']),len(d['low'])) for d in matched]
        def lift(sample):
            return sum(x for x,n in sample)/sum(n for x,n in sample)
        out['lift'] = round(lift(clusters),1)
        if len(clusters)>=2:
            rng=Random(1228)
            draws=sorted(lift(rng.choices(clusters,k=len(clusters))) for _ in range(3000))
            out['interval']=[round(draws[i],1) for i in (75,2924)]
    swaps=[d for d in active if d['swap']]
    out['swaps']=len(swaps)
    if swaps:
        out['third']=stats([d['swap'][0] for d in swaps])
        out['candidate']=stats([d['swap'][1] for d in swaps])
        out['top3_delta']=round(mean(d['swap'][1]-d['swap'][0] for d in swaps)/3,1)
    return out


def run(cfg,records,target,normal_by_day,band=BANDS['low']):
    idx=record_index([r for r in records if r['model_id']=='myj6'
                      and str(target-90*DAY)<=r['date']<str(target) and valid_record(r)])
    groups=defaultdict(list)
    excluded=[]
    for ago in range(89,0,-1):
        day=target-ago*DAY
        numbers=layout(cfg,day)
        if not numbers or not layout(cfg,day-DAY):
            continue
        if numbers!=layout(cfg,day-DAY):
            excluded.append([str(day),'layout'])
            continue
        prev={n:idx.get((str(day-DAY),'myj6',n)) for n in sorted(numbers)}
        today={n:idx.get((str(day),'myj6',n)) for n in sorted(numbers)}
        if not all(prev.values()) or not all(today.values()):
            excluded.append([str(day),'missing'])
            continue
        low=sorted((n for n in numbers if selected(prev[n],band)),key=lambda n:(prev[n]['difference'],n))
        others=sorted(numbers-set(low))
        def outcomes(nums):
            return [today[n]['difference'] for n in nums]
        normal=normal_by_day.get(day,[])
        swap=[]
        if low and len(normal)==3 and len(set(normal))==3 and set(normal)<=numbers and low[0] not in normal:
            swap=outcomes([normal[2],low[0]])
        item=dict(day=str(day),numbers=low,low=outcomes(low),others=outcomes(others),swap=swap)
        groups['all'].append(item)
        groups['before' if len(numbers)==20 else 'after'].append(item)
        if ago<=21:
            groups['recent'].append(item)
    return dict(excluded=excluded,**{k:aggregate(groups[k]) for k in ('all','before','after','recent')})


def run_bands(cfg,records,target,normal_by_day):
    return {key:run(cfg,records,target,normal_by_day,band)
            for key,band in BANDS.items()}
