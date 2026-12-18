import json
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from recovery_gate import plan_recovery


class RecoveryGateTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        self.day = '2026-12-18'
        self.snapshot = {'date': self.day, 'snapshot_id': 'saved-forecast',
                         'models': {'myj6': {'status': 'ready'}}}

    def write(self, path, payload):
        target = self.base / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload), encoding='utf-8')

    def morning(self, stamp, event='schedule', upstream=None):
        return plan_recovery(self.base, datetime.fromisoformat(stamp), event,
                             schedule='28 22 * * *', upstream_run=upstream)[0]

    def night(self, stamp='2026-12-19T03:41:00+09:00'):
        return plan_recovery(self.base, datetime.fromisoformat(stamp), 'schedule',
                             schedule='41 18 * * *')[0]

    def write_forecast(self, snapshot=None):
        self.write(f'history/forecasts/{self.day}.json', snapshot or self.snapshot)

    def test_morning_recovery_uses_saved_data_near_the_cutoff(self):
        self.assertEqual(self.morning('2026-12-18T07:28:00+09:00'), 'collect')
        self.assertEqual(self.morning('2026-12-18T08:40:00+09:00'), 'saved')
        self.assertEqual(self.morning('2026-12-17T23:49:59+00:00'), 'saved')
        self.assertEqual(self.morning('2026-12-18T08:50:00+09:00'), 'skip')
        self.assertEqual(self.morning('2026-12-18T12:29:00+09:00'), 'skip')

    def test_complete_morning_is_skipped_but_waiting_models_are_retried(self):
        self.write_forecast()
        self.assertEqual(self.morning('2026-12-18T07:28:00+09:00'), 'skip')
        self.snapshot['models']['neoim'] = {'status': 'waiting_for_results'}
        self.write_forecast()
        self.assertEqual(self.morning('2026-12-18T07:28:00+09:00'), 'collect')

    def test_failure_event_must_be_recent_and_in_same_window(self):
        def failed(stamp):
            return self.morning('2026-12-18T07:28:00+09:00', 'workflow_run',
                                {'run_started_at': stamp})

        self.assertEqual(failed('2026-12-17T22:15:00Z'), 'collect')
        self.assertEqual(failed('2026-12-17T21:30:00Z'), 'skip')
        self.assertEqual(failed('2026-12-17T22:29:00Z'), 'skip')
        self.assertEqual(self.morning('2026-12-18T05:16:00+09:00', 'workflow_run',
                                     {'run_started_at': '2026-12-17T19:41:00Z'}), 'skip')

    def test_overnight_retry_requires_a_saved_candidate(self):
        self.assertEqual(self.night(), 'skip')
        self.snapshot['models']['myj6']['status'] = 'waiting_for_results'
        self.write_forecast()
        self.assertEqual(self.night(), 'skip')
        self.snapshot['models']['myj6']['status'] = 'ready'
        self.write_forecast()
        self.assertEqual(self.night(), 'collect')
        self.assertEqual(self.night('2026-12-19T05:00:00+09:00'), 'skip')

    def test_overnight_matching_snapshot_and_status(self):
        self.write_forecast()
        path = f'history/evaluations/{self.day}.json'
        evaluation = {'date': self.day, 'snapshot_id': self.snapshot['snapshot_id'],
                      'status': 'pending'}
        self.write(path, evaluation)
        self.assertEqual(self.night(), 'collect')
        self.write(path, {**evaluation, 'snapshot_id': 'another', 'status': 'complete'})
        self.assertEqual(self.night(), 'skip')
        self.write(path, {**evaluation, 'status': 'complete'})
        self.assertEqual(self.night(), 'answer')
        self.write('answer_status.json', {**evaluation, 'status': 'complete'})
        self.assertEqual(self.night(), 'skip')

    def test_scheduled_night_failure_after_2330_targets_the_same_day(self):
        self.write_forecast()
        mode, _ = plan_recovery(
            self.base, datetime.fromisoformat('2026-12-18T23:40:00+09:00'), 'workflow_run',
            upstream_run={'run_started_at': '2026-12-18T14:30:00Z'},
        )
        self.assertEqual(mode, 'collect')


if __name__ == '__main__':
    unittest.main()
