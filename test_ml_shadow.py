import unittest
from datetime import date
from ml_shadow import dataset, predict, event, DAY, normal_picks, evaluate
from forecast_engine import snapshot_id
from pathlib import Path
from tempfile import TemporaryDirectory


class ShadowTests(unittest.TestCase):
    def setUp(self):
        self.target=date(2026,12,28)
        self.cfg={'models':[dict(id='mr',name='mr',installations=[
            dict(numbers=list(range(210,216)), **{'from':None,'until':None})])]}
        self.rows=[dict(date=str(self.target-i*DAY),model_id='mr',number=n,games=4500,
                        difference=200 if (i+n)%3==0 else -100,bb=15,rb=10)
                   for i in range(1,96) for n in range(210,216)]

    def test_future_and_window(self):
        x,y=dataset(self.cfg,self.rows,self.target)
        self.assertEqual(len(y),90)
        self.assertNotIn(self.target,y)
        extra=[dict(self.rows[0],date=str(self.target+i*DAY),difference=9999) for i in (0,1)]
        self.assertEqual((x,y),dataset(self.cfg,self.rows+extra,self.target))
        forecasts,count=predict(x,y,self.target)
        self.assertEqual(count,87*6)
        self.assertEqual(len(forecasts['mr']),6)
        self.assertTrue(all(0<=r['probability']<=1 for r in forecasts['mr']))
        test_day=self.target-10*DAY
        old=predict(x,y,test_day)
        for d in y:
            if d>=test_day:
                y[d]={k:9000 for k in y[d]}
        self.assertEqual(old,predict(x,y,test_day))

    def test_partial_and_invalid(self):
        for rows in (self.rows[1:], [dict(self.rows[0],rb=None)]+self.rows[1:]):
            x,y=dataset(self.cfg,rows,self.target)
            self.assertFalse(predict(x,y,self.target)[0])
        with self.assertRaises(ValueError):
            dataset(self.cfg,self.rows+self.rows[:1],self.target)

    def test_calendar_and_short_loss(self):
        self.assertEqual(event(date(2026,11,11)),dict(five=0,double=1,month_day=1))
        self.assertEqual(event(date(2026,12,25))['five'],1)
        self.assertEqual(event(date(2026,12,22))['double'],1)
        self.rows[0].update(games=800,difference=-500)
        x,_=dataset(self.cfg,self.rows,self.target)
        self.assertEqual(x[self.target]['mr',210]['short_loss'],1)

    def test_no_history_and_one_class(self):
        for rows in (self.rows[:60],[dict(row,difference=100) for row in self.rows]):
            self.assertEqual(predict(*dataset(self.cfg,rows,self.target),self.target),({},0))

    def test_invalid_snapshot(self):
        snap=dict(date=str(self.target),kind='prospective',created_at='2026-12-28T07:00:00+09:00',
            models={'mr':dict(status='ready',latest_source_date='2026-12-27',
                selection=dict(strategy='balanced'),strategies={'balanced':[dict(number=n) for n in (210,211,212)]})})
        snap['snapshot_id']=snapshot_id(snap)
        self.assertEqual(normal_picks(snap,self.target,'mr'),[210,211,212])
        snap['created_at']='2026-12-28T09:00:00+09:00'
        self.assertFalse(normal_picks(snap,self.target,'mr'))
        snap['snapshot_id']=snapshot_id(snap)
        self.assertFalse(normal_picks(snap,self.target,'mr'))


from datetime import date
import unittest
from my6_trial import alternatives, evaluate_days


