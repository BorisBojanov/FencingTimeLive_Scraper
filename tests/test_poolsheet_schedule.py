"""Offline browser regressions: python3.14 -m unittest discover -s tests -v."""

import unittest
from unittest.mock import patch

from playwright.async_api import async_playwright

import Poolsheet_FencingTimeLive_CSV_script as scraper


class ScheduleTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.playwright = await async_playwright().start()
        self.addAsyncCleanup(self.playwright.stop)
        self.browser = await self.playwright.chromium.launch()
        self.addAsyncCleanup(self.browser.close)
        self.page = await self.browser.new_page()
        self.url = f"{scraper.BASE_URL}/tournaments/eventSchedule/test#today"

    async def serve(self, body, status=200):
        async def respond(route):
            await route.fulfill(status=status, content_type="text/html", body=body)

        await self.page.route("**/*", respond)

    async def test_http_errors_fail_before_selector_waits(self):
        for status in (401, 403, 404, 500):
            with self.subTest(status=status):
                await self.page.unroute("**/*")
                await self.serve("<title>Error</title>", status)
                expected = "login.py" if status == 401 else f"HTTP {status}"
                with self.assertRaisesRegex(RuntimeError, expected):
                    await scraper.fetch_tournament_name(
                        self.page,
                        self.url.replace("#today", f"?status={status}#today"),
                    )

    async def test_login_redirect_requests_session_refresh(self):
        async def respond(route):
            if "/account/login" in route.request.url:
                await route.fulfill(body="<title>Log in</title>")
            else:
                await route.fulfill(
                    status=302, headers={"Location": "/account/login"}
                )

        await self.page.route("**/*", respond)
        with self.assertRaisesRegex(RuntimeError, "login.py"):
            await scraper.fetch_tournament_name(self.page, self.url)

    async def test_hidden_header_and_rows_with_extra_classes(self):
        await self.serve("""
            <div class="tournName desktop extra" hidden> Test Cup </div>
            <table hidden>
                <tr><th>Schedule</th></tr>
                <tr class="extra clickable-row" data-href="/events/one"></tr>
                <tr class="clickable-row" data-href="/events/two"></tr>
                <tr class="clickable-row" data-href=""></tr>
                <tr data-href="/not-an-event"></tr>
            </table>
        """)
        name = await scraper.fetch_tournament_name(self.page, self.url)
        self.assertEqual(name, "Test Cup")
        self.assertEqual(
            await scraper.fetch_event_links(self.page),
            ["/events/one", "/events/two"],
        )

    async def test_missing_header_reports_unexpected_page(self):
        await self.serve("<title>Access challenge</title>")
        with patch.object(scraper, "SCHEDULE_TIMEOUT_MS", 100):
            with self.assertRaisesRegex(RuntimeError, "Access challenge"):
                await scraper.fetch_tournament_name(self.page, self.url)

    async def test_empty_header_is_not_unknown_tournament(self):
        await self.serve('<div class="tournName"> </div>')
        with self.assertRaisesRegex(RuntimeError, "header is empty"):
            await scraper.fetch_tournament_name(self.page, self.url)

    async def test_missing_events_reports_empty_schedule(self):
        await self.serve('<div class="tournName">Empty Cup</div>')
        await scraper.fetch_tournament_name(self.page, self.url)
        with patch.object(scraper, "SCHEDULE_TIMEOUT_MS", 100):
            with self.assertRaisesRegex(RuntimeError, "No event rows"):
                await scraper.fetch_event_links(self.page)

    async def test_schedule_is_only_requested_once(self):
        requests = []

        async def respond(route):
            requests.append(route.request.url)
            if "/events/" in route.request.url:
                body = "<title>Event without pools</title>"
            else:
                body = """
                    <div class="tournName">Test Cup</div>
                    <table><tr class="clickable-row"
                        data-href="/events/one"></tr></table>
                """
            await route.fulfill(content_type="text/html", body=body)

        await self.page.route("**/*", respond)
        with patch.object(scraper, "save_to_two_csvs") as save:
            await scraper.scrape_tournament(self.page, self.url)
        self.assertEqual(
            sum("/tournaments/eventSchedule/" in url for url in requests), 1
        )
        save.assert_called_once_with([], [], "Test Cup")


if __name__ == "__main__":
    unittest.main()
