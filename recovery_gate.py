"""Decide when an existing collection or answer check needs recovery."""
import json
import os
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from morning_window import in_morning_window

JST = ZoneInfo('Asia/Tokyo')


def recovery_window(moment):
    local = moment.astimezone(JST)
    if in_morning_window(local):
        return 'morning', local.date()
    if local.time() >= time(23, 30):
        return 'night', local.date()
    if local.time() < time(4, 30):
        return 'night', local.date() - timedelta(days=1)
    return None


def read_record(path):
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else None


def plan_recovery(base, now, event, schedule='', upstream_run=None):
    if now.tzinfo is None:
        raise ValueError('Recovery time must have a timezone')
    if event == 'workflow_dispatch':
        return 'collect', 'manual recovery'
    window = recovery_window(now)
    if window is None:
        return 'skip', 'outside morning and overnight recovery windows'
    phase, day = window
    if event == 'schedule':
        expected = {'morning': '28 22 * * *', 'night': '41 18 * * *'}
        if schedule != expected[phase]:
            return 'skip', 'delayed beyond the scheduled recovery window'
    elif event == 'workflow_run':
        upstream = upstream_run or {}
        started = datetime.fromisoformat(upstream['run_started_at'].replace('Z', '+00:00'))
        if started.tzinfo is None or not timedelta(0) <= now - started <= timedelta(minutes=45):
            return 'skip', 'the failed run is too old to retry'
        if recovery_window(started) != window:
            return 'skip', 'the failed run belongs to a different recovery window'
    else:
        return 'skip', 'no recovery requested'

    date = str(day)
    history = base / 'history'
    forecast = read_record(history / 'forecasts' / (date + '.json'))
    if forecast is not None and (forecast.get('date') != date or not forecast.get('snapshot_id')):
        return 'skip', 'saved forecast identity could not be verified'
    if phase == 'morning':
        waiting = forecast is None or any(
            item['status'] == 'waiting_for_results' for item in forecast['models'].values()
        )
        if not waiting:
            return 'skip', 'morning forecast already recorded'
        if now.astimezone(JST).time() >= time(8, 40):
            return 'saved', 'retry with stored results close to the morning deadline'
        return 'collect', 'morning forecast still needs results'

    ready = [model for model, item in (forecast or {}).get('models', {}).items()
             if item.get('status') == 'ready']
    if not ready:
        return 'skip', 'no saved morning candidates to settle'
    snapshot_id = forecast['snapshot_id']
    evaluation = read_record(history / 'evaluations' / (date + '.json'))
    if evaluation is None:
        return 'collect', 'answer evaluation is missing'
    if evaluation.get('snapshot_id') != snapshot_id or evaluation.get('date') != date:
        return 'skip', 'saved evaluation references a different forecast or date'
    if evaluation.get('status') != 'complete':
        return 'collect', 'answer evaluation still needs results'
    status = read_record(base / 'answer_status.json')
    if (status is None or status.get('date') != date or status.get('snapshot_id') != snapshot_id
            or status.get('status') != 'complete'):
        return 'answer', 'refresh the published answer status from saved results'
    return 'skip', 'answer evaluation and publication status already complete'


if __name__ == '__main__':
    try:
        event = os.environ['GITHUB_EVENT_NAME']
        upstream = (read_record(Path(os.environ['GITHUB_EVENT_PATH'])).get('workflow_run')
                    if event == 'workflow_run' else None)
        mode, reason = plan_recovery(
            Path.cwd(), datetime.now(JST), event, os.environ.get('RECOVERY_SCHEDULE', ''), upstream,
        )
    except (ValueError, KeyError, AttributeError, TypeError):
        mode, reason = 'skip', 'invalid recovery metadata; leave existing records intact'
    print(reason)
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
        print(f'mode={mode}', file=output)