class My6TrialTests(unittest.TestCase):
    def test_rank_sum(self):
        nums = [1,2,3,4,5]
        item = dict(selection=dict(strategy='balanced'),
                    rankings={'balanced':[dict(number=n) for n in nums]})
        ml = [dict(number=n) for n in [6,4,1,2,3,5]]
        choices = alternatives(item,ml,nums[:3])
        self.assertEqual(choices['restricted'],[4,1,2])
        self.assertEqual(choices['blend'],[1,2,4])
        self.assertEqual(choices['ml'],[6,4,1])
        self.assertIsNone(alternatives(item,ml[:-1],nums[:3]))
        self.assertIsNone(alternatives(item,ml+ml[:1],nums[:3]))
        self.assertIsNone(alternatives(item,ml,[3,2,1]))

    def test_periods(self):
        picks=dict(normal=[1,2,3],ml=[2,3,4],restricted=[2,3,4],blend=[2,3,4])
        truth={1:-300,2:0,3:0,4:300}
        rows=[(date(2026,11,9),20,picks,truth),(date(2026,12,7),39,picks,truth)]
        report=evaluate_days(rows,date(2026,12,28))
        self.assertEqual(report['recent']['days'],1)
        self.assertEqual(report['before']['days'],1)
        self.assertEqual(report['after']['days'],1)
        self.assertEqual(report['all']['normal']['hits'],0)
        self.assertEqual(report['all']['blend']['hits'],2)
        self.assertEqual(report['all']['blend_delta']['mean'],200)

class DedicatedTests(unittest.TestCase):
    def test_isolation_and_minimum(self):
        from ml_shadow import my6_only
        target=date(2026,12,28)
        x,y={},{}
        for i in range(35):
            d=target-i*DAY
            x[d]={('myj5',2201):{'old':999}}
            y[d]={('myj5',2201):999}
            if i<=28:
                for n in range(2201,2211):
                    x[d]['myj6',n]={'unit':n-2200}
                    if i:
                        y[d]['myj6',n]=100 if n%2 else -50
        features,labels=my6_only(x,y)
        self.assertEqual(len(labels),28)
        self.assertEqual(len(features),29)
        self.assertFalse(any(k[0]!='myj6' for v in features.values() for k in v))
        output,count=predict(features,labels,target)
        self.assertEqual(count,280)
        self.assertEqual(list(output),['myj6'])
        y[target-DAY]['myj5',2201]=-999999
        self.assertEqual((output,count),predict(*my6_only(x,y),target))
        del labels[target-DAY]
        self.assertEqual(predict(features,labels,target),({},0))

    def test_matched(self):
        from ml_shadow import dedicated_summary
        target=date(2026,12,28)
        scores=dict(normal=[0,10,-10],shared=[5,5,5],dedicated=[-10,1,3],tree=[1,2,3])
        s=dedicated_summary([(target-22*DAY,39,scores),(target-21*DAY,39,scores)],target)
        self.assertEqual(s['before']['days'],0)
        self.assertEqual(s['after']['dedicated']['hits'],4)
        self.assertEqual(s['all']['normal']['count'],6)
        self.assertEqual(s['recent']['delta']['worse'],1)

        self.assertEqual(s['all']['tree_delta']['better'],2)
        self.assertEqual(s['all']['tree']['hits'],6)

    def test_boosting_chronology(self):
        target=date(2026,12,28)
        x,y={},{}
        for i in range(30):
            d=target-i*DAY
            x[d]={('myj6',n):{'g':n%2} for n in range(2201,2221)}
            y[d]={k:(500 if v['g'] else -500) for k,v in x[d].items()}
        out,count=predict(x,y,target,boosted=True)
        self.assertEqual(count,580)
        rows=out['myj6']
        self.assertEqual(len(rows),20)
        self.assertGreater(rows[0]['probability'],rows[-1]['probability'])
        self.assertGreater(rows[0]['expected_difference'],rows[-1]['expected_difference'])
        y[target]={k:-v for k,v in y[target].items()}
        self.assertEqual((out,count),predict(x,y,target,boosted=True))

