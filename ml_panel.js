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
  if(id==='myj6' && report.my6_study){
    html+='<h4>マイ6の候補と順位の比較</h4><p class="small">同じ日の上位3台を比較。候補限定は通常方式の対象台に絞った機械学習、順位合計は両方式の順位を足して小さい順です。</p>';
    for(const [period,title] of [['all','全期間'],['before','20台時'],['after','39台時'],['recent','直近21暦日']]){
      const block=report.my6_study[period];
      if(!block?.days)continue;
      html+='<details><summary>'+title+'（'+safe(block.days)+'日）</summary><p class="small">'+safe(block.first)+' 〜 '+safe(block.last)+'</p>';
      for(const [key,label] of [['normal','通常'],['ml','機械学習'],['restricted','候補限定'],['blend','順位合計']]){
        const a=block[key];
        html+='<p>'+label+'　'+(100*a.hits/a.count).toFixed(1)+'％（'+safe(a.hits)+'/'+safe(a.count)+'台） 平均 '+safe(a.mean)+'枚</p>';
      }
      html+='</details>';
    }
  }
  if(id==='myj6' && report.my6_dedicated){
    html+='<h4>マイ6専用AIと同じ日で比較</h4><p class="small">専用AIはマイ6の実績だけで学習。4方式とも上位3台が揃った日が対象です。</p>';
    for(const [k,title] of [['all','全期間'],['before','20台時'],['after','39台時'],['recent','直近21暦日']]){
      const b=report.my6_dedicated[k];
      if(!b?.days){html+='<p>'+title+'　比較対象なし</p>';continue;}
      html+='<p><b>'+title+' '+safe(b.days)+'日</b>　'+safe(b.first)+' 〜 '+safe(b.last);
      for(const [key,name] of [['normal','通常'],['shared','共通AI'],['dedicated','専用AI（線形）'],['tree','専用AI（勾配ブースティング）']]){
        const a=b[key];
        html+='<br>'+name+'　'+(100*a.hits/a.count).toFixed(1)+'％（'+safe(a.hits)+'/'+safe(a.count)+'台）平均 '+safe(a.mean)+'枚';
      }
      html+='</p>';
    }
    if(report.target===today && report.my6_rankings?.length){
      html+='<details><summary>専用AIの試算を表示</summary>'+report.my6_rankings.map((r,i)=>
        '<p>'+(i+1)+'位　'+safe(r.number)+'番台　プラス推定 '+(100*r.probability).toFixed(1)+'％　推定差枚 '+safe(r.expected_difference)+'枚</p>').join('')+'</details>';
    }
    if(report.target===today && report.tree_rankings?.length){
      html+='<details><summary>勾配ブースティングの試算を表示</summary>'+report.tree_rankings.map((r,i)=>
        '<p>'+(i+1)+'位　'+safe(r.number)+'番台　プラス推定 '+(100*r.probability).toFixed(1)+'％　推定差枚 '+safe(r.expected_difference)+'枚</p>').join('')+'</details>';
    }
    if(report.store_trial?.all?.days){
      html+='<details><summary>店舗傾向を加えた比較</summary><p class="small">マイ6専用の線形モデルに各条件を個別に追加。特日は配置や前日成績との組み合わせを追加します。前日からの連続プラスは設定の据え置きを示すものではありません。</p>';
      for(const [period,title] of [['all','全期間'],['recent','直近21暦日']]){
        const data=report.store_trial[period];
        if(!data.days)continue;
        html+='<h4>'+title+'・比較対象 '+safe(data.days)+'日</h4>';
        for(const [key,label] of [['normal','通常'],['dedicated','専用AI'],['neighbor','隣接台'],['edge','角・角の隣'],['digit','末尾'],['special','特日との組み合わせ'],['repeat','前日のプラス傾向'],['combined','全条件']]){
          const r=data[key];
          html+='<p>'+label+'　'+(100*r.hits/r.count).toFixed(1)+'％　平均 '+safe(r.mean)+'枚</p>';
        }
      }
      html+='</details>';
    }
    if(report.penalty?.normal_all?.days){
      html+='<details><summary>前日＋2,000枚以上の減点テスト</summary><p class="small">順位用の点数から10点減点し、上位3台で比較。推定確率は変えません。</p>';
      for(const [key,label] of [['normal_all','通常・全比較日'],['normal','通常・共通日'],['combined','店舗傾向AI・共通日'],['recent_normal','通常・直近21暦日'],['recent_combined','店舗傾向AI・直近21暦日']]){
        const b=report.penalty[key];
        if(!b?.days)continue;
        html+='<h4>'+label+'（'+safe(b.days)+'日）</h4>';
        for(const [r,name] of [[b.base,'減点前'],[b.penalty,'減点後']]){
          html+='<p>'+name+'　'+safe(r.hits)+'/'+safe(r.count)+'台プラス　平均 '+safe(r.mean)+'枚</p>';
        }
        html+='<p class="small">上位3台の入れ替わり '+safe(b.changed)+'日 ／ 平均差枚の変化 '+safe(b.delta)+'枚</p>';
      }
      html+='</details>';
    }
    for(const [band,title] of [['low','1〜1,000'],['mid','1,001〜2,000'],['high','2,001〜3,000']]){
      const results=report.game_bands?.[band]??(band==='low'?report.short_loss:null);
      if(!results)continue;
      html+='<details><summary>前日'+title+'Gでマイナスだった台</summary><p class="small">翌日に差枚がプラスになった割合。同日の他の台は該当台数に合わせて日ごとに重み付けしています。</p>';
      for(const [key,label] of [['all','全期間'],['before','20台時'],['after','39台時'],['recent','直近21暦日']]){
        const b=results[key];
        if(!b?.low)continue;
        html+='<h4>'+label+'・該当 '+safe(b.matched_days)+'日</h4><p>'+safe(b.low.hits)+'/'+safe(b.low.count)+'台プラス（'+(100*b.low.hits/b.low.count).toFixed(1)+'％） 平均 '+safe(b.low.mean)+'枚</p>';
        if(b.comparison_count===b.low.count)html+='<p>同日の他の台 '+safe(b.other_rate)+'％ 平均 '+safe(b.other_mean)+'枚</p>';
        if(b.swaps)html+='<p>前日差枚が最も低い該当台を通常3位と入れ替えた試算（'+safe(b.swaps)+'日）<br>プラス台数は通常3位が'+safe(b.third.hits)+'台、候補が'+safe(b.candidate.hits)+'台<br>上位3台の1台平均の変化 '+safe(b.top3_delta)+'枚</p>';
      }
      html+='</details>';
    }
    html+='<h4>共通AIの試算</h4>';
  }
  const rows=report.rankings[id]||[];
  if(report.target!==today) return html+'<p>本日分の試算はありません。</p>';
  if(!rows.length) return html+'<p>前日実績または学習履歴が不足しています。</p>';
  html+='<p class="small">差枚がプラスになる推定確率の順。実戦の勝率や設定の確率を表すものではありません。</p>';
  return html+rows.map((r,i)=>'<div class="row"><div class="no">'+(i+1)+'位<br>'+safe(r.number)+'番台</div><div>プラス推定 '+(100*r.probability).toFixed(1)+'％<br>推定差枚 '+safe(r.expected_difference)+'枚</div></div>').join('');
}
