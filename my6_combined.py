"""My VI 39-machine layout. Only prior-day information defines each group."""
from collections import defaultdict
from statistics import mean
from my6_short_loss import DAY, layout, stats, valid_record, record_index


def group(row):
    g = row['games']
    b = row['bb'] + row['rb']
    rate = ('unplayed' if not g else 'none' if not b else
            '140' if g <= 140*b else '160' if g <= 160*b else
            '180' if g <= 180*b else 'slow')
    diff = row['difference']
    bucket = ('L1000' if diff <= -1000 else 'L500' if diff <= -500 else
              'loss' if diff < 0 else 'zero' if not diff else
              'gain' if diff < 500 else 'P500' if diff < 1000 else
              'P1000' if diff < 2000 else 'P2000')
    return rate, bucket


def mix_keys(row):
    if group(row)[0] != '140' or abs(row['difference']) >= 500:
        return []
    bb, rb = row['bb'], row['rb']
    side = 'BB' if bb > rb else 'REG' if rb > bb else 'equal'
    sign = group(row)[1]
    keys = ['all', side, sign, side+':'+sign]
    if bb != rb:
        band = side + ('60' if 5*max(bb,rb) >= 3*(bb+rb) else 'under60')
        keys.extend([band, band+':'+sign])
    return keys


LIMITS = (140, 150, 160, 170, 180)


def reg_loss_keys(row):
    if not (-499 <= row['difference'] < 0 and row['rb'] > row['bb'] and row['games'] > 0):
        return []
    bonuses = row['bb'] + row['rb']
    limits = [str(n) for n in LIMITS if row['games'] <= n * bonuses]
    return ['band_' + (limits[0] if limits else 'over180')] + limits


def run(cfg,records,target):
    idx = record_index([r for r in records if r['model_id']=='myj6'
                        and str(target-90*DAY)<=r['date']<str(target) and valid_record(r)])
    cells = defaultdict(list)
    thresholds = {k: [] for n in LIMITS for k in (str(n), 'band_'+str(n))}
    thresholds['band_over180'] = []
    mix = defaultdict(list)
    days = []
    for ago in range(89,0,-1):
        day = target-ago*DAY
        nums = layout(cfg,day)
        if len(nums)!=39 or nums!=layout(cfg,day-DAY):
            continue
        if not all((str(d),'myj6',n) in idx for n in nums for d in (day-DAY,day)):
            continue
        days.append(str(day))
        values = {n:idx[str(day),'myj6',n]['difference'] for n in sorted(nums)}
        avg = mean(values.values())
        for n,v in values.items():
            prev = idx[str(day-DAY),'myj6',n]
            rate,bucket = group(prev)
            for key in reg_loss_keys(prev):
                thresholds[key].append((ago,v,v-avg))
            for key in mix_keys(prev):
                mix[key].append((ago,v,v-avg))
            for key in ('all','rate:'+rate,'diff:'+bucket,rate+':'+bucket):
                cells[key].append((ago,v,v-avg))
    def summarize(rows):
        result = stats([v for _,v,_ in rows])
        if rows:
            result.update(days=len({a for a,_,_ in rows}),
                          vs_all=round(mean(x for _,_,x in rows),1))
        return result
    return dict(target=str(target),days=days,
                reg_loss={k:dict(full=summarize(rows),
                                 recent=summarize([r for r in rows if r[0]<=21]),
                                 earlier=summarize([r for r in rows if r[0]>21]))
                          for k,rows in thresholds.items()},
                mix={k:dict(full=summarize(rows),
                            recent=summarize([r for r in rows if r[0]<=21]))
                     for k,rows in sorted(mix.items())},
                cells={k:dict(full=summarize(rows),
                              recent=summarize([r for r in rows if r[0]<=21]))
                       for k,rows in sorted(cells.items())})
