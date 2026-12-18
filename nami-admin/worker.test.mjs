import assert from 'node:assert/strict';
import test from 'node:test';
import {handle, watchdog} from './worker.mjs';
import {classify} from './public/intent.mjs';

const origin = 'https://nami.example';
const env = {NAMI_ADMIN_KEY: 'n'.repeat(43), GITHUB_ACTIONS_TOKEN: 'server-only'};
const activeRun = {id: 43, status: 'in_progress', head_branch: 'main'};
const empty = {workflow_runs: []};
const path = '.github/workflows/collect-test.yml';

function request(resource, key = env.NAMI_ADMIN_KEY, method = 'GET', site = origin) {
  const headers = {Origin: site};
  if (key) headers.Authorization = 'Bearer ' + key;
  return new Request(origin + resource, {method, headers});
}

const unexpected = () => assert.fail('Unexpected external request');

test('recovery requires configured secrets, a valid key, POST and the same origin', async () => {
  assert.equal((await handle(request('/api/recovery', '', 'POST'), {}, unexpected)).status, 503);
  assert.equal((await handle(request('/api/recovery', 'x'.repeat(43), 'POST'), env, unexpected)).status, 401);
  assert.equal((await handle(request('/api/recovery', env.NAMI_ADMIN_KEY, 'GET'), env, unexpected)).status, 403);
  assert.equal((await handle(request('/api/recovery', env.NAMI_ADMIN_KEY, 'POST', 'https://other.example'), env, unexpected)).status, 403);
});

test('manual recovery dispatches only the existing collection workflow and returns its run', async () => {
  const calls = [];
  const response = await handle(request('/api/recovery', env.NAMI_ADMIN_KEY, 'POST'), env, (url, init) => {
    calls.push(url);
    assert.equal(init.headers.Authorization, 'Bearer server-only');
    if (url.endsWith('/dispatches')) {
      assert.match(url, /\/workflows\/collect-test\.yml\/dispatches$/);
      assert.equal(init.method, 'POST');
      assert.deepEqual(JSON.parse(init.body), {ref: 'main', return_run_details: true});
      return Response.json({workflow_run_id: 48});
    }
    return Response.json(empty);
  });
  assert.equal(response.status, 202);
  assert.equal((await response.json()).run.id, 48);
  assert.equal(calls.length, 3);
});

test('manual recovery follows an already active run', async () => {
  const response = await handle(request('/api/recovery', env.NAMI_ADMIN_KEY, 'POST'), env, url => {
    assert.doesNotMatch(url, /dispatches/);
    return Response.json({workflow_runs: [activeRun]});
  });
  const result = await response.json();
  assert.equal(result.state, 'already_running');
  assert.equal(result.run.status, 'in_progress');
});

test('run lookup permits only existing collection or recovery runs on main', async () => {
  const fetcher = proposed => () => Response.json({id: 43, ...proposed});
  const target = request('/api/runs/43');
  assert.equal((await handle(target, env, fetcher({path: '.github/workflows/other.yml', head_branch: 'main'}))).status, 404);
  assert.equal((await handle(target, env, fetcher({path, head_branch: 'testing'}))).status, 404);
  const response = await handle(target, env, fetcher({path: path + '@refs/heads/main', head_branch: 'main', status: 'completed', conclusion: 'success'}));
  assert.deepEqual(await response.json(), {id: 43, status: 'completed', conclusion: 'success',
    url: 'https://github.com/takeshisora314-tech/rakuen-juggler-ai/actions/runs/43'});
});

test('published status keeps the available evidence when one endpoint fails', async () => {
  const response = await handle(request('/api/status', ''), {}, url =>
    url.endsWith('/answer_status.json') ? Response.json({status: 'complete'}) : new Response(null, {status: 503}));
  assert.deepEqual(await response.json(), {publication: null, answer: {status: 'complete'}});
});

const at = iso => Date.parse(iso);
const morningTime = at('2026-12-17T21:50:00Z');
const morning = {scheduledTime: morningTime, cron: '50 21 * * *'};
const nightTime = at('2026-12-18T15:42:00Z');
const night = {scheduledTime: nightTime, cron: '42 15,17 * * *'};
const snapshot = {date: '2026-12-18', snapshot_id: 'fixture', models: {myj6: {status: 'ready'}}};

test('scheduled recovery verifies records before starting and ignores stale jobs', async () => {
  assert.equal((await watchdog(morning, env, unexpected, morningTime + 11 * 60_000)).state, 'skipped_stale');
  assert.equal((await watchdog(morning, {}, unexpected, morningTime)).state, 'setup_required');
  const ready = await watchdog(morning, env, url => {
    assert.match(url, /forecasts\/2026-12-18\.json$/);
    return Response.json(snapshot);
  }, morningTime);
  assert.equal(ready.state, 'forecast_record_ready');
  const missing = await watchdog(morning, env, url => {
    if (url.includes('/forecasts/')) return new Response(null, {status: 404});
    if (url.endsWith('/dispatches')) return new Response(null, {status: 204});
    return Response.json(empty);
  }, morningTime);
  assert.deepEqual(missing, {state: 'accepted', run: null, target: '2026-12-18'});
});

test('night watchdog checks the previous JST date and the exact saved forecast', async () => {
  const complete = await watchdog(night, env, url => {
    if (url.includes('/forecasts/')) return Response.json(snapshot);
    assert.match(url, /evaluations\/2026-12-18\.json$/);
    return Response.json({...snapshot, models: {myj6: {status: 'complete'}}});
  }, nightTime);
  assert.equal(complete.state, 'answer_complete');
  const replacement = await watchdog(night, env, url => {
    if (url.includes('/forecasts/')) return Response.json(snapshot);
    if (url.includes('/evaluations/')) return Response.json({...snapshot, snapshot_id: 'wrong'});
    if (url.endsWith('/dispatches')) return Response.json({workflow_run_id: 88});
    return Response.json(empty);
  }, nightTime);
  assert.equal(replacement.run.id, 88);
});

test('a recovery request is distinguished from status-only or logic changes', () => {
  assert.equal(classify('今朝の予想が出てないから直して'), 'recover');
  assert.equal(classify('夕方でも再取得しないで、確認だけして'), 'status');
  assert.equal(classify('朝予想は出た？'), 'status');
  assert.equal(classify('予想ロジックを直して'), 'review');
});
