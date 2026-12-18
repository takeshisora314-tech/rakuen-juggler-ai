const REPO = 'takeshisora314-tech/rakuen-juggler-ai';
const PAGES = 'https://takeshisora314-tech.github.io/rakuen-juggler-ai';
const RAW = 'https://raw.githubusercontent.com/' + REPO + '/main';
const ACTIONS = 'https://api.github.com/repos/' + REPO + '/actions';
const COLLECT = '/workflows/collect-test.yml';
const RECOVER = '/workflows/recover-results.yml';
const WORKFLOW_PATHS = ['.github/workflows/collect-test.yml', '.github/workflows/recover-results.yml'];
const ACTIVE = new Set(['queued', 'requested', 'pending', 'waiting', 'in_progress']);
const KEY = /^[A-Za-z0-9_-]{43}$/;
const SECURITY = {
  'Cache-Control': 'no-store',
  'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'",
  'Referrer-Policy': 'no-referrer',
  'X-Content-Type-Options': 'nosniff',
};

function json(body, status = 200) {
  return Response.json(body, {status, headers: SECURITY});
}

function jst(now) {
  return new Date(now + 9 * 3600_000);
}

function dateOf(clock) {
  return clock.toISOString().slice(0, 10);
}

function enabled(env) {
  return typeof env.NAMI_ADMIN_KEY === 'string' && KEY.test(env.NAMI_ADMIN_KEY)
    && typeof env.GITHUB_ACTIONS_TOKEN === 'string' && Boolean(env.GITHUB_ACTIONS_TOKEN.trim());
}

function authorized(request, key) {
  const header = request.headers.get('Authorization') ?? '';
  if (!header.startsWith('Bearer ')) return false;
  const provided = header.slice(7);
  if (!KEY.test(provided)) return false;
  let difference = 0;
  for (let i = 0; i < key.length; i++) difference |= key.charCodeAt(i) ^ provided.charCodeAt(i);
  return difference === 0;
}

async function readJson(url, fetcher, init = {}, missing = false) {
  const response = await fetcher(url, {
    redirect: 'error', signal: AbortSignal.timeout(12_000), cache: 'no-store', ...init,
  });
  if (missing && response.status === 404) return null;
  if (!response.ok) throw new Error('Upstream HTTP ' + response.status);
  return response.json();
}

function githubHeaders(env) {
  return {
    Accept: 'application/vnd.github+json',
    Authorization: 'Bearer ' + env.GITHUB_ACTIONS_TOKEN,
    'Content-Type': 'application/json',
    'User-Agent': 'rakuen-nami-admin',
    'X-GitHub-Api-Version': '2026-03-10',
  };
}

function validRunId(id) {
  return Number.isSafeInteger(id) && id > 0;
}

function runSummary(run) {
  return {id: run.id, status: run.status, conclusion: run.conclusion ?? null,
    url: 'https://github.com/' + REPO + '/actions/runs/' + run.id};
}

async function dispatch(env, fetcher) {
  const headers = githubHeaders(env);
  const list = await Promise.all([COLLECT, RECOVER].map(path =>
    readJson(ACTIONS + path + '/runs?branch=main&per_page=12', fetcher, {headers})));
  if (list.some(group => !Array.isArray(group.workflow_runs))) throw new Error('Invalid run list');
  const active = list.flatMap(group => group.workflow_runs)
    .find(run => validRunId(run.id) && run.head_branch === 'main' && ACTIVE.has(run.status));
  if (active) return {state: 'already_running', run: runSummary(active)};
  const response = await fetcher(ACTIONS + COLLECT + '/dispatches', {
    redirect: 'error', signal: AbortSignal.timeout(15_000), method: 'POST', headers,
    body: JSON.stringify({ref: 'main', return_run_details: true}),
  });
  if (response.status === 204) return {state: 'accepted', run: null};
  if (response.status !== 200) throw new Error('GitHub dispatch HTTP ' + response.status);
  const body = await response.json();
  if (!validRunId(body.workflow_run_id)) return {state: 'accepted', run: null};
  return {state: 'accepted', run: runSummary({id: body.workflow_run_id, status: 'queued'})};
}

