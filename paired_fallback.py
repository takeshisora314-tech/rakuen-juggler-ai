"""Compare top three on identical model-days. Replay and pre-saved trials stay separate."""
import json
from datetime import date, datetime, timedelta
from collect_sources import BASE, layout_on, write_json
from forecast_engine import snapshot_id, valid_record
from provisional import history, rank, JST, in_morning_window


def choices(snap, config, hist):
    day = date.fromisoformat(snap['date'])
    prior = day - timedelta(days=1)
    out = {}
    if snap.get('kind') != 'prospective' or snapshot_id(snap) != snap.get('snapshot_id'):
        return out
    for model in layout_on(config,str(day)):
        k = model['model_id']
        item = snap['models'].get(k,{})
        if item.get('status') != 'ready' or item.get('latest_source_date') != str(prior):
            continue
        created = datetime.fromisoformat(item.get('created_at',snap['created_at']))
        if not created.tzinfo or created.astimezone(JST).date()!=day or not in_morning_window(created):
            continue
        normal = item['strategies'][item['selection']['strategy']]
        backup = rank(hist,k,day,hist.get((k,prior),{}),model['numbers'])
        picks = [[r['number'] for r in group[:3]] for group in (normal,backup)]
        if all(len(set(group))==3 and set(group)<=set(model['numbers']) for group in picks):
            out[k] = picks
    return out


def summarize(entries):
    result = {}
    for key, days in entries.items():
        summary = dict(days=len(days),first=min(days),last=max(days))
        for i, label in enumerate(('normal','fallback')):
            values = [v for pair in days.values() for v in pair[i]]
            summary[label] = dict(hits=sum(v>0 for v in values),total=len(values),
                                  mean=round(sum(values)/len(values),1))
        result[key] = summary
    return result


def run(base=BASE, now=None):
    now = now or datetime.now(JST)
    today = now.astimezone(JST).date()
    cfg = json.loads((base/'machines.json').read_text())
    records = json.loads((base/'data.json').read_text())['machine_records']
    hist = history([r for r in records if valid_record(r)])
    groups = {'replay':{},'saved':{}}
    for path in sorted((base/'history'/'forecasts').glob('*.json')):
        day = date.fromisoformat(path.stem)
        if not today-timedelta(days=90)<=day<=today:
            continue
        snap = json.loads(path.read_text())
        if snap.get('date') != str(day):
            continue
        pairs = choices(snap,cfg,hist)
        dest = base/'history'/'paired-fallback'/path.name
        saved = json.loads(dest.read_text()) if dest.exists() else {}
        if day == today:
            if in_morning_window(now):
                for key, pair in pairs.items():
                    saved.setdefault(key,dict(picks=pair,created_at=now.isoformat()))
                if saved:
                    write_json(dest,saved)
            if now.astimezone(JST).hour < 23:
                continue
        for key, pair in pairs.items():
            mode = 'replay'
            if key in saved:
                stamp = datetime.fromisoformat(saved[key]['created_at'])
                if (not stamp.tzinfo or not in_morning_window(stamp) or stamp.astimezone(JST).date()!=day
                        or saved[key]['picks'][0]!=pair[0]):
                    continue
                pair = saved[key]['picks']
                mode = 'saved'
            actual = hist.get((key,day),{})
            if not all(n in actual for group in pair for n in group):
                continue
            groups[mode].setdefault(key,{})[str(day)] = [
                [actual[n][1] for n in group] for group in pair]
    report = {mode:summarize(items) for mode,items in groups.items()}
    report['as_of'] = str(today)
    write_json(base/'paired_fallback.json',report)
    print('PAIRED',json.dumps(report,separators=(',',':')))
    return report


if __name__=='__main__':
    run()
