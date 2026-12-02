"""Browser launch configuration tests; no saved credentials are read."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from auth import AUTH_STATE_PATH, new_authenticated_page


class AuthTests(unittest.IsolatedAsyncioTestCase):
    async def check_browser_mode(self, expected_headless, **options):
        page = object()
        context = SimpleNamespace(new_page=AsyncMock(return_value=page))
        browser = SimpleNamespace(new_context=AsyncMock(return_value=context))
        chromium = SimpleNamespace(launch=AsyncMock(return_value=browser))
        playwright = SimpleNamespace(chromium=chromium)

        with patch("auth.AUTH_STATE_PATH") as state_path:
            state_path.exists.return_value = True
            state_path.__str__.return_value = str(AUTH_STATE_PATH)
            result = await new_authenticated_page(playwright, **options)

        self.assertEqual(result, (browser, page))
        chromium.launch.assert_awaited_once_with(headless=expected_headless)
        context_options = dict(options)
        context_options.pop("headless", None)
        browser.new_context.assert_awaited_once_with(
            storage_state=str(AUTH_STATE_PATH), **context_options
        )

    async def test_visible_by_default_with_viewport_preserved(self):
        await self.check_browser_mode(
            False, viewport={"width": 3000, "height": 1080}
        )

    async def test_explicit_headless_is_still_supported(self):
        await self.check_browser_mode(True, headless=True)
