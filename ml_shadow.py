"""Research only. Rolling next-day classification and regression. No production writes."""
import my6_lower
import my6_store
import my6_short_loss
import my6_combined
import my6_penalty
from my6_trial import alternatives, evaluate_days
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo
import json
import math

from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression, Ridge
from collect_sources import BASE, layout_on, write_json
from forecast_engine import valid_record, record_index, snapshot_id
from morning_window import in_morning_window

DAY = timedelta(days=1)
JST = ZoneInfo("Asia/Tokyo")


def event(day):
    return {"five": int(day.day % 10 == 5), "double": int(day.day in (11, 22)),
            "month_day": int(day.month == day.day)}


def dataset(cfg, records, target):
    """Use at most 90 prior calendar days. Features are built before appending each day's outcomes."""
    start = target - 90*DAY
    index = record_index([r for r in records if str(start) <= r['date'] < str(target) and valid_record(r)])
    past = defaultdict(list)
    examples = defaultdict(dict)
    actual = defaultdict(dict)
    for offset in range(91):
        day = start + offset*DAY
        for model in layout_on(cfg,str(day)):
            k = model['model_id']
            nums = model['numbers']
            prior = {n: index.get((str(day-DAY),k,n)) for n in nums}
            ready = all(prior.values())
            for n in nums:
                key = (k,n)
                prev = prior[n]
                hist = [r for r in past[key] if r['date'] >= str(day-14*DAY) and r['games']>0][-7:]
                if ready and prev['games']>0 and len(hist)>=3:
                    games = sum(r['games'] for r in hist)
                    # Smooth noisy bonus counts, especially after a short session.
                    features = {"model="+k:1, "unit="+k+"/"+str(n):1, "dow="+str(day.weekday()):1,
                        "g":prev['games']/5000, "diff":prev['difference']/2000,
                        "short_loss":int(prev['games']<=1000 and prev['difference']<0),
                        "big_win":int(prev['difference']>=2000),
                        "dip3":sum(r['difference'] for r in hist[-3:])/4000,
                        "mean_diff":mean(r['difference'] for r in hist)/1500,
                        "games7":games/30000,
                        "bb7":(sum(r['bb'] for r in hist)-games/280)*1000/(games+5000),
                        "rb7":(sum(r['rb'] for r in hist)-games/350)*1000/(games+5000),
                        "rb1":(prev['rb']-prev['games']/350)*1000/(prev['games']+3000),
                        **event(day)}
                    features.update({k+'/'+name:v for name,v in event(day).items()})
                    examples[day][key] = features
                row = index.get((str(day),k,n))
                if row:
                    actual[day][key] = row['difference']
                    past[key].append(row)
    return examples,actual


def predict(examples, actual, day, *, boosted=False):
    days = [d for d in sorted(examples) if day-90*DAY<=d<day and actual.get(d)]
    if len(days)<28 or not examples.get(day):
        return {},0
    training = [(x,actual[d][key]) for d in days for key,x in examples[d].items() if key in actual[d]]
    if len(training)<200 or len({v>0 for x,v in training})<2:
        return {},0
    vec = DictVectorizer(sparse=not boosted)
    matrix = vec.fit_transform([x for x,v in training])
    labels = [v for x,v in training]
    if boosted:
        # Small fixed trees. No random validation split or holdout-driven tuning.
        options = dict(max_iter=60, learning_rate=0.05, max_leaf_nodes=7, max_depth=3,
                       min_samples_leaf=30, l2_regularization=5.0, random_state=1228,
                       early_stopping=False)
        classifier = HistGradientBoostingClassifier(**options).fit(matrix,[v>0 for v in labels])
        regressor = HistGradientBoostingRegressor(**options).fit(matrix,labels)
    else:
        classifier = LogisticRegression(C=0.04, max_iter=500,solver='lbfgs').fit(matrix,[v>0 for v in labels])
        regressor = Ridge(alpha=100,solver='lsqr').fit(matrix,labels)
    test = vec.transform(list(examples[day].values()))
    out = defaultdict(list)
    for (k,n),p,v in zip(examples[day],classifier.predict_proba(test)[:,1],regressor.predict(test)):
        if not (0<=p<=1 and math.isfinite(v)):
            raise ValueError('invalid ML output')
        out[k].append(dict(number=n,probability=round(float(p),6),expected_difference=round(float(v),1)))
    for rows in out.values():
        rows.sort(key=lambda r:(-r['probability'],-r['expected_difference'],r['number']))
    return dict(out),len(training)


def normal_picks(snap, day, key):
    if (snap.get('date')!=str(day) or snap.get('kind')!='prospective'
            or snap.get('snapshot_id')!=snapshot_id(snap)):
        return []
    m = snap['models'].get(key,{})
    if m.get('status')!='ready' or m.get('latest_source_date')!=str(day-DAY):
        return []
    stamp = datetime.fromisoformat(m.get('created_at',snap['created_at']))
    if not stamp.tzinfo or stamp.astimezone(JST).date()!=day or not in_morning_window(stamp):
        return []
    return [r['number'] for r in m['strategies'][m['selection']['strategy']][:3]]


