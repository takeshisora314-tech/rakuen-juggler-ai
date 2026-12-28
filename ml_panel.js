function shadowHTML(model,report,today) {
  if(!model || !report) return '';
  const id=model.id;
  let html='<h3>機械学習の検証用 · '+safe(model.name)+'</h3><p class="small">対象日 '+safe(report.target)+' ／ '+safe(report.source_days)+'日分のデータ。通常予想には未反映です。</p>';
  const s=report.paired[id];
  if(s){
    html+='<p>同じ営業日の上位3台 · '+safe(s.days)+'日分<br>'+safe(s.first)+' 〜 '+safe(s.last)+'</p>';
    for(const [key,label] of [['normal','通常'],['ml','機械学習']]){
      const a=s[key];
      html+='<p>'+label+'　プラス率 '+(a.hits*100/a.total).toFixed(1)+'％（'+safe(a.hits)+'/'+safe(a.total)+'台）<br>平均差枚 '+safe(a.mean)+'枚</p>';
    }
    html+='<p class="small">機種全体の平均差枚 '+safe(s.all_mean)+'枚。過去の朝予想との再計算比較です。</p>';
  } else html+='<p>比較できる実績がありません。</p>';
  const rows=report.rankings[id]||[];
  if(report.target!==today) return html+'<p>本日分の試算はありません。</p>';
  if(!rows.length) return html+'<p>前日実績または学習履歴が不足しています。</p>';
  html+='<p class="small">差枚がプラスになる推定確率の順。実戦の勝率や設定の確率を表すものではありません。</p>';
  return html+rows.map((r,i)=>'<div class="row"><div class="no">'+(i+1)+'位<br>'+safe(r.number)+'番台</div><div>プラス推定 '+(100*r.probability).toFixed(1)+'％<br>推定差枚 '+safe(r.expected_difference)+'枚</div></div>').join('');
}
