"""Simulate delayed results across two mornings without network or real writes."""
import json
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from collect_sources import layout_on, write_json
from forecast_engine import run as forecast
from provisional import JST, run as fallback
from provisional_answers import run as settle


class OutageTest(unittest.TestCase):
    def test_two_mornings(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            cfg = json.loads(Path(__file__).with_name('machines.json').read_text())
            write_json(base/'machines.json', cfg)
            start = datetime(2026,12,29,7,tzinfo=JST)
            layout = {m['model_id']:m['numbers'] for m in layout_on(cfg,str(start.date()))}
            records = []
            path = base/'data.json'

            def add(when, key, diff=0):
                for n in layout[key]:
                    records.append(dict(date=str(when.date()),model_id=key,number=n,
                                        games=5000,difference=diff,bb=18,rb=15,source='min-repo'))

            for ago in range(2,10):
                for k in layout:
                    add(start-timedelta(days=ago),k)
            write_json(path,dict(machine_records=records))
            def cycle(now, collect):
                forecast(base,now)
                fallback(base,lambda:now,collect)
                settle(base,now)
                return json.loads(path.read_text())

            def first(day):
                self.assertEqual(day,start.date()-timedelta(days=1))
                return {k:{n:(5000,-2000 if n==nums[-1] else 0) for n in nums}
                        for k,nums in layout.items()}

            data=cycle(start,first)
            self.assertEqual(set(data['provisional']['models']),set(layout))
            self.assertEqual(data['machine_records'],records)
            self.assertEqual(data['provisional']['models']['myj6'][0]['number'],layout['myj6'][-1])
            add(start-timedelta(days=1),'mr')
            data['machine_records']=records
            write_json(path,data)
            data=cycle(start.replace(hour=8),lambda _:self.fail('cache should be reused'))
            self.assertEqual(data['forecast']['models']['mr']['status'],'ready')
            self.assertNotIn('mr',data['provisional']['models'])
            data=cycle(start.replace(hour=23,minute=30),lambda _:self.fail('night fetch'))
            answers=data['provisional_answers'][0]['models']
            self.assertEqual(answers['mr']['status'],'replaced')
            self.assertEqual(answers['myj6']['status'],'pending')

            def second(day):
                self.assertEqual(day,start.date())
                return {k:{n:(5000,100) for n in nums} for k,nums in layout.items()}

            data=cycle(start+timedelta(days=1),second)
            answers=data['provisional_answers'][0]['models']
            self.assertEqual(answers['myj6']['status'],'backup')
            self.assertEqual(answers['myj6']['results'][0]['difference'],100)
            self.assertEqual(data['machine_records'],records)
            self.assertEqual(data['provisional']['date'],'2026-12-30')
            top=data['provisional']['models']['myj6'][0]
            self.assertEqual(top['days'],10)
            self.assertEqual(top['number'],layout['myj6'][-1])
            add(start,'myj6',300)
            data['machine_records']=records
            write_json(path,data)
            data=cycle(start+timedelta(days=1,hours=1),lambda _:self.fail('cached'))
            self.assertEqual(data['forecast']['models']['myj6']['status'],'ready')
            self.assertNotIn('myj6',data['provisional']['models'])
            answers=data['provisional_answers'][0]['models']
            self.assertEqual(answers['myj6']['status'],'complete')
            self.assertEqual(answers['myj6']['results'][0]['difference'],300)
            self.assertEqual(answers['neoim']['status'],'backup')

    def test_history_boundaries(self):
        from provisional import URL, supplement
        with TemporaryDirectory() as tmp:
            base=Path(tmp)
            day=datetime(2026,12,30,tzinfo=JST).date()
            cfg=dict(models=[dict(id='mr',name='mr',installations=[
                {'from':None,'until':None,'numbers':[210,211]}])])
            def cache(ago, diff, offset=0):
                source=day-timedelta(days=ago)
                path=base/'history'/'provisional'/str(source+timedelta(days=1))/'pachinavi.json'
                write_json(path,dict(source=URL,date=str(source+timedelta(days=offset)),
                                     models={'mr':{210:[5000,diff],211:[1000,0]}}))
            for ago in [0,1,2,3,90,91]:
                cache(ago,100)
            cache(4,100,1)
            conflict=('mr',day-timedelta(days=3))
            hist={conflict:{210:(5000,-200)}}
            supplement(base,cfg,day,hist)
            self.assertEqual(hist[conflict],{210:(5000,-200)})
            self.assertEqual({(day-d).days for k,d in hist},{2,3,90})