def my6_only(examples, actual):
    """Remove all other models before vectorization, including empty training dates."""
    x, y = {}, {}
    for day, table in examples.items():
        features = {k:v for k,v in table.items() if k[0]=='myj6'}
        if features:
            x[day] = features
            labels = {k:v for k,v in actual.get(day,{}).items() if k in features}
            if labels:
                y[day] = labels
    return x,y


def dedicated_summary(pairs, target):
    def group(days):
        if not days:
            return dict(days=0)
        out = dict(days=len(days),first=str(days[0][0]),last=str(days[-1][0]))
        for label in ('normal','shared','dedicated','tree'):
            values = [v for _,_,scores in days for v in scores[label]]
            out[label] = dict(hits=sum(v>0 for v in values),count=len(values),mean=round(mean(values),1))
        deltas = [mean(s['dedicated'])-mean(s['normal']) for _,_,s in days]
        out['delta'] = dict(mean=round(mean(deltas),1),better=sum(x>0 for x in deltas),
                            worse=sum(x<0 for x in deltas))
        tree = [mean(s['tree'])-mean(s['normal']) for _,_,s in days]
        out['tree_delta'] = dict(mean=round(mean(tree),1),better=sum(x>0 for x in tree),
                                 worse=sum(x<0 for x in tree))
        return out
    return dict(all=group(pairs),before=group([r for r in pairs if r[1]==20]),
                after=group([r for r in pairs if r[1]==39]),
                recent=group([r for r in pairs if target-21*DAY<=r[0]<target]))


def evaluate(base, cfg, target, examples, actual):
    paired = defaultdict(list)
    errors = []
    trials = []
    separate = my6_only(examples,actual)
    variants = my6_store.build(separate[0],actual)
    store_days = []
    normal_log, combined_log = {}, {}
    matched, losses = [], []
    for day in sorted(examples):
        if day>=target:
            continue
        predictions,_ = predict(examples,actual,day)
        if not predictions:
            continue
        path = base/'history'/'forecasts'/(str(day)+'.json')
        snap = json.loads(path.read_text()) if path.exists() else {}
        for m in layout_on(cfg,str(day)):
            k = m['model_id']
            rows = predictions.get(k,[])
            truth = {n:actual[day][k,n] for n in m['numbers'] if (k,n) in actual[day]}
            if not rows or len(truth)!=len(m['numbers']):
                continue
            prior = [v for d,table in actual.items() if d<day for (model,n),v in table.items() if model==k]
            if not prior:
                continue
            p0 = mean(v>0 for v in prior)
            v0 = mean(prior)
            for row in rows:
                y = truth[row['number']]
                errors.append(((row['probability']-(y>0))**2,(p0-(y>0))**2,
                               abs(row['expected_difference']-y),abs(v0-y)))
            dedicated = []
            if k=='myj6':
                solo,_ = predict(*separate,day)
                dedicated = solo.get(k,[])
                forest,_ = predict(*separate,day,boosted=True)
                tree = {r['number']:r for r in forest.get(k,[])}
                if dedicated:
                    shared = {r['number']:r for r in rows}
                    for r in dedicated:
                        n = r['number']
                        y = truth[n]
                        other = shared[n]
                        losses.append(((r['probability']-(y>0))**2,(other['probability']-(y>0))**2,
                                       abs(r['expected_difference']-y),abs(other['expected_difference']-y),
                                       (tree[n]['probability']-(y>0))**2,abs(tree[n]['expected_difference']-y)))
            normal = normal_picks(snap,day,k)
            ml = [r['number'] for r in rows[:3]]
            if not all(len(set(group))==3 and set(group)<=set(truth) for group in (normal,ml)):
                continue
            if k == 'myj6':
                item = snap['models'][k]
                ranked = item.get('rankings',{}).get(item['selection']['strategy'],[])
                previous = {n:v for (model,n),v in actual.get(day-DAY,{}).items() if model==k}
                if [r['number'] for r in ranked[:3]]==normal:
                    my6_penalty.add(normal_log,day,ranked,previous,truth)
                picks = [r['number'] for r in dedicated[:3]]
                boosted_top = list(tree)[:3]
                if all(len(set(v))==3 and set(v)<=set(truth) for v in (picks,boosted_top)):
                    scores = {label:[truth[n] for n in group] for label,group in
                              (('normal',normal),('shared',ml),('dedicated',picks),('tree',boosted_top))}
                    matched.append((day,len(truth),scores))
                    extra = dict(scores)
                    for name,features in variants.items():
                        forecast,_ = predict(features,separate[1],day)
                        local = [r['number'] for r in forecast.get(k,[])[:3]]
                        if len(set(local))!=3 or not set(local)<=set(truth):
                            break
                        extra[name] = [truth[n] for n in local]
                        if name=='combined':
                            my6_penalty.add(combined_log,day,forecast[k],previous,truth,ai=True)
                    else:
                        store_days.append((day,extra))
                choices = alternatives(snap['models'][k],rows,normal)
                if choices:
                    trials.append((day,len(m['numbers']),choices,truth))
            paired[k].append((str(day),[truth[n] for n in normal],[truth[n] for n in ml],mean(truth.values())))
    def summarize(days):
        result = dict(days=len(days), first=days[0][0],last=days[-1][0],
                      all_mean=round(mean(d[3] for d in days),1))
        for i,name in enumerate(['normal','ml'],1):
            vs = [v for d in days for v in d[i]]
            result[name] = dict(hits=sum(v>0 for v in vs),total=len(vs),mean=round(mean(vs),1))
        return result
    metrics = dict(zip(('brier','baseline_brier','mae','baseline_mae'),
                       [round(mean(col),6) for col in zip(*errors)]))
    study = evaluate_days(trials,target)
    print('MY6_STUDY',json.dumps(study,separators=(',',':')))
    comparison = dedicated_summary(matched,target)
    comparison['errors'] = dict(zip(('brier','shared_brier','mae','shared_mae','tree_brier','tree_mae'),
                                    [round(mean(col),6) for col in zip(*losses)]))
    comparison['error_count'] = len(losses)
    store_trial = my6_store.summarize(store_days,target)
    store_trial['transitions'] = my6_store.transitions(actual,date(2026,11,12))
    print('STORE_TRIAL',json.dumps(store_trial,separators=(',',':')))
    penalty = my6_penalty.report(normal_log,combined_log,target)
    print('PENALTY_REPORT',json.dumps(penalty,separators=(',',':')))
    return dict(penalty=penalty,store_trial=store_trial,my6_dedicated=comparison,my6_study=study,paired={k:summarize(v) for k,v in paired.items()},
                overall=summarize(sorted(sum(paired.values(),[]))) if paired else {},
                evaluated_rows=len(errors),metrics=metrics)


