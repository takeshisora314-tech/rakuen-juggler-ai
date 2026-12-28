"""Research only: freeze top three, use prior results to reorder lower ranks."""
import json
from my6_combined import DAY, layout, record_index, valid_record, reg_loss_keys, group

MODES = ('base','within','reg','near','penalty','both','wide_both')


def rerank(order, prev, mode):
    if mode not in MODES:
        raise ValueError(mode)
    def priority(n):
        row = prev[n]
        if mode in ('within','reg','both') and '140' in reg_loss_keys(row):
            return -1
        if mode in ('near','wide_both') and group(row)[0]=='140' and abs(row['difference'])<500:
            return -1
        return int(mode in ('penalty','both','wide_both') and row['difference']>=2000)
    end = 10 if mode=='within' else len(order)
    return order[:3]+sorted(order[3:end],key=priority)+order[end:]


def trial(base,cfg,records,target,normal_picks):
    idx = record_index([r for r in records if r['model_id']=='myj6' and valid_record(r)])
    results = []
    for ago in range(89,0,-1):
        day = target-ago*DAY
        path = base/'history'/'forecasts'/(str(day)+'.json')
        nums = layout(cfg,day)
        if len(nums)!=39 or not path.exists() or nums!=layout(cfg,day-DAY):
            continue
        snap = json.loads(path.read_text())
        top = normal_picks(snap,day,'myj6')
        if len(top)!=3:
            continue
        model = snap['models']['myj6']
        ranks = model.get('rankings',{}).get(model['selection']['strategy'],[])
        order = [r['number'] for r in ranks]
        if len(order)<10 or order[:3]!=top or len(set(order))!=len(order) or not set(order)<=nums:
            continue
        prev = {n:idx.get((str(day-DAY),'myj6',n)) for n in nums}
        today = {n:idx.get((str(day),'myj6',n)) for n in nums}
        if not all(prev.values()) or not all(today.values()):
            continue
        picks = {m:rerank(order,prev,m)[:10] for m in MODES}
        used = sorted(set().union(*picks.values()))
        row = dict(day=str(day),picks=picks,actual={n:today[n]['difference'] for n in used},
                   qualifying=[n for n in sorted(nums) if '140' in reg_loss_keys(prev[n])],
                   outside=[n for n in sorted(nums-set(order)) if '140' in reg_loss_keys(prev[n])])
        results.append(row)
        print('LOWER_RANKS',json.dumps(row,separators=(',',':')))
    return results
