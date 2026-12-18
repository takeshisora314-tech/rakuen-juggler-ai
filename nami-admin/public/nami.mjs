import {classify} from './intent.mjs';

const byId = id => document.getElementById(id);
const hosted = location.hostname !== 'takeshisora314-tech.github.io';
const fmt = new Intl.DateTimeFormat('ja-JP', {
  timeZone: 'Asia/Tokyo', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit',
});
const dateFormat = new Intl.DateTimeFormat('sv-SE', {timeZone: 'Asia/Tokyo'});
const githubRuns = 'https://github.com/takeshisora314-tech/rakuen-juggler-ai/actions/workflows/collect-test.yml';
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
let canRecover = false;

async function get(url, init) {
  const response = await fetch(url, {cache: 'no-store', redirect: 'error', ...init});
  const result = await response.json();
  if (!response.ok) throw new Error(result.error ?? 'unavailable');
  return result;
}

function reply(text) {
  const box = byId('reply');
  box.textContent = text;
  box.hidden = false;
}

function timestamp(value) {
  const time = value ? new Date(value) : null;
  return time && Number.isFinite(time.getTime()) ? '（' + fmt.format(time) + '確認）' : '';
}

function renderPublication(status) {
  if (!status) return '公開記録を取得できませんでした';
  const today = dateFormat.format(new Date());
  if (status.date !== today) return '今日の公開記録は未確認';
  if (status.status === 'available' && status.snapshot_id && status.ready_models?.length) {
    const models = status.ready_models.includes('myj6') ? 'マイ6を含む' : 'マイ6は未公開／';
    return models + status.ready_models.length + '機種の公開を確認' + timestamp(status.first_observed_at);
  }
  if (status.status === 'available') return '公開できた機種は未確認';
  return status.status === 'unreachable' ? '公開先に接続できませんでした' : '今日の公開は未確認';
}

function renderAnswer(status) {
  if (!status?.date) return '照合記録を取得できませんでした';
  const prefix = status.date.slice(5).replace('-', '/') + '分 ';
  if (status.status === 'complete') return prefix + '完了' + timestamp(status.checked_at);
  if (status.status === 'missing_forecast') return prefix + '朝予想の保存なし';
  if (Number.isSafeInteger(status.pending_models) && status.pending_models > 0) {
    return prefix + status.pending_models + '機種が実績待ち';
  }
  return prefix + '完了を確認できていません';
}

async function refresh() {
  const button = byId('refresh');
  button.disabled = true;
  let status;
  try {
    if (hosted) {
      status = await get('/api/status');
    } else {
      const outcomes = await Promise.allSettled(
        ['../../publication_status.json', '../../answer_status.json'].map(url => get(url))
      );
      status = {publication: outcomes[0].value, answer: outcomes[1].value};
    }
  } catch {
    status = {};
  } finally {
    button.disabled = false;
  }
  byId('publication').textContent = renderPublication(status.publication);
  byId('answer').textContent = renderAnswer(status.answer);
}

function showRun(run) {
  const link = byId('run-link');
  link.href = run?.id ? 'https://github.com/takeshisora314-tech/rakuen-juggler-ai/actions/runs/' + run.id : githubRuns;
  link.hidden = false;
}

async function followRun(id, headers) {
  for (let attempt = 0; attempt < 35; attempt++) {
    await wait(12_000);
    const run = await get('/api/runs/' + id, {headers});
    if (run.status !== 'completed') continue;
    await refresh();
    const status = run.conclusion === 'success'
      ? 'GitHubの再実行が完了。公開と答え合わせの結果は上の運用状況で確認できるよ。'
      : '再実行で復旧を確認できなかったよ。GitHubの実行記録を開くと詳細を確認できる。';
    reply(status);
    return;
  }
  reply('まだ処理が続いてるよ。実行記録から続きを確認できる。');
}

byId('refresh').addEventListener('click', refresh);
byId('request-form').addEventListener('submit', async event => {
  event.preventDefault();
  const intent = classify(byId('request').value);
  byId('review-link').hidden = intent !== 'review';
  byId('operator-form').hidden = intent !== 'recover' || !canRecover;
  const note = byId('access-note');
  note.hidden = true;
  if (intent === 'review') {
    reply('予想ロジックを変えるときは、変更点とテスト結果をGitHubの変更案で確認してね。');
  } else if (intent === 'recover') {
    if (canRecover) {
      reply('前日実績の再取得と、保存済み予想の照合を再実行できるよ。');
      byId('operator-key').focus();
    } else {
      note.textContent = '再取得は管理用の接続が完了すると使えるよ。';
      note.hidden = false;
      reply('今確認できる公開状況と答え合わせを表示したよ。');
      await refresh();
    }
  } else {
    await refresh();
    reply('運用状況を確認したよ。再取得したいときは「再取得して」と頼んでね。');
  }
});

byId('operator-form').addEventListener('submit', async event => {
  event.preventDefault();
  const button = byId('recover');
  if (button.disabled || !canRecover) return;
  const field = byId('operator-key');
  const headers = {Authorization: 'Bearer ' + field.value.trim()};
  field.value = '';
  button.disabled = true;
  byId('run-link').hidden = true;
  let accepted = false;
  try {
    const result = await get('/api/recovery', {method: 'POST', headers});
    accepted = true;
    showRun(result.run);
    reply(result.state === 'already_running' ? 'すでに動いている実行を確認してるよ。'
      : 'GitHubが再実行を受け付けたよ。復旧したかは結果を確認するね。');
    if (result.run?.id) await followRun(result.run.id, headers);
  } catch (error) {
    if (accepted) {
      reply('再実行は受理されたよ。続きはGitHubの実行記録で確認できる。');
    } else {
      reply(error.message === 'login_required' ? '管理者キーを確認してね。'
        : 'GitHubの受付結果を確認できなかったよ。実行記録を確認してね。');
      if (error.message !== 'login_required') showRun(null);
    }
  } finally {
    button.disabled = false;
  }
});

if (hosted) {
  get('/api/config').then(config => { canRecover = config.enabled === true; }).catch(() => {});
}
refresh();
