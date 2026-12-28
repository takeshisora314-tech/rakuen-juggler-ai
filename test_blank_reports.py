"""Offline regression tests for blank daily reports, with simulated browser I/O."""
import sys
import unittest
from datetime import date
from unittest.mock import AsyncMock, MagicMock, patch

import collect_machines as cm


class BlankReportTests(unittest.IsolatedAsyncioTestCase):
    async def collect(self, second, status=200, archived=False, redirect=False):
        api = MagicMock()
        api.TimeoutError = TimeoutError
        driver = api.async_playwright.return_value.__aenter__.return_value
        browser = AsyncMock()
        driver.chromium.launch = AsyncMock(return_value=browser)
        page = MagicMock()
        browser.new_page.return_value = page
        page.wait_for_function = AsyncMock()
        page.title = AsyncMock(return_value='')
        index = cm.SOURCES['min-repo']
        report = cm.ORIGIN + '/123/'
        machine = report + '?kishu=test'
        label = '12/25(金)'
        self.result = dict(records=[], models={})
        self.calls = []
        nums = list(range(2101,2139)) + [3501]

        def response(url, body, code=200):
            page.url = url
            page.body = body
            r = MagicMock(status=code)
            r.text = AsyncMock(return_value=body)
            return r

        async def click(_, url):
            self.calls.append(url)
            if url == machine:
                return response(url, 'table')
            return response(url, '') if len(self.calls)==1 else response(url, second, status)

        def locator(selector):
            node = AsyncMock()
            if selector == 'body':
                node.inner_text.return_value = page.body
            elif selector == 'h1':
                node.inner_text.return_value = cm.STORE if page.url == index else label + cm.STORE
            elif selector == 'a[href]':
                node.evaluate_all.return_value = ([dict(text=label, href=report)] if page.url == index
                                                  else [dict(text='test', href=machine)])
            elif selector == 'table':
                node.evaluate_all.return_value = [[cm.HEADERS] + [
                    [str(n),'10','100','-','1','0','-','-','-'] for n in nums]]
            else:
                raise AssertionError(selector)
            return node

        page.locator.side_effect = locator
        async def navigate(url, **kw):
            if url == index:
                return response(index, 'index')
            self.assertEqual(url, machine)
            return response(report if redirect else url, 'table')
        page.goto = AsyncMock(side_effect=navigate)
        page.go_back = AsyncMock(side_effect=lambda **kw: response(index, 'index'))
        model = dict(model_id='neoim', name='test', numbers=nums)
        policy = MagicMock()
        policy.crawl_delay.return_value = 1
        with (patch.dict(sys.modules, {'playwright.async_api':api}),
              patch.object(cm, 'robots_policy', return_value=policy),
              patch.object(cm, 'follow_public_link', click),
              patch.object(cm, 'layout_on', return_value=[model]),
              patch.object(cm.asyncio, 'sleep', new_callable=AsyncMock)):
            try:
                prior = [dict(model_id='neoim', date='2026-12-24', source='min-repo',
                              source_url=cm.ORIGIN+'/122/?kishu=test')] if archived else []
                await cm.scrape({}, date(2026,12,26), self.result, prior)
            finally:
                browser.close.assert_awaited_once()
                page.go_back.assert_awaited_once()

    async def test_second_read_recovers(self):
        await self.collect('report')
        self.assertEqual(self.calls[0], self.calls[1])
        self.assertEqual(self.result['models']['neoim']['status'], 'complete')
        self.assertEqual([r['number'] for r in self.result['records']], list(range(2101,2139))+[3501])

    async def test_second_blank_stops(self):
        with self.assertRaisesRegex(TimeoutError, 'Empty document'):
            await self.collect('')
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.result['records'], [])
        self.assertEqual(self.result['diagnostic']['document']['reload_bytes'], 0)

    async def test_access_denied_stops(self):
        with self.assertRaises(PermissionError):
            await self.collect('', 403)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.result['records'], [])

    async def test_challenge_stops(self):
        with self.assertRaises(PermissionError):
            await self.collect('Verify you are human')
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.result['records'], [])

    async def test_blank_report_recovers_verified_table(self):
        await self.collect('', archived=True)
        self.assertEqual(self.result['empty_report_dates'], ['2026-12-25'])
        self.assertEqual(self.result['models']['neoim']['status'], 'complete')
        self.assertEqual(len(self.result['records']),39)
        self.assertEqual(self.result['records'][0]['source_url'],cm.ORIGIN+'/123/?kishu=test')

    async def test_redirect_does_not_add_rows(self):
        await self.collect('', archived=True, redirect=True)
        self.assertEqual(self.result['records'], [])

    async def test_denial_never_uses_cached_queries(self):
        with self.assertRaises(PermissionError):
            await self.collect('', 403, archived=True)
        self.assertEqual(self.result['records'], [])
