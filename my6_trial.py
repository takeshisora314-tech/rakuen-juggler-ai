"""Fixed My VI experiment: test eligibility separately from combining ranks."""
import random
from statistics import mean
from datetime import timedelta


def alternatives(item, rows, normal):
    strategy = item['selection']['strategy']
    ordered = [r['number'] for r in item.get('rankings',{}).get(strategy,[])]
    ml = [r['number'] for r in rows]
    if (len(normal)!=3 or ordered[:3]!=normal or len(set(ordered))!=len(ordered)
            or len(set(ml))!=len(ml) or not set(ordered)<=set(ml)):
        return None
    common = [n for n in ml if n in set(ordered)]
    pos = {n:i for i,n in enumerate(ordered)}
    other = {n:i for i,n in enumerate(common)}
    blend = sorted(ordered,key=lambda n:(pos[n]+other[n],pos[n]))
    return dict(normal=normal,ml=ml[:3],restricted=common[:3],blend=blend[:3])


def evaluate_days(trials, target):
    def group(days):
        if not days:
            return {}
        result = dict(days=len(days),first=str(days[0][0]),last=str(days[-1][0]))
        for label in ('normal','ml','restricted','blend'):
            values = [actual[n] for _,_,choices,actual in days for n in choices[label]]
            result[label] = dict(hits=sum(v>0 for v in values),count=len(values),mean=round(mean(values),1))
        result['outside'] = sum(len(set(choices['ml'])-set(choices['restricted'])) for _,_,choices,_ in days)
        delta = [mean(actual[n] for n in choices['blend'])-mean(actual[n] for n in choices['normal'])
                 for _,_,choices,actual in days]
        rng = random.Random(1228)
        draws = sorted(sum(rng.choices(delta,k=len(days)))/len(days) for _ in range(3000))
        result['blend_delta'] = dict(mean=round(mean(delta),1),interval=[round(draws[i],1) for i in (75,2924)],
                                      improved=sum(d>0 for d in delta),worse=sum(d<0 for d in delta))
        return result

    return dict(all=group(trials),before=group([r for r in trials if r[1]==20]),
                after=group([r for r in trials if r[1]==39]),
                recent=group([r for r in trials if r[0]>=target-timedelta(days=21)]))
