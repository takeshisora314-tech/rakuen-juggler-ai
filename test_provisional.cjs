const fs=require('fs'),vm=require('vm'),assert=require('node:assert');
const src=fs.readFileSync('index.html','utf8');
const ctx=vm.createContext({Date,Intl,DATA:{},safe:String});
vm.runInContext(src.slice(src.indexOf('function todayJST'),src.indexOf('function activeModels'))+src.slice(src.indexOf('function provisionalHTML'),src.indexOf('function drawForecast')),ctx);
let day=ctx.todayJST();
ctx.DATA.provisional={date:day,source:'pachinavi',source_date:ctx.todayJST(new Date(Date.now()-86400000)),models:{mr:[{number:210,games:800,difference:-200}]}};
let display=status=>ctx.provisionalHTML({id:'mr'},{date:day},{status});
assert.match(display('waiting_for_results'),/210番台/);
assert.equal(display('ready'),'');
ctx.DATA.provisional.date='2000-01-01';
assert.equal(display('waiting_for_results'),'');

ctx.DATA.provisional_answers=[{date:day,models:{mr:{status:'pending',results:[10,0,-1,null].map((difference,i)=>({number:210+i,difference}))}}}];
assert.match(ctx.provisionalResults('mr'),/33.3％（1\/3台）・平均差枚 3枚/);
assert.match(ctx.provisionalResults('mr'),/実績待ち（0\/1台）/);
assert.equal(ctx.provisionalResults('girls'),'');
ctx.DATA.provisional_answers[0].models.mr={status:'replaced'};
assert.doesNotMatch(ctx.provisionalResults('mr'),/的中率/);

ctx.DATA.provisional_answers[0].models.mr={status:'backup',results:[
 {number:210,difference:100,source:'pachinavi'}, {number:211,difference:-100,source:'min-repo'}]};
assert.match(ctx.provisionalResults('mr'),/50.0％/);
assert.match(ctx.provisionalResults('mr'),/100枚（パチナビ）/);
assert.match(ctx.provisionalResults('mr'),/-100枚（みんレポ）/);

ctx.DATA.pairedFallback={as_of:day,saved:{mr:{first:day,last:day,days:1,normal:{hits:1,total:3,mean:20},fallback:{hits:2,total:3,mean:50}}}};
assert.match(ctx.pairedFallbackHTML('mr'),/66.7％/);
assert.match(ctx.pairedFallbackHTML('mr'),/33.3％/);

ctx.DATA.pairedFallback.as_of='2100-01-01';
assert.equal(ctx.pairedFallbackHTML('mr'),'');