async function publishedStatus(fetcher) {
  const result = await Promise.allSettled(['publication_status.json', 'answer_status.json']
    .map(file => readJson(PAGES + '/' + file, fetcher)));
  return {publication: result[0].status === 'fulfilled' ? result[0].value : null,
    answer: result[1].status === 'fulfilled' ? result[1].value : null};
}

export async function handle(request, env, fetcher = fetch) {
  const url = new URL(request.url);
  const method = request.method;
  if (!url.pathname.startsWith('/api/')) {
    if (!['GET', 'HEAD'].includes(method)) return json({error: 'method_not_allowed'}, 405);
    const asset = await env.ASSETS.fetch(request);
    const headers = new Headers(asset.headers);
    for (const [key, value] of Object.entries(SECURITY)) headers.set(key, value);
    return new Response(asset.body, {status: asset.status, headers});
  }
  if (method === 'GET' && url.pathname === '/api/config') return json({enabled: enabled(env)});
  if (method === 'GET' && url.pathname === '/api/status') return json(await publishedStatus(fetcher));
  const recovery = url.pathname === '/api/recovery';
  const runId = url.pathname.match(/^\/api\/runs\/(\d{1,16})$/)?.[1];
  if (!recovery && !runId) return json({error: 'not_found'}, 404);
  if (!enabled(env)) return json({error: 'setup_required'}, 503);
  if (!authorized(request, env.NAMI_ADMIN_KEY)) return json({error: 'login_required'}, 401);
  if (recovery && (method !== 'POST' || request.headers.get('Origin') !== url.origin)) {
    return json({error: 'invalid_request'}, 403);
  }
  try {
    if (recovery) return json(await dispatch(env, fetcher), 202);
    if (method !== 'GET' || !validRunId(Number(runId))) return json({error: 'invalid_request'}, 400);
    const run = await readJson(ACTIONS + '/runs/' + runId, fetcher, {headers: githubHeaders(env)}, true);
    if (!run || run.id !== Number(runId) || run.head_branch !== 'main'
        || !WORKFLOW_PATHS.includes(run.path?.split('@')[0])) return json({error: 'not_found'}, 404);
    return json(runSummary(run));
  } catch {
    return json({error: 'github_unavailable'}, 502);
  }
}

export async function watchdog(event, env, fetcher = fetch, now = Date.now()) {
  const scheduled = event.scheduledTime;
  if (!Number.isFinite(scheduled) || !Number.isFinite(now) || now < scheduled || now - scheduled > 600_000) {
    return {state: 'skipped_stale'};
  }
  const local = jst(now);
  const hour = local.getUTCHours(), minute = local.getUTCMinutes();
  const morning = event.cron === '50 21 * * *' || event.cron === '29 23 * * *';
  const night = event.cron === '42 15,17 * * *';
  if ((!morning && !night) || dateOf(local) !== dateOf(jst(scheduled))
      || (morning && (hour < 6 || hour > 8 || (hour === 8 && minute >= 39)))
      || (night && hour > 2)) return {state: 'skipped_outside_window'};
  if (!enabled(env)) return {state: 'setup_required'};
  const target = dateOf(morning ? local : jst(now - 24 * 3600_000));
  const forecast = await readJson(RAW + '/history/forecasts/' + target + '.json', fetcher, {}, true);
  if (forecast && (forecast.date !== target || !forecast.snapshot_id || !forecast.models)) {
    return {state: 'invalid_forecast_record', target};
  }
  if (morning) {
    if (forecast && !Object.values(forecast.models).some(model => model.status === 'waiting_for_results')) {
      return {state: 'forecast_record_ready', target};
    }
  } else {
    const ready = Object.entries(forecast?.models ?? {}).filter(([, model]) => model.status === 'ready');
    if (!ready.length) return {state: 'no_saved_predictions', target};
    const evaluation = await readJson(RAW + '/history/evaluations/' + target + '.json', fetcher, {}, true);
    if (evaluation?.date === target && evaluation.snapshot_id === forecast.snapshot_id
        && ready.every(([id]) => evaluation.models?.[id]?.status === 'complete')) {
      return {state: 'answer_complete', target};
    }
  }
  return {...await dispatch(env, fetcher), target};
}

export default {
  fetch(request, env) { return handle(request, env); },
  async scheduled(event, env) {
    try {
      console.log(JSON.stringify(await watchdog(event, env)));
    } catch {
      console.error('Recovery status could not be checked');
    }
  },
};
