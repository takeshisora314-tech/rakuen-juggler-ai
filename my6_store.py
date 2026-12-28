"""My VI only. The two rows follow the supplied floor plan, not number adjacency across rows."""
from datetime import timedelta
from statistics import mean

GROUPS = ('neighbor','edge','digit','special','repeat')
VARIANTS = (*GROUPS,'combined')


def parts(n, prev, special):
    left,right = (2201,2220) if n<=2220 else (2221,2239)
    adjacent = [prev[j] for j in (n-1,n+1) if left<=j<=right and j in prev]
    suffix = [v for j,v in prev.items() if j!=n and j%10==n%10]
    edge = int(n in (left,right))
    pos = int(prev[n]>0)
    return {
        'neighbor':{'adj_mean':mean(adjacent)/1500 if adjacent else 0,
                    'adj_pos':mean(v>0 for v in adjacent) if adjacent else 0,
                    'in_run':pos*int(any(v>0 for v in adjacent))},
        'edge':{'edge':edge,'one_in':int(n in (left+1,right-1))},
        'digit':{f'last={n%10}':1,'same_digit':mean(suffix)/1500 if suffix else 0},
        'special':{'special_edge':special*edge,'special_prev':special*pos,
                   f'special_digit={n%10}':special},
        'repeat':{'prev_positive':pos,'small_win':int(0<prev[n]<2000),
                  'row_positive':mean(v>0 for j,v in prev.items() if left<=j<=right and j!=n)
                  if adjacent else 0}}


def build(examples,actual):
    out = {key:{} for key in VARIANTS}
    for day, table in examples.items():
        prev = {n:v for (k,n),v in actual.get(day-timedelta(days=1),{}).items() if k=='myj6'}
        for key,x in table.items():
            k,n = key
            if k!='myj6' or n not in prev:
                continue
            special = int(any(x.get(flag) for flag in ('five','double','month_day')))
            groups = parts(n,prev,special)
            groups['combined'] = {a:b for group in groups.values() for a,b in group.items()}
            for name,values in groups.items():
                out[name].setdefault(day,{})[key] = {**x,**values}
    return out


def summarize(days,target):
    def one(items):
        out = {'days':len(items)}
        if not items:
            return out
        out.update(first=str(items[0][0]),last=str(items[-1][0]))
        for name in ('normal','dedicated',*VARIANTS):
            values = [v for _,scores in items for v in scores[name]]
            out[name] = dict(hits=sum(v>0 for v in values),count=len(values),mean=round(mean(values),1))
        return out
    return dict(all=one(days),recent=one([r for r in days if target-timedelta(days=21)<=r[0]<target]))


def transitions(actual, start):
    groups = {'positive':[], 'negative':[], 'big_win':[]}
    for day,table in actual.items():
        if day<start:
            continue
        prior = actual.get(day-timedelta(days=1),{})
        for key,v in table.items():
            if key[0]!='myj6' or key not in prior or prior[key]==0:
                continue
            groups['positive' if prior[key]>0 else 'negative'].append(v)
            if prior[key]>=2000:
                groups['big_win'].append(v)
    return {k:dict(hits=sum(v>0 for v in vs),count=len(vs),mean=round(mean(vs),1) if vs else None)
            for k,vs in groups.items()}
