"""Walk-forward evaluation with historical games and difference only."""
import json
from datetime import date, timedelta
from statistics import mean
from provisional import BASE, history, rank, layout_on, fetch


def replay():
    cfg=json.loads((BASE/'machines.json').read_text())
    records=json.loads((BASE/'data.json').read_text())['machine_records']
    h=history(records)
    last=max(day for k,day in h)
    print('WINDOW',min(d for k,d in h),last)
    results={}
    for i in range(89,-1,-1):
        day=last-timedelta(days=i)
        for m in layout_on(cfg,str(day)):
            k=m['model_id']
            prev=h.get((k,day-timedelta(days=1)),{})
            actual=h.get((k,day),{})
            if set(actual)!=set(m['numbers']):
                continue
            top=rank(h,k,day,prev,m['numbers'])[:3]
            if len(top)!=3:
                continue
            values=[actual[x['number']][1] for x in top]
            all_diff=[d for g,d in actual.values()]
            results.setdefault(k,[]).append([sum(d>0 for d in values)/3,mean(values),
                mean(d>0 for d in all_diff),mean(all_diff)])
    for k,days in list(results.items())+[('total',sum(results.values(),[]))]:
        print('RESULT',k,len(days),*(round(mean(c),5) for c in zip(*days)))
    return h


if __name__=='__main__':
    h=replay()
    day=date(2026,12,27)
    tables=fetch(day)
    for k,t in tables.items():
        known=h.get((k,day),{})
        print('RESULT live',k,len(t),len(known),sum(known.get(n)==v for n,v in t.items()))
    assert len(tables)==8
