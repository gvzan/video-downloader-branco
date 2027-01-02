"""RegressÃµes das quatro plataformas com sessÃµes fictÃ­cias."""
import io
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from test_cookies import CookieFlowTests, app

import unittest

class PlatformTests(unittest.TestCase):
    setUp = CookieFlowTests.setUp
    run_worker = CookieFlowTests.run_worker
    def test_all_platforms_public_and_session(self):
        for site, path in (("tiktok.com", "/@sample/video/123"), ("facebook.com", "/watch/?v=123"), ("instagram.com", "/reel/sample/"), ("reddit.com", "/r/test/comments/abc/sample/")):
            for authenticated in (False, True):
                with self.subTest(site=site, authenticated=authenticated):
                    self.url = "https://www." + site + path
                    self.gui._brave_bridge = Mock()
                    stream = io.StringIO("# Netscape HTTP Cookie File\n")
                    self.gui._brave_bridge.session_for.return_value = stream
                    self.gui._instagram_url_variants = Mock(return_value=[self.url])
                    self.gui._download_instagram_public_fallback = Mock(side_effect=app.DownloadError("public unavailable"))
                    self.gui._download_reddit_public_fallback = Mock(side_effect=app.DownloadError("public unavailable"))
                    self.gui._try_ytdlp_download.reset_mock()
                    self.gui._try_ytdlp_download.side_effect = [app.DownloadError("Account authentication is required"), None] if authenticated else [None]
                    self.gui.ui_queue.queue.clear()
                    result = self.run_worker(app.AUTO_EXTENSION_LABEL)
                    self.assertEqual((result["successes"],result["failures"]),(1,0))
                    self.assertEqual(self.gui._try_ytdlp_download.call_count,2 if authenticated else 1)
                    if authenticated:
                        self.gui._brave_bridge.session_for.assert_called_once_with(self.url)
                        self.assertTrue(stream.closed)
                    else:
                        self.gui._brave_bridge.session_for.assert_not_called()

    def test_supported_share_domains(self):
        from brave_bridge import site_for_url
        for host,site in (("vm.tiktok.com","tiktok.com"),("vt.tiktok.com","tiktok.com"),("m.facebook.com","facebook.com"),("fb.watch","facebook.com"),("www.instagram.com","instagram.com"),("redd.it","reddit.com")):
            self.assertEqual(site_for_url("https://"+host+"/sample"),site)
            self.assertIsNone(site_for_url("https://"+host+".example.org/sample"))

    def test_instagram_rate_limit_stops_without_session_or_fallback(self):
        self.url = "https://www.instagram.com/reel/sample/"
        self.gui._brave_bridge = Mock()
        self.gui._download_instagram_public_fallback = Mock()
        self.gui._try_ytdlp_download.side_effect = app.DownloadError(
            "Unable to download webpage: HTTP Error 429: Too Many Requests")
        result = self.run_worker(app.AUTO_EXTENSION_LABEL)
        self.assertEqual((result["successes"], result["failures"]), (0, 1))
        self.gui._try_ytdlp_download.assert_called_once()
        self.gui._download_instagram_public_fallback.assert_not_called()
        self.gui._brave_bridge.session_for.assert_not_called()
        logs = "\n".join(str(e.payload) for e in self.gui.ui_queue.queue if e.kind == "log")
        self.assertIn("Tentativas interrompidas", logs)
        self.assertNotIn("empty media response", logs)

    def test_instagram_graphql_rate_limit_does_not_repeat(self):
        error = HTTPError("https://www.instagram.com/graphql/query", 429, "Too Many Requests", {}, None)
        with patch.object(app.urllib.request, "urlopen", side_effect=error) as request:
            with self.assertRaisesRegex(app.DownloadError, "HTTP 429"):
                self.gui._fetch_instagram_graphql("sample", "123")
            request.assert_called_once()

    def test_instagram_fallback_stops_on_rate_limit(self):
        self.gui._fetch_instagram_graphql = Mock(side_effect=app.DownloadError("HTTP Error 429"))
        with patch.object(app.urllib.request, "urlopen") as request:
            with self.assertRaisesRegex(app.DownloadError, "HTTP 429"):
                self.gui._download_instagram_public_fallback("https://www.instagram.com/reel/sample/", self.folder)
            self.gui._fetch_instagram_graphql.assert_called_once()
            request.assert_not_called()

    def test_rate_limit_detection_does_not_match_video_id(self):
        self.assertFalse(self.gui._is_rate_limit("Video 429 not found"))
        self.assertFalse(self.gui._is_rate_limit("HTTP Error 404"))
        self.assertTrue(self.gui._is_rate_limit("HTTP 429"))
        self.assertTrue(self.gui._is_rate_limit("status code: 429"))

    def test_instagram_explicit_session_skips_public_and_closes_stream(self):
        self.url = "https://www.instagram.com/reel/sample/?igsh=tracking"
        self.gui._brave_bridge = Mock()
        stream = io.StringIO("# Netscape HTTP Cookie File\n")
        self.gui._brave_bridge.session_for.return_value = stream
        self.gui._download_instagram_public_fallback = Mock()
        self.gui._try_ytdlp_download.return_value = None
        result = self.run_worker(app.INSTAGRAM_SESSION_LABEL)
        self.assertEqual((result["successes"], result["failures"]), (1, 0))
        self.gui._brave_bridge.session_for.assert_called_once_with("https://www.instagram.com/reel/sample/")
        self.gui._try_ytdlp_download.assert_called_once()
        self.assertIs(self.gui._try_ytdlp_download.call_args.args[1]["cookiefile"], stream)
        self.assertTrue(stream.closed)
        self.gui._download_instagram_public_fallback.assert_not_called()

    def test_instagram_explicit_session_error_does_not_retry_or_leak(self):
        self.url = "https://www.instagram.com/reel/sample/"
        for error in ("HTTP Error 429: secret_session_value", "private_error secret_session_value"):
            with self.subTest(error=error):
                self.gui.ui_queue.queue.clear()
                self.gui._instagram_cooldown = app.InstagramCooldown(
                    self.folder / ("limit_" + str("429" in error) + ".json"))
                stream = io.StringIO("# Netscape HTTP Cookie File\n")
                self.gui._brave_bridge = Mock()
                self.gui._brave_bridge.session_for.return_value = stream
                self.gui._try_ytdlp_download.reset_mock()
                self.gui._try_ytdlp_download.side_effect = app.DownloadError(error)
                result = self.run_worker(app.INSTAGRAM_SESSION_LABEL)
                self.assertEqual((result["successes"], result["failures"]), (0, 1))
                self.gui._try_ytdlp_download.assert_called_once()
                self.assertTrue(stream.closed)
                logs = "\n".join(str(e.payload) for e in self.gui.ui_queue.queue if e.kind == "log")
                self.assertNotIn("secret_session_value", logs)
                if "429" in error:
                    self.assertIn("HTTP 429", logs)

    def test_instagram_session_choice_persists(self):
        config = self.folder / "prefs.json"
        app.save_cookie_path(config, "", app.INSTAGRAM_SESSION_LABEL)
        self.assertEqual(app.load_cookie_mode(config), app.INSTAGRAM_SESSION_LABEL)

    def test_instagram_session_choice_other_sites_stay_public(self):
        self.url = "https://www.tiktok.com/@sample/video/123"
        self.gui._brave_bridge = Mock()
        self.gui._try_ytdlp_download.return_value = None
        result = self.run_worker(app.INSTAGRAM_SESSION_LABEL)
        self.assertEqual(result["successes"], 1)
        self.gui._brave_bridge.session_for.assert_not_called()
        self.assertNotIn("cookiefile", self.gui._try_ytdlp_download.call_args.args[1])

del CookieFlowTests
