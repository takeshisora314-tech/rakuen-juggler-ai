import json
import unittest
from datetime import datetime,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from collect_sources import write_json
from check_publication import observe
from forecast_engine import make_forecast, save_snapshot
from paired_fallback import run
from provisional import JST


class PairedTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,29,8,45,tzinfo=JST)
        self.cfg=dict(models=[dict(id='mr',name='Mr',installations=[
            {'from':None,'until':None,'numbers':[210,211,212,213]}])])

    def test_observe(self):
        day='2026-12-29'
        forecast=dict(date=day,display_status='waiting_for_results',models={'mr':dict(status='waiting_for_results')})
        p=dict(date=day,source_date='2026-12-28',source='pachinavi',timestamps={'mr':self.now.isoformat()},
               models={'mr':[dict(number=210)]})
        data=dict(forecast=forecast,provisional=p)
        first=observe(self.cfg,data,self.now)
        self.assertTrue(first['coverage']['mr']['on_time'])
        late=self.now+timedelta(minutes=5)
        self.assertFalse(observe(self.cfg,data,late,first)['require_attention'])
        self.assertTrue(observe(self.cfg,data,late)['require_attention'])
        p['models']['mr'][0]['number']=211
        self.assertTrue(observe(self.cfg,data,late,first)['require_attention'])
        p['source_date']=day
        self.assertEqual(observe(self.cfg,data,late)['coverage']['mr']['mode'],'missing')

    def test_compare(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            day=str(self.now.date())
            write_json(root/'machines.json', self.cfg)
            rows=[dict(number=n,date=str(self.now.date()-timedelta(days=i)),model_id='mr',
                       games=5000,bb=20,rb=15,difference=-100 if n==210 else 100)
                  for i in range(1,11) for n in range(210,214)]
            write_json(root/'data.json',dict(machine_records=rows))
            snap=make_forecast(self.cfg,rows,day,created_at=self.now.isoformat())
            save_snapshot(root/'history'/'forecasts'/(day+'.json'),snap)
            run(root,self.now)
            saved=root/'history'/'paired-fallback'/(day+'.json')
            self.assertTrue(saved.exists())
            later=self.now+timedelta(days=1)
            self.assertEqual(run(root,later)['saved'],{})
            rows.extend(dict(rows[0],date=day,number=n,difference=0) for n in range(210,214))
            write_json(root/'data.json',dict(machine_records=rows))
            report=run(root,later)
            self.assertEqual(report['saved']['mr']['normal']['total'],3)
            self.assertEqual(report['saved']['mr']['fallback']['hits'],0)
            self.assertEqual(report['replay'],{})
            saved.unlink()
            self.assertEqual(run(root,later)['replay']['mr']['days'],1)
