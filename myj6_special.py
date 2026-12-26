"""Offline MyJ6. Run python myj6_special.py 2026-12-25. Final results only."""
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from statistics import mean

NUM = range(2201, 2240)
ROWS = (range(2201,2221), range(2221,2240))


def load(end):
    special, normal = [], []
    for i in reversed(range(45)):
        d = end - timedelta(days=i)
        raw = json.loads(Path(f'history/machines/{d}/myj6.json').read_text())
        x = {r['number']:r['difference'] for r in raw}
        if len(raw)!=39 or sorted(x)!=list(NUM) or any(
                r['date']!=str(d) or r['model_id']!='myj6' for r in raw):
            raise ValueError(d)
        (special if d.day in (5,15,25,11,22,d.month) else normal).append((d,x))
    return special, normal


def top(x, n=10):
    return set(sorted(NUM,key=lambda a:(-x[a],a))[:n])


def stats(days, nums):
    v = [x[n] for _,x in days for n in nums]
    return round(mean(v),1), sum(y>0 for y in v)


def pairs(days, select):
    count = expected = 0
    for _,x in days:
        chosen = select(x)
        for row in ROWS:
            k = len(chosen.intersection(row))
            expected += k*(k-1)/len(row)
            count += sum(n in chosen and n+1 in chosen for n in row[:-1])
    return count, round(expected,2)


def report(end):
    sp, norm = load(end)
    a,b = sp[:len(sp)//2],sp[len(sp)//2:]
    print([str(d) for d,_ in sp])
    print('mean and positive count, special/first/second/normal')
    def show(nums):
        print(list(nums) if len(nums)<39 else 'all',*[stats(t,nums) for t in (sp,a,b,norm)])
    show(NUM)
    for i in range(10):
        show([n for n in NUM if n%10==i])
    for n in sorted(NUM,key=lambda n:-stats(sp,[n])[0])[:5]:
        show([n])
    five = [n for n in NUM if n%10==5]
    for n in five:
        show([n])
    for flag in [True,False]:
        subset = [(d,x) for d,x in sp if (d.day%10==5)==flag]
        print('day ends 5',flag,len(subset), stats(subset,five),stats(subset,NUM))
    print('suffix 5 above daily mean',sum(stats([r],five)[0]>stats([r],NUM)[0] for r in sp))
    print('first half leaders')
    show(sorted(NUM,key=lambda n:-stats(a,[n])[0])[:5])
    for days in (sp,norm):
        print('adjacent observed/expected, positive and top10',pairs(days,lambda x:{n for n in NUM if x[n]>0}),pairs(days,top))
        overlap = [len(top(x)&top(y)) for (_,x),(_,y) in zip(days,days[1:])]
        print('top10 repeat',overlap,sum(overlap),len(overlap)*100/39)
        for pick in (top,lambda x:{n for n in NUM if x[n]>0}):
            v = [(y[n],y[n]-mean(y.values())) for (_,x),(_,y) in zip(days,days[1:]) for n in pick(x)]
            print('next count mean lift positive%',len(v),round(mean(r for r,_ in v),1),
                  round(mean(z for _,z in v),1),round(100*mean(r>0 for r,_ in v),1))


if __name__ == '__main__':
    report(date.fromisoformat(sys.argv[1]))
