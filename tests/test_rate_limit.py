"""Regression tests for HTTP 429, with no real server access."""
import json
import io
import unittest
from datetime import datetime, timezone
from email.utils import format_datetime
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from rate_limit import InstagramCooldown, is_rate_limit, retry_after_seconds
from test_cookies import CookieFlowTests, app


class RateLimitTests(unittest.TestCase):
    setUp = CookieFlowTests.setUp

    def test_nested_http_error(self):
        response = HTTPError("https://example.invalid/", 429, "Too Many Requests",
                             {"Retry-After": "7200"}, None)
        wrapped = RuntimeError("extractor failed")
        wrapped.exc_info = (HTTPError, response, None)
        self.assertTrue(is_rate_limit(wrapped))
        self.assertEqual(retry_after_seconds(wrapped, now=10000), 7200)
        with self.assertRaises(app.InstagramRateLimitError) as result:
            self.gui._stop_instagram_rate_limit(wrapped)
        self.assertEqual(result.exception.retry_after, 7200)

    def test_header_date_and_invalid_header(self):
        now = 10000
        target = format_datetime(datetime.fromtimestamp(now + 3600, timezone.utc), usegmt=True)
        error = HTTPError("https://example.invalid/", 429, "Too Many Requests",
                          {"Retry-After": target}, None)
        self.assertEqual(retry_after_seconds(error, now), 3600)
        error.headers["Retry-After"] = "invalid"
        self.assertIsNone(retry_after_seconds(error, now))
        self.assertTrue(is_rate_limit("You have exceeded the rate-limit for accessing posts anonymously"))
        self.assertFalse(is_rate_limit("Video 429 not found"))

    def test_cooldown_persists_and_expires_without_extending(self):
        path = self.folder / "cooldown.json"
        first = InstagramCooldown(path)
        self.assertTrue(first.record(7200, now=10000))
        second = InstagramCooldown(path)
        self.assertEqual(second.remaining(now=10001), 7199)
        self.assertEqual(second.remaining(now=10002), 7198)
        self.assertEqual(second.remaining(now=17200), 0)
        self.assertTrue(second.record(None, now=18000))
        self.assertEqual(second.remaining(now=18000), 0)
        self.assertEqual(json.loads(path.read_text())["until"], 17200)

    def test_no_header_creates_no_timer_or_file(self):
        path = self.folder / "retry_after.json"
        guard = InstagramCooldown(path)
        for delay in (None, 0, -2, float("inf"), float("nan"), True, 10 ** 400):
            self.assertTrue(guard.record(delay, now=10000))
            self.assertEqual(guard.remaining(now=10000), 0)
            self.assertFalse(path.exists())

    def test_short_explicit_delay_not_extended_to_30_minutes(self):
        path = self.folder / "retry_after.json"
        guard = InstagramCooldown(path)
        self.assertTrue(guard.record(12, now=10000))
        self.assertEqual(InstagramCooldown(path).remaining(now=10001), 11)
        self.assertTrue(guard.record(None, now=10002))
        self.assertEqual(guard.remaining(now=10002), 10)
        self.assertEqual(guard.remaining(now=10012), 0)

    def test_legacy_unqualified_cooldown_is_not_reused(self):
        old = self.folder / "instagram_cooldown.json"
        old.write_text(json.dumps({"until": 11800}), encoding="utf-8")
        self.assertEqual(self.gui._instagram_cooldown.remaining(now=10000), 0)
        self.assertTrue(old.exists())

    def test_no_header_stops_current_queue_but_allows_manual_retry(self):
        urls = ["https://www.instagram.com/p/sample/",
                "https://www.instagram.com/reel/second/",
                "https://www.tiktok.com/@sample/video/123"]
        raw = HTTPError(urls[0], 429, "Too Many Requests", {}, None)
        self.gui._try_ytdlp_download.side_effect = [raw, None]
        self.gui._download_instagram_public_fallback = Mock()
        self.gui._brave_bridge = Mock()
        self.gui._download_worker(urls, self.folder, "Automática", app.AUTO_EXTENSION_LABEL, "", True)
        result = next(e.payload for e in self.gui.ui_queue.queue if e.kind == "done")
        self.assertEqual((result["successes"], result["failures"], result["deferred"]), (1, 1, 1))
        self.assertEqual([c.args[0] for c in self.gui._try_ytdlp_download.call_args_list], [urls[0], urls[2]])
        self.gui._download_instagram_public_fallback.assert_not_called()
        self.gui._brave_bridge.session_for.assert_not_called()
        self.assertEqual(self.gui._instagram_cooldown.remaining(), 0)
        self.assertFalse(self.gui._instagram_cooldown.path.exists())
        self.gui.ui_queue.queue.clear()
        self.gui._try_ytdlp_download.reset_mock(side_effect=True)
        self.gui._try_ytdlp_download.return_value = None
        self.gui._download_worker([urls[0]], self.folder, "Automática", app.AUTO_EXTENSION_LABEL, "", True)
        self.gui._try_ytdlp_download.assert_called_once()
        self.assertEqual(self.gui._try_ytdlp_download.call_args.args[0], urls[0])
        result = next(e.payload for e in self.gui.ui_queue.queue if e.kind == "done")
        self.assertEqual((result["successes"], result["failures"], result["deferred"]), (1, 0, 0))

    def test_post_with_extension_session_retry_after_no_header(self):
        # Post URL and explicit session mode; network and sessions are simulated.
        url = "https://www.instagram.com/p/sample/"
        other = "https://www.instagram.com/reel/another/"
        streams = [io.StringIO("# Netscape HTTP Cookie File\n") for _ in range(2)]
        self.gui._brave_bridge = Mock()
        self.gui._brave_bridge.session_for.side_effect = streams
        self.gui._download_instagram_public_fallback = Mock()
        self.gui._try_ytdlp_download.side_effect = [HTTPError(url, 429, "Too Many Requests", {}, None), None]
        self.gui._download_worker([url, other], self.folder, "Automática", app.INSTAGRAM_SESSION_LABEL, "", True)
        result = next(e.payload for e in self.gui.ui_queue.queue if e.kind == "done")
        self.assertEqual((result["successes"], result["failures"], result["deferred"]), (0, 1, 1))
        self.gui._brave_bridge.session_for.assert_called_once_with(url)
        self.assertTrue(streams[0].closed)
        self.assertEqual(self.gui._instagram_cooldown.remaining(), 0)
        self.gui.ui_queue.queue.clear()
        self.gui._download_worker([url], self.folder, "Automática", app.INSTAGRAM_SESSION_LABEL, "", True)
        result = next(e.payload for e in self.gui.ui_queue.queue if e.kind == "done")
        self.assertEqual((result["successes"], result["failures"], result["deferred"]), (1, 0, 0))
        self.assertEqual([c.args[0] for c in self.gui._try_ytdlp_download.call_args_list], [url, url])
        self.assertTrue(streams[1].closed)
        self.gui._download_instagram_public_fallback.assert_not_called()

    def test_mixed_queue_pauses_only_instagram(self):
        urls = ["https://www.instagram.com/reel/first/",
                "https://www.instagram.com/reel/second/",
                "https://www.tiktok.com/@sample/video/123"]
        raw = HTTPError(urls[0], 429, "Too Many Requests", {"Retry-After": "7200"}, None)
        self.gui._try_ytdlp_download.side_effect = [raw, None]
        self.gui._download_instagram_public_fallback = Mock()
        self.gui._brave_bridge = Mock()
        self.gui._download_worker(urls, self.folder, "Automática", app.AUTO_EXTENSION_LABEL, "", True)
        result = next(e.payload for e in self.gui.ui_queue.queue if e.kind == "done")
        self.assertEqual((result["successes"], result["failures"], result["deferred"]), (1, 1, 1))
        self.assertEqual(self.gui._try_ytdlp_download.call_count, 2)
        ig_opts = self.gui._try_ytdlp_download.call_args_list[0].args[1]
        other_opts = self.gui._try_ytdlp_download.call_args_list[1].args[1]
        self.assertEqual(ig_opts["retries"], 0)
        self.assertEqual(ig_opts["extractor_retries"], 0)
        self.assertEqual(ig_opts["fragment_retries"], 0)
        self.assertEqual(ig_opts["concurrent_fragment_downloads"], 1)
        self.assertEqual(other_opts["retries"], 5)
        self.gui._download_instagram_public_fallback.assert_not_called()
        self.gui._brave_bridge.session_for.assert_not_called()

        # New queue, including explicit session, must still honor the deadline.
        self.gui.ui_queue.queue.clear()
        self.gui._try_ytdlp_download.reset_mock()
        self.gui._instagram_cooldown = InstagramCooldown(self.gui._instagram_cooldown.path)
        self.gui._download_worker(urls[:2], self.folder, "Automática", app.INSTAGRAM_SESSION_LABEL, "", True)
        result = next(e.payload for e in self.gui.ui_queue.queue if e.kind == "done")
        self.assertEqual((result["successes"], result["failures"], result["deferred"]), (0, 0, 2))
        self.gui._try_ytdlp_download.assert_not_called()
        self.gui._brave_bridge.session_for.assert_not_called()

    def test_shared_reel_cleans_extra_parameters_before_request(self):
        url = "https://www.instagram.com/reel/sample/?knvt=example%3D%3D&avpt=example%3D%3D"
        clean = "https://www.instagram.com/reel/sample/"
        self.gui._try_ytdlp_download.return_value = None
        self.gui._download_worker([url], self.folder, "Automática", app.AUTO_EXTENSION_LABEL, "", True)
        self.gui._try_ytdlp_download.assert_called_once()
        self.assertEqual(self.gui._try_ytdlp_download.call_args.args[0], clean)
        self.assertEqual(self.gui._strip_tracking_query("https://example.invalid/?knvt=x"), "https://example.invalid/?knvt=x")
        self.assertEqual(self.gui._strip_tracking_query(clean + "?avpt=x&custom=y"), clean + "?custom=y")

    def test_storage_error_keeps_pause_in_memory(self):
        guard = InstagramCooldown(self.folder / "limit.json")
        with patch.object(guard.path.__class__, "mkdir", side_effect=PermissionError):
            self.assertFalse(guard.record(15, now=1000))
        self.assertEqual(guard.remaining(now=1000), 15)


del CookieFlowTests
