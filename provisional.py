"""Separate morning fallback. Never synthesize bonus counts or settle these as live picks."""
import json
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from statistics import mean
from zoneinfo import ZoneInfo

from collect_sources import BASE, layout_on, write_json
from morning_window import in_morning_window

JST = ZoneInfo('Asia/Tokyo')
URL = 'https://pachinavi.net/data/hall/ab9cc8a7413d/'
NAMES = dict(zip('myj6 neoim gogo3 funky2 happy8 girls mr ultra'.split(),
                 'マイジャグラーⅥ ネオアイムジャグラーEX ゴーゴージャグラー3 ファンキージャグラー2 ハッピージャグラーVIII ジャグラーガールズ ミスタージャグラー ウルトラミラクルジャグラー'.split()))


def parse(rows, count):
    result = {}
    for row in rows:
        if not row or row[0].strip() == '台番':
            continue
        n, g, d = (int(x.replace(',', '').replace('−', '-')) for x in row[:3])
        if n in result or n <= 0 or not 0 <= g <= 30000 or abs(d) > 30000 or (not g and d):
            raise ValueError('Invalid measurement')
        result[n] = (g, d)
    if len(result) != count:
        raise ValueError('Incomplete table')
    return result


def fetch(day):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome')
        p = browser.new_page(locale='ja-JP', timezone_id='Asia/Tokyo')
        p.set_default_timeout(3000)
        response = p.goto(URL, wait_until='domcontentloaded', timeout=12000)
        if not response.ok or '楽園上新屋' not in p.title():
            raise ValueError('Unexpected store response')
        month = f'{day.year}年{day.month}月'
        p.get_by_role('button', name='前の月').wait_for()
        if not p.get_by_role('heading', name=month, exact=True).count() and (day+timedelta(days=1)).day == 1:
            p.get_by_role('button', name='前の月').click()
        p.get_by_role('heading', name=month, exact=True).wait_for()
        p.get_by_role('button', name=re.compile(f'^{day.day} ')).click()
        p.get_by_role('heading', name=re.compile(f'^0?{day.month}.0?{day.day}[(]')).wait_for()
        if 'd='+day.isoformat() not in p.url:
            raise ValueError('Day mismatch')
        found = {}
        for key, name in NAMES.items():
            try:
                button = p.get_by_role('button', name=re.compile('^'+name+' '))
                count = int(re.search(r'(\d+)台中', button.inner_text()).group(1))
                button.click()
                p.get_by_role('heading', name=name+' 台番別', exact=True).wait_for()
                more = p.get_by_role('button', name=re.compile('残り.*台を見る'))
                if more.count():
                    more.click()
                rows = p.locator('table').filter(has=p.get_by_role('columnheader', name='台番', exact=True)).locator('tr').evaluate_all('rs=>rs.map(r=>Array.from(r.cells,c=>c.innerText.trim()))')
                found[key] = parse(rows, count)
            except Exception as error:
                print('Skipped', key, str(error).splitlines()[0])
        browser.close()
        return found


def history(records):
    out = defaultdict(dict)
    for r in records:
        g, d = r.get('games'), r.get('difference')
        if type(g) is int and type(d) is int and g >= 0:
            out[r['model_id'], date.fromisoformat(r['date'])][r['number']] = (g, d)
    return out


def rank(hist, key, target, previous, numbers):
    # Recent drawdown relative to each machine's usual daily volume.
    if not previous or set(previous) != set(numbers):
        return []
    ranked = []
    for n,(g,d) in previous.items():
        past = [hist.get((key,target-timedelta(days=i)),{}).get(n) for i in range(2,91)]
        past = [r for r in past if r and r[0]>0]
        if g <= 0 or len(past)<7:
            continue
        typical = mean(r[0] for r in past)
        drawdown = -sum(r[1] for r in past[:2])-d
        score = drawdown + (1000*max(0,1-g/typical) if d<0 else 0)
        ranked.append(dict(number=n,games=g,difference=d,days=len(past)+1,score=round(score,3)))
    return sorted(ranked,key=lambda r:(-r['score'],r['number']))[:10]


def run(base=BASE, clock=lambda:datetime.now(JST), collect=fetch):
    now = clock()
    if not in_morning_window(now):
        return
    target = now.date()
    yesterday = target - timedelta(days=1)
    data = json.loads((base/'data.json').read_text())
    forecast = data.get('forecast', {})
    if forecast.get('date') != str(target):
        return
    waiting = {k for k,v in forecast['models'].items() if v['status']=='waiting_for_results'}
    if not waiting:
        return
    config = json.loads((base/'machines.json').read_text())
    hist = history(data['machine_records'])
    folder = base/'history'/'provisional'/str(target)
    path = folder/'pachinavi.json'
    if path.exists():
        cache = json.loads(path.read_text())
        if cache['date'] != str(yesterday):
            return
        found = {k:{int(n):v for n,v in rows.items()} for k,rows in cache['models'].items()}
    else:
        found = {}
    if waiting - found.keys():
        try:
            incoming = collect(yesterday)
        except Exception as exc:
            print('Backup unavailable',str(exc).splitlines()[0])
            incoming = {}
        for k,rows in incoming.items():
            if rows and any(g for g,d in rows.values()):
                found.setdefault(k,rows)
    finished = clock()
    if finished.date()!=target or not in_morning_window(finished) or not found:
        return
    write_json(path,dict(date=str(yesterday), source=URL, models=found))
    out = {}
    for model in layout_on(config,str(target)):
        key = model['model_id']
        if key not in waiting or key not in found:
            continue
        rows = found[key]
        known = hist.get((key,yesterday),{})
        if any(n not in rows or tuple(rows[n])!=value for n,value in known.items()):
            continue
        picks = rank(hist,key,target,rows,model['numbers'])
        if picks:
            out[key] = picks
    archive = folder/'rankings.json'
    old = json.loads(archive.read_text()) if archive.exists() else {}
    if out:
        snap = dict(date=str(target), created_at=finished.isoformat(), source_date=str(yesterday),
                    source='pachinavi', models=out)
        stamps = dict(old.get('timestamps',{}))
        for k in out:
            stamps.setdefault(k,finished.isoformat())
        snap['timestamps'] = stamps
        saved = {**out, **old.get('models',{})}
        write_json(archive,{**snap,'models':saved})
        data['provisional'] = {**snap,'models':{k:saved[k] for k in out}}
    else:
        data.pop('provisional',None)
    write_json(base/'data.json',data)
    print('Provisional models', sorted(out))


if __name__=='__main__':
    run()