class StoreFeatures(unittest.TestCase):
    def test_separate_rows(self):
        from my6_store import parts
        prev={2219:300,2220:500,2221:-1500,2222:-300,2230:600}
        self.assertEqual(parts(2220,prev,1)['neighbor']['adj_mean'],0.2)
        self.assertEqual(parts(2221,prev,1)['neighbor']['adj_mean'],-0.2)
        self.assertEqual(parts(2220,prev,1)['digit']['same_digit'],0.4)
        self.assertEqual(parts(2220,prev,1)['special']['special_edge'],1)
        self.assertEqual(parts(2222,prev,1)['edge']['one_in'],1)

    def test_past_only(self):
        from my6_store import build
        day=date(2026,12,25)
        key=('myj6',2201)
        x={day:{key:{'five':1}}}
        y={day-DAY:{key:1,('myj6',2202):99},day:{key:500}}
        result=build(x,y)
        y[day][key]=-1000
        y[day-DAY]['myj5',2202]=-500
        self.assertEqual(build(x,y),result)
        self.assertEqual(result['combined'][day][key]['special_edge'],1)
        self.assertNotIn('edge',x[day][key])

    def test_consecutive(self):
        from my6_store import transitions
        day=date(2026,12,20)
        key=('myj6',2201)
        rows={day:{key:2000},day+DAY:{key:0},day+3*DAY:{key:3000}}
        summary=transitions(rows,day)
        self.assertEqual(summary['positive']['count'],1)
        self.assertEqual(summary['big_win']['hits'],0)
        self.assertEqual(summary['negative']['count'],0)

class PenaltyTests(unittest.TestCase):
    def test_threshold_and_stability(self):
        from my6_penalty import rerank
        rows=[dict(number=n,score=s,probability=s/100) for n,s in enumerate([60,55,51,50])]
        prior={0:2000,1:1999,2:2001,3:-100}
        self.assertEqual(rerank(rows,prior),([0,1,2],[1,0,3]))
        self.assertEqual(rerank(rows,prior,True),([0,1,2],[1,0,3]))
        self.assertEqual(rows[0]['probability'],0.6)
        del prior[0]
        self.assertIsNone(rerank(rows,prior))

    def test_paired_scoring(self):
        from my6_penalty import report
        d=date(2026,12,27)
        swapped=(([1,2,3],[4,2,3]),{1:-100,2:0,3:100,4:500},[1])
        reordered=(([1,2,3],[2,1,3]),swapped[1],[1])
        r=report({d:swapped,d-DAY:reordered},{d:reordered},d+DAY)
        self.assertEqual(r['normal_all']['days'],2)
        self.assertEqual(r['normal']['days'],1)
        self.assertEqual(r['combined']['changed'],0)
        self.assertEqual(r['normal']['delta'],200)
        self.assertEqual(r['normal']['penalty']['hits'],2)
        self.assertEqual(r['normal']['changes'][0]['removed'],[1])

class ShortLossTests(unittest.TestCase):
    def test_boundaries(self):
        from my6_short_loss import selected
        for g,d,expected in [(0,-1,False),(1,-1,True),(1000,-1,True),(1001,-1,False),(500,0,False)]:
            self.assertEqual(selected(dict(games=g,difference=d)),expected)

    def test_same_dates(self):
        from my6_short_loss import run
        target=date(2026,12,28)
        cfg=dict(models=[dict(id='myj6',name='VI',installations=[
            {'from':'2026-12-25','until':None,'numbers':list(range(2201,2240))}])])
        rows=[dict(date=str(target-i*DAY),model_id='myj6',number=n,games=4000,difference=0,bb=5,rb=8)
              for i in (2,1) for n in range(2201,2240)]
        rows[0].update(games=1000,difference=-100)
        rows[1].update(games=800,difference=-200)
        rows[39]['difference']=1000
        rows[40]['difference']=-100
        picks={target-DAY:[2203,2204,2205]}
        result=run(cfg,rows,target,picks)['after']
        self.assertEqual(result['matched_days'],1)
        self.assertEqual(result['low']['count'],2)
        self.assertEqual(result['lift'],450)
        self.assertEqual(result['candidate']['mean'],-100)
        self.assertEqual(run(cfg,rows[:-1],target,picks)['all']['matched_days'],0)

    def test_matching_weights(self):
        from my6_short_loss import aggregate
        group=aggregate([dict(day='d1',numbers=[1,2],low=[0,100],others=[300],swap=[]),
                         dict(day='d2',numbers=[1],low=[-100],others=[0,0],swap=[])])
        self.assertEqual(group['other_mean'],200)
        self.assertEqual(group['other_rate'],66.7)
        self.assertEqual(group['lift'],-200)