def short_loss_report(base,cfg,records,target):
    picks={}
    for ago in range(1,90):
        day=target-ago*DAY
        path=base/'history'/'forecasts'/(str(day)+'.json')
        if path.exists():
            picks[day]=normal_picks(json.loads(path.read_text()),day,'myj6')
    return my6_short_loss.run_bands(cfg,records,target,picks)


def run(base=BASE, target=None):
    cfg = json.loads((base/'machines.json').read_text())
    records = json.loads((base/'data.json').read_text())['machine_records']
    target = target or datetime.now(JST).date()
    examples,actual = dataset(cfg,records,target)
    report = evaluate(base,cfg,target,examples,actual)
    report['game_bands']=short_loss_report(base,cfg,records,target)
    report['short_loss']=report['game_bands']['low']
    print('GAME_BANDS',json.dumps(report['game_bands'],separators=(',',':')))
    print('SHORT_LOSS',json.dumps(report['short_loss'],separators=(',',':')))
    write_json(base/'my6_lower_preview.json',my6_lower.trial(base,cfg,records,target,normal_picks))
    combined = my6_combined.run(cfg,records,target)
    write_json(base/'my6_combined_preview.json',combined)
    for key,value in combined.items():
        if key=='cells':
            for name,cell in value.items():
                print('COMBO_CELL',json.dumps([name,cell],separators=(',',':')))
        else:
            print('COMBO_META',json.dumps([key,value],separators=(',',':')))
    rankings,count = predict(examples,actual,target)
    solo, trained = predict(*my6_only(examples,actual),target)
    trees, count_tree = predict(*my6_only(examples,actual),target,boosted=True)
    if count_tree != trained:
        raise ValueError('Training population differs')
    report['my6_dedicated'].update(training_rows=trained,tree_ranked=len(trees.get('myj6',[])),ranked=len(solo.get('myj6',[])))
    print('DEDICATED',json.dumps(report['my6_dedicated'],separators=(',',':')))
    report.update(target=str(target),source_date=str(target-DAY),training_rows=count,
        source_days=sum(bool(v) for v in actual.values()),version='ml-shadow-v1',
        missing=[m['model_id'] for m in layout_on(cfg,str(target)) if m['model_id'] not in rankings])
    print('ML_REPORT',json.dumps(report,separators=(',',':')))
    report['tree_rankings'] = trees.get('myj6',[])
    report['my6_rankings'] = solo.get('myj6',[])
    report['rankings'] = rankings
    write_json(base/'ml_preview.json',report)
    print('ML_COUNTS',{k:len(v) for k,v in rankings.items()})
    return report


if __name__=='__main__':
    run()
