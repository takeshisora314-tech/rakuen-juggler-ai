"""Score only archived fallback rankings, separately from standard forecasts."""
import json
from datetime import date, datetime, timedelta
from collect_sources import BASE, write_json, layout_on
from forecast_engine import valid_record, record_index
from provisional import URL, JST, in_morning_window


def score(snap, regular, index):
    day = snap['date']
    prior = date.fromisoformat(day) - timedelta(days=1)
    if snap.get('source') != 'pachinavi' or snap.get('source_date') != str(prior):
        return {}
    out = {}
    for key, picks in snap['models'].items():
        stamp = datetime.fromisoformat(snap['timestamps'][key])
        if (not stamp.tzinfo or str(stamp.astimezone(JST).date()) != day or
                not in_morning_window(stamp) or not picks):
            continue
        if regular.get(key, {}).get('status') == 'ready':
            out[key] = {'status': 'replaced'}
            continue
        numbers = [p['number'] for p in picks[:10]]
        if len(set(numbers)) != len(numbers):
            continue
        results = []
        for n in numbers:
            row = index.get((day, key, n), {})
            results.append({'number': n, 'difference': row['difference'] if valid_record(row) else None,
                            'source': row.get('source','min-repo') if valid_record(row) else None})
        out[key] = {'status':'complete' if all(r['difference'] is not None for r in results)
                    else 'pending', 'results':results}
    return out


def apply_backup(base, day, models, index):
    """Use only the next morning's actuals, never the file used to predict this day."""
    following = date.fromisoformat(day) + timedelta(days=1)
    path = base/'history'/'provisional'/str(following)/'pachinavi.json'
    if not path.exists() or not any(m['status']=='pending' for m in models.values()):
        return
    cache = json.loads(path.read_text())
    if cache.get('source') != URL or cache.get('date') != day:
        return
    config = json.loads((base/'machines.json').read_text())
    for model in layout_on(config, day):
        key = model['model_id']
        item = models.get(key, {})
        if item.get('status') != 'pending':
            continue
        rows = cache.get('models', {}).get(key, {})
        if set(rows) != {str(n) for n in model['numbers']}:
            continue
        if not all(isinstance(v,list) and len(v)==2 and
                   type(v[0]) is int and 0<=v[0]<=30000 and
                   type(v[1]) is int and abs(v[1])<=30000 and (v[0] or not v[1])
                   for v in rows.values()) or not any(v[0] for v in rows.values()):
            continue
        if any(str(r['number']) not in rows for r in item['results']):
            continue
        # Reject the entire model on any disagreement, even outside the top ten.
        for n in model['numbers']:
            known = index.get((day,key,n), {})
            if valid_record(known) and rows[str(n)] != [known['games'],known['difference']]:
                break
        else:
            for result in item['results']:
                if result['difference'] is None:
                    result.update(difference=rows[str(result['number'])][1], source='pachinavi')
            item['status'] = 'backup'


def run(base=BASE, now=None):
    now = (now or datetime.now(JST)).astimezone(JST)
    cutoff = now.date() if now.hour >= 23 else now.date()-timedelta(days=1)
    paths = sorted((base/'history'/'provisional').glob('*/rankings.json'), reverse=True)
    if not paths:
        return
    data = json.loads((base/'data.json').read_text())
    index = record_index(data['machine_records'])
    report = []
    for path in paths:
        day = path.parent.name
        if day > str(cutoff):
            continue
        snap = json.loads(path.read_text())
        if snap['date'] != day:
            continue
        normal = base/'history'/'forecasts'/(day+'.json')
        regular = json.loads(normal.read_text())['models'] if normal.exists() else {}
        dest = path.with_name('answers.json')
        old = json.loads(dest.read_text()) if dest.exists() else {}
        models = score(snap, regular, index)
        if day < str(now.date()):
            apply_backup(base, day, models, index)
        for key, item in old.get('models', {}).items():
            if item['status'] == 'complete' and models.get(key,{}).get('status') != 'replaced':
                models[key] = item
        if models:
            entry = dict(date=day, models=models)
            if entry != old:
                write_json(dest, entry)
            report.append(entry)
    if report[:60] != data.get('provisional_answers', []):
        data['provisional_answers'] = report[:60]
        write_json(base/'data.json', data)


if __name__ == '__main__':
    run()
