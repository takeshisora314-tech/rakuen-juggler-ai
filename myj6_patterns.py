"""Run python myj6_patterns.py 2026-12-25 from repo root. Exploratory only.
Uses final results and saved morning rankings. First three stay fixed.
"""
import json
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from statistics import mean


def report(end, days=45):
    groups = defaultdict(list)
    rows = [range(2201, 2221), range(2221, 2240)]
    from datetime import datetime, time
    from zoneinfo import ZoneInfo
    trials = []
    history = []
    prev = {}
    streak = dict.fromkeys(range(2201, 2240))
    pairs = observed = expected = 0
    for i in range(days):
        d = end - timedelta(days=days-1-i)
        data = json.loads(Path(f'history/machines/{d}/myj6.json').read_text())
        current = {a['number']: a for a in data}
        if (len(data) != 39 or set(current) != set(streak)
                or any(a['date'] != str(d) or a['model_id'] != 'myj6' for a in data)):
            raise ValueError(d)
        avg = mean(a['difference'] for a in data)
        special = d.day in (5, 15, 25, 11, 22, d.month)
        for j, row in enumerate(rows):
            wins = [current[n]['difference'] > 0 for n in row]
            k = sum(wins)
            pairs += len(row)-1
            observed += sum(a and b for a, b in zip(wins, wins[1:]))
            expected += k*(k-1)/len(row)
            for n in row:
                labels = ['all', 'special' if special else 'normal',
                          d.strftime('%a'), f'row{j+1}',
                          'edge' if n in (row[0], row[-1]) else 'inside']
                if prev:
                    x = prev[n]['difference']
                    if x >= 2000:
                        labels.append('high')
                    if x < 0 and prev[n]['games'] <= 1000:
                        labels.append('low')
                    if streak[n]:
                        labels.append(f'loss{min(3, streak[n])}')
                    if n not in (row[0], row[-1]):
                        adjacent = sum(prev[m]['difference'] > 0 for m in (n-1, n+1))
                        labels.append(f'neighbors{adjacent}')
                y = current[n]['difference']
                # Ignore left-censored negative runs until a nonnegative day.
                if y >= 0:
                    streak[n] = 0
                elif streak[n] is not None:
                    streak[n] += 1
                for label in labels:
                    groups[label].append((d, y, y-avg, i <= (days-1)//2))
        file = Path(f'history/forecasts/{d}.json')
        if i >= days-30 and i >= 3 and file.exists():
            f = json.loads(file.read_text())
            m = f.get('models', {}).get('myj6', {})
            if m.get('status') == 'ready':
                stamp = datetime.fromisoformat(f['created_at']).astimezone(ZoneInfo('Asia/Tokyo'))
                rank = [r['number'] for r in m['rankings'][m['selection']['strategy']]]
                if (stamp.date()!=d or stamp.time()>time(8,50) or f['date']!=str(d)
                        or len(rank)<10 or len(set(rank))!=len(rank) or not set(rank)<=set(current)):
                    raise ValueError(file)
                high = {n for n in rank if prev[n]['difference']>=2000}
                loss = {n for n in rank if all(h[n]['difference']<0 for h in history[-3:])}
                base = rank[3:10]
                variants = dict(saved=base, high_in=set(base)&high, loss_in=set(base)&loss)
                for label, penalty, bonus in [('avoid',1,0), ('prefer',0,1), ('both',1,1)]:
                    variants[label] = sorted(rank[3:], key=lambda n:
                        penalty*(n in high)-bonus*(n in loss))[:7]
                trials.append({k:{n:current[n]['difference'] for n in v} for k,v in variants.items()})
        history.append(current)
        prev = current
    if trials:
        print('variant count positive% mean changed_days better_days worse_days early_delta late_delta')
        for k in trials[0]:
            vals = [v for t in trials for v in t[k].values()]
            if not vals:
                print(k, 0)
                continue
            if k.endswith('_in'):
                print(k, len(vals), round(100*mean(v>0 for v in vals),1), round(mean(vals),2))
                continue
            diff = [mean(t[k].values())-mean(t['saved'].values()) for t in trials if t[k]]
            mid = len(diff)//2
            print(k, len(vals), round(100*mean(v>0 for v in vals),1), round(mean(vals),2),
                  sum(t[k]!=t['saved'] for t in trials), sum(x>0 for x in diff),
                  sum(x<0 for x in diff), *(round(mean(v),2) if v else None
                  for v in (diff[:mid],diff[mid:])))
    print('group days samples positive% mean relative early_relative late_relative')
    for label, g in groups.items():
        split = [[a[2] for a in g if a[3] == flag] for flag in (True, False)]
        print(label, len({a[0] for a in g}), len(g),
              round(100*mean(a[1] > 0 for a in g), 1),
              round(mean(a[1] for a in g), 1), round(mean(a[2] for a in g), 1),
              *(round(mean(v), 1) if v else None for v in split))
    print('adjacent both positive: pairs observed expected', pairs, observed, expected)


if __name__ == '__main__':
    report(date.fromisoformat(sys.argv[1]))
