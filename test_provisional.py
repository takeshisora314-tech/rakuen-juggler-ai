import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from datetime import datetime,timedelta
from provisional import run, parse, JST, rank


class BackupTests(unittest.TestCase):
    def test_parse(self):
        row=['1','2,345','−456','0','0']
        self.assertEqual(parse([row],1),{1:(2345,-456)})
        for rows in ([row,row],[],[['1','100','—']]):
            with self.assertRaises(ValueError):
                parse(rows,1)

    def test_isolation(self):
        now=datetime(2026,12,29,7,tzinfo=JST)
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            models=[dict(id=k,name=k,installations=[{'from':None,'until':None,'numbers':[n]}]) for k,n in [('mr',210),('girls',201)]]
            (root/'machines.json').write_text(json.dumps(dict(models=models)))
            rows=[dict(model_id='mr',number=210,date=str(now.date()-timedelta(days=i)),games=3000,difference=-1) for i in range(2,11)]
            forecast=dict(date='2026-12-29',models=dict(mr=dict(status='waiting_for_results'),girls=dict(status='ready')))
            path=root/'data.json'
            path.write_text(json.dumps(dict(forecast=forecast,machine_records=rows)))
            collect=lambda day:{'mr':{210:(800,-200)},'girls':{201:(3000,200)}}
            times=iter([now,now.replace(hour=8,minute=50)])
            run(root,lambda:next(times),collect)
            self.assertNotIn('provisional',json.loads(path.read_text()))
            run(root,lambda:now,collect)
            result=json.loads(path.read_text())
            self.assertEqual(result['machine_records'],rows)
            self.assertEqual(result['forecast'],forecast)
            self.assertEqual(list(result['provisional']['models']),['mr'])
            self.assertEqual(result['provisional']['models']['mr'][0]['number'],210)
            run(root,lambda:now,lambda _:self.fail('should reuse cache'))
            self.assertFalse((root/'history'/'forecasts').exists())

    def test_answers(self):
        from provisional_answers import run as settle
        from collect_sources import write_json
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            day='2026-12-29'
            now=datetime(2026,12,29,23,30,tzinfo=JST)
            folder=root/'history'/'provisional'/day
            models={k:[dict(number=210)] for k in ('mr','girls','late')}
            stamps={k:now.replace(hour=7).isoformat() for k in models}
            stamps['late']=now.replace(hour=8,minute=50).isoformat()
            write_json(folder/'rankings.json',dict(date=day,source='pachinavi',source_date='2026-12-28',models=models,timestamps=stamps))
            write_json(root/'history'/'forecasts'/(day+'.json'),dict(models={'girls':dict(status='ready')}))
            data=root/'data.json'
            write_json(data,dict(machine_records=[],evaluation={'original':True}))
            settle(root,now.replace(hour=22))
            answer=folder/'answers.json'
            self.assertFalse(answer.exists())
            settle(root,now)
            result=json.loads(answer.read_text())['models']
            self.assertEqual(result['girls']['status'],'replaced')
            self.assertNotIn('late',result)
            self.assertEqual(result['mr']['status'],'pending')
            obj=json.loads(data.read_text())
            obj['machine_records']=[dict(date=day,model_id='mr',number=210,games=5000,bb=22,rb=18,difference=800)]
            write_json(data,obj)
            settle(root,now+timedelta(hours=6))
            obj=json.loads(data.read_text())
            self.assertEqual(obj['provisional_answers'][0]['models']['mr']['results'][0]['difference'],800)
            self.assertEqual(obj['evaluation'],{'original':True})
            obj['machine_records']=[]
            write_json(data,obj)
            settle(root,now+timedelta(days=1))
            self.assertEqual(json.loads(answer.read_text())['models']['mr']['status'],'complete')