class GameBandTests(unittest.TestCase):
    def test_disjoint_loss_bands(self):
        from my6_short_loss import selected, BANDS
        for games,key in [(0,None),(1,'low'),(1000,'low'),(1001,'mid'),
                          (2000,'mid'),(2001,'high'),(3000,'high'),(3001,None)]:
            for diff in (-1,0,1):
                row=dict(games=games,difference=diff)
                self.assertEqual([k for k,v in BANDS.items() if selected(row,v)],
                                 [key] if key and diff<0 else [])


class CombinedTests(unittest.TestCase):
    def test_exact_rates_and_differences(self):
        from my6_combined import group
        for g,b,d,rate,bucket in [
                (0,0,0,'unplayed','zero'),(1,0,-1,'none','loss'),
                (280,2,-1000,'140','L1000'),(281,2,-999,'160','L500'),
                (320,2,-500,'160','L500'),(321,2,-499,'180','loss'),
                (360,2,499,'180','gain'),(361,2,500,'slow','P500'),
                (8000,50,1000,'160','P1000'),(10,1,2000,'140','P2000')]:
            self.assertEqual(group(dict(games=g,bb=b//2,rb=b-b//2,difference=d)),(rate,bucket))


class BonusMixTests(unittest.TestCase):
    def test_ratio_boundaries(self):
        from my6_combined import mix_keys
        def keys(g,b,r,d):
            return mix_keys(dict(games=g,bb=b,rb=r,difference=d))
        self.assertIn('REG60:loss',keys(700,2,3,-499))
        self.assertIn('BBunder60:gain',keys(1260,5,4,499))
        self.assertIn('equal:zero',keys(280,1,1,0))
        self.assertIn('BB60',keys(1,1,0,1))
        self.assertEqual(keys(701,2,3,-499),[])
        self.assertEqual(keys(700,2,3,-500),[])
        self.assertEqual(keys(700,2,3,500),[])
        self.assertEqual(keys(0,0,0,0),[])


class RegLossLimitTests(unittest.TestCase):
    def test_thresholds_are_inclusive_and_bands_disjoint(self):
        from my6_combined import reg_loss_keys, LIMITS
        def keys(g,d=-499,b=1,r=2):
            return reg_loss_keys(dict(games=g,difference=d,bb=b,rb=r))
        for i,n in enumerate(LIMITS):
            self.assertEqual(keys(3*n),['band_'+str(n)]+list(map(str,LIMITS[i:])))
            self.assertNotIn(str(n),keys(3*n+1))
        self.assertEqual(keys(541),['band_over180'])
        self.assertIn('140',keys(1,-1,0,1))
        for row in [keys(0),keys(300,0),keys(300,-500),keys(300,-2,1,1),keys(300,-1,2,1)]:
            self.assertEqual(row,[])


class LowerRankTests(unittest.TestCase):
    def test_stability_and_boundaries(self):
        from my6_lower import rerank, MODES
        order = list(range(1,14))
        prev = {n:dict(games=500,bb=1,rb=2,difference=-1) for n in order}
        for n in (9,11):
            prev[n]['games']=420
        prev[1]['difference']=prev[4]['difference']=2000
        prev[12].update(games=300,difference=499)
        for m in MODES:
            result=rerank(order,prev,m)
            self.assertEqual(result[:3],[1,2,3])
            self.assertEqual(sorted(result),order)
        self.assertEqual(rerank(order,prev,'within')[3:10],[9,4,5,6,7,8,10])
        self.assertEqual(rerank(order,prev,'reg')[3:10],[9,11,4,5,6,7,8])
        self.assertEqual(rerank(order,prev,'both')[3:10],[9,11,5,6,7,8,10])
        self.assertEqual(rerank(order,prev,'wide_both')[3:10],[9,11,12,5,6,7,8])
