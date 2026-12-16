"""Offline regression tests for the macOS browser lifecycle."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

import utils


def session(browser="159", driver="159"):
    result = Mock()
    result.capabilities = {"browserVersion": browser + ".0.1.2",
                           "chrome": {"chromedriverVersion": driver + ".0.1.3 (test)"}}
    result.execute_script.return_value = "Chrome/" + browser
    result.patcher.executable_path = "/fake/chromedriver"
    result.patcher.data_path = "/fake"
    result.patcher.exe_name = "chromedriver"
    return result


class MacVersionTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(utils.sys, "platform", "darwin"))
        self.enterContext(patch.multiple(
            utils, CHROME_MAJOR_VERSION="158", USER_AGENT="Chrome/158",
            PATCHED_DRIVER_PATH="/old", UA_CACHE_DIR=directory,
            UA_CACHE_FILE=str(Path(directory) / "user_agent.json")))
        utils._save_user_agent_cache("Chrome/158", "158")
        self.version = self.enterContext(patch.object(
            utils, "_get_macos_chrome_app_version", return_value="159.0.1.2"))
        self.chrome = self.enterContext(patch.object(utils.uc, "Chrome", side_effect=lambda **kw: session()))

    def test_concurrent_upgrade(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(lambda _: utils.get_webdriver(), range(6)))
        calls = [c.kwargs for c in self.chrome.call_args_list]
        self.assertEqual(len(calls), 6)
        self.assertEqual([c["driver_executable_path"] for c in calls],
                         [None] + ["/fake/chromedriver"] * 5)
        self.assertTrue(all(c["version_main"] == "159" for c in calls))
        self.assertEqual(utils._load_user_agent_cache("159"), "Chrome/159")
        self.assertEqual(utils.get_user_agent(session("158", "158")), "Chrome/158")
        self.assertEqual(utils.USER_AGENT, "Chrome/159")

    def test_patch_update_or_unreadable_bundle(self):
        for version in ("158.0.2.3", "", "invalid"):
            self.version.return_value = version
            self.chrome.side_effect = lambda **kw: session("158", "158")
            utils.get_webdriver()
            self.assertEqual(self.chrome.call_args.kwargs["driver_executable_path"], "/old")

    def test_failed_upgrade_retries(self):
        bad = session(driver="158")
        self.chrome.side_effect = [bad, session()]
        with self.assertLogs(level="ERROR"), self.assertRaisesRegex(RuntimeError, "mismatch"):
            utils.get_webdriver()
        bad.quit.assert_called_once()
        self.assertIsNone(utils.PATCHED_DRIVER_PATH)
        self.assertIsNone(utils.USER_AGENT)
        utils.get_webdriver()
        self.assertIsNone(self.chrome.call_args.kwargs["driver_executable_path"])
        self.assertEqual(utils.USER_AGENT, "Chrome/159")

    def test_startup_without_cache(self):
        utils.CHROME_MAJOR_VERSION = utils.USER_AGENT = utils.PATCHED_DRIVER_PATH = None
        self.assertEqual(utils.get_user_agent(), "Chrome/159")
        self.chrome.assert_called_once()

    def test_non_mac(self):
        with patch.object(utils.sys, "platform", "linux"), patch.object(utils, "_launch_webdriver") as launch:
            self.assertIs(utils.get_webdriver(), launch.return_value)
            self.version.assert_not_called()
