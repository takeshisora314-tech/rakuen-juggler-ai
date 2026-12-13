"""Dated JST cutoff; never relax the validity of historical forecasts."""
import json
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

EXTENDED_FROM = '2026-11-04'
LATE_RETRY_FROM = '2026-12-14'
LATE_RETRY_CUTOFF = time(8, 50)

def morning_deadline(day):
    day = str(day)
    if day >= LATE_RETRY_FROM:
        cutoff = LATE_RETRY_CUTOFF
    else:
        cutoff = time(8, 30) if day >= EXTENDED_FROM else time(7)
    return datetime.combine(datetime.fromisoformat(day).date(), cutoff, ZoneInfo('Asia/Tokyo'))

def before_morning_deadline(moment):
    if moment.tzinfo is None:
        raise ValueError('Timezone-aware timestamp required')
    local = moment.astimezone(ZoneInfo('Asia/Tokyo'))
    return local < morning_deadline(local.date())

def in_morning_window(moment):
    local = moment.astimezone(ZoneInfo('Asia/Tokyo'))
    return local.hour >= 5 and before_morning_deadline(moment)

def needs_late_retry(moment):
    local = moment.astimezone(ZoneInfo('Asia/Tokyo'))
    if str(local.date()) < LATE_RETRY_FROM or not (time(8, 30) <= local.time() < LATE_RETRY_CUTOFF):
        return False
    path = Path('history/forecasts') / f'{local.date()}.json'
    if not path.exists():
        return True
    forecast = json.loads(path.read_text(encoding='utf-8'))
    return any(model['status'] == 'waiting_for_results' for model in forecast['models'].values())
