const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync('ml_app.html','utf8');
const src=html.match(/<script>([\s\S]*?)<\/script>/)[1];
new vm.Script(src);
const context=vm.createContext({safe:String});
vm.runInContext(src.slice(src.indexOf('function shadowHTML'),src.indexOf('function drawForecast')),context);
const report=vm.runInContext('shadowReport',context);
const model={id:'myj6',name:'マイジャグラー6'};
const render=day=>context.shadowHTML(model,report,day);
assert.match(render(report.target),/上位3台/);
assert.match(render('2000-01-01'),/本日分の試算はありません/);
assert.doesNotMatch(render('2000-01-01'),/プラス推定/);
if(report.rankings.myj6)assert.match(render(report.target),/プラス推定/);
report.rankings.myj6=[];
assert.match(render(report.target),/不足しています/);
console.log('ML preview verified');

if(report.my6_study.all.days)assert.match(render(report.target),/順位合計/);
assert.doesNotMatch(context.shadowHTML({id:'mr',name:'mr'},report,report.target),/順位合計/);

assert.match(render(report.target),/マイ6専用AI/);
assert.doesNotMatch(render('2000-01-01'),/専用AIの試算を表示/);
assert.doesNotMatch(context.shadowHTML({id:'mr',name:'mr'},report,report.target),/マイ6専用AI/);

assert.doesNotMatch(render('2000-01-01'),/勾配ブースティングの試算を表示/);
if(report.tree_rankings.length)assert.match(render(report.target),/勾配ブースティングの試算を表示/);
assert.doesNotMatch(context.shadowHTML({id:'mr',name:'mr'},report,report.target),/勾配ブースティング/);

if(report.store_trial.all.days)assert.match(render(report.target),/店舗傾向を加えた比較/);
assert.doesNotMatch(context.shadowHTML({id:'mr',name:'mr'},report,report.target),/店舗傾向を加えた比較/);

if(report.penalty.normal_all.days)assert.match(render(report.target),/減点テスト/);
assert.doesNotMatch(context.shadowHTML({id:'mr',name:'mr'},report,report.target),/減点テスト/);

assert.match(render(report.target),/前日1〜1,000G/);
assert.doesNotMatch(context.shadowHTML({id:'mr',name:'mr'},report,report.target),/前日1〜1,000G/);

for(const label of ['前日1,001〜2,000G','前日2,001〜3,000G']){
  assert.ok(render(report.target).includes(label));
  assert.ok(!context.shadowHTML({id:'mr',name:'mr'},report,report.target).includes(label));
}
assert.deepStrictEqual(report.game_bands.low,report.short_loss);
