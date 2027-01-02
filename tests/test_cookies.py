"""Testes determinísticos do fluxo; não acessam navegador, rede ou cookies reais."""
import importlib.util
import io
import queue
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Simula dependências somente quando não estão instaladas; não cria uma janela.
if importlib.util.find_spec("customtkinter") is None:
    sys.modules["customtkinter"] = types.SimpleNamespace(CTk=object)
if importlib.util.find_spec("yt_dlp") is None:
    class DownloadError(Exception):
        pass
    class CookieLoadError(Exception):
        pass
    sys.modules["yt_dlp"] = types.ModuleType("yt_dlp")
    sys.modules["yt_dlp.utils"] = types.SimpleNamespace(DownloadError=DownloadError)
    sys.modules["yt_dlp.cookies"] = types.SimpleNamespace(CookieLoadError=CookieLoadError)

import video_downloader_gui as app


class CookieFlowTests(unittest.TestCase):
    def setUp(self):
        self.gui = object.__new__(app.VideoDownloaderApp)
        self.gui.ui_queue = queue.Queue()
        self.gui.cancel_event = threading.Event()
        self.gui._warn_if_chromium_running = Mock()
        self.gui._try_ytdlp_download = Mock()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.gui._instagram_cooldown = app.InstagramCooldown(self.folder / "instagram_retry_after.json")
        self.url = "https://example.com/authorized-video.mp4"

    def run_worker(self, mode="Brave (feche antes)", profile="", file=""):
        self.gui._download_worker([self.url], self.folder, "Automática", mode, file, True, profile)
        events = list(self.gui.ui_queue.queue)
        return next(e.payload for e in events if e.kind == "done")

    def test_brave_profile(self):
        self.assertEqual(self.run_worker(profile="Profile 1")["successes"], 1)
        self.assertEqual(self.gui._try_ytdlp_download.call_args.args[1]["cookiesfrombrowser"], ("brave", "Profile 1"))

    def test_brave_default(self):
        self.run_worker()
        self.assertEqual(self.gui._try_ytdlp_download.call_args.args[1]["cookiesfrombrowser"], ("brave",))

    def test_locked_database_retries_public(self):
        self.gui._try_ytdlp_download.side_effect = [app.DownloadError("Could not copy Chrome cookie database"), None]
        self.assertEqual(self.run_worker()["successes"], 1)
        calls = self.gui._try_ytdlp_download.call_args_list
        self.assertIn("cookiesfrombrowser", calls[0].args[1])
        self.assertNotIn("cookiesfrombrowser", calls[1].args[1])

    def test_wrapped_cookie_error_retries_public(self):
        self.gui._try_ytdlp_download.side_effect = [app.CookieLoadError("failed to load cookies"), None]
        self.assertEqual(self.run_worker()["successes"], 1)
        self.assertEqual(self.gui._try_ytdlp_download.call_count, 2)

    def test_retry_failure_not_success(self):
        self.gui._try_ytdlp_download.side_effect = [app.CookieLoadError("failed to load cookies"), app.DownloadError("login required")]
        result = self.run_worker()
        self.assertEqual((result["successes"], result["failures"]), (0, 1))

    def test_unrelated_error_not_retried(self):
        self.gui._try_ytdlp_download.side_effect = app.DownloadError("video unavailable")
        self.assertEqual(self.run_worker()["failures"], 1)
        self.assertEqual(self.gui._try_ytdlp_download.call_count, 1)

    def test_no_cookies(self):
        self.run_worker("Não usar login/cookies", profile="Profile 1")
        self.assertNotIn("cookiesfrombrowser", self.gui._try_ytdlp_download.call_args.args[1])

    def test_firefox_profile_not_changed(self):
        self.run_worker("Firefox (recomendado)", profile="Profile 1")
        self.assertEqual(self.gui._try_ytdlp_download.call_args.args[1]["cookiesfrombrowser"], ("firefox",))

    def test_cookiefile(self):
        file = self.folder / "cookies.txt"
        file.write_text("# Netscape HTTP Cookie File\n")
        self.assertEqual(self.run_worker("Arquivo cookies.txt (Netscape)", file=str(file))["successes"], 1)
        self.assertEqual(self.gui._try_ytdlp_download.call_args.args[1]["cookiefile"], str(file))

    def test_missing_cookiefile(self):
        self.assertEqual(self.run_worker("Arquivo cookies.txt (Netscape)")["failures"], 1)
        self.gui._try_ytdlp_download.assert_not_called()

    def fake_cookie_file(self):
        file = self.folder / "cookies.txt"
        file.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
        return str(file)

    def test_auto_public_no_file(self):
        result = self.run_worker(app.AUTO_COOKIE_LABEL)
        self.assertEqual(result["successes"], 1)
        self.assertNotIn("cookiefile", self.gui._try_ytdlp_download.call_args.args[1])
        self.assertNotIn("cookiesfrombrowser", self.gui._try_ytdlp_download.call_args.args[1])
        self.gui._warn_if_chromium_running.assert_not_called()

    def test_auto_public_with_saved_file(self):
        result = self.run_worker(app.AUTO_COOKIE_LABEL, file=self.fake_cookie_file())
        self.assertEqual(result["successes"], 1)
        self.assertEqual(self.gui._try_ytdlp_download.call_count, 1)
        self.assertNotIn("cookiefile", self.gui._try_ytdlp_download.call_args.args[1])

    def test_auto_login_reuses_file(self):
        file = self.fake_cookie_file()
        self.gui._try_ytdlp_download.side_effect = [app.DownloadError("login required"), None]
        result = self.run_worker(app.AUTO_COOKIE_LABEL, file=file)
        self.assertEqual(result["successes"], 1)
        calls = self.gui._try_ytdlp_download.call_args_list
        self.assertNotIn("cookiefile", calls[0].args[1])
        self.assertEqual(calls[1].args[1]["cookiefile"], file)
        for call in calls:
            self.assertNotIn("cookiesfrombrowser", call.args[1])
        self.gui._warn_if_chromium_running.assert_not_called()

    def test_auto_login_missing_file(self):
        self.gui._try_ytdlp_download.side_effect = app.DownloadError("login required")
        result = self.run_worker(app.AUTO_COOKIE_LABEL)
        self.assertEqual(result["failures"], 1)
        self.assertEqual(self.gui._try_ytdlp_download.call_count, 1)
        self.assertTrue(any("Selecione um cookies.txt" in str(e.payload)
                            for e in self.gui.ui_queue.queue))

    def test_auto_login_expired(self):
        self.gui._try_ytdlp_download.side_effect = [app.DownloadError("login required"),
                                                   app.DownloadError("cookies have expired")]
        result = self.run_worker(app.AUTO_COOKIE_LABEL, file=self.fake_cookie_file())
        self.assertEqual((result["successes"], result["failures"]), (0, 1))
        self.assertTrue(any("renove o cookies.txt" in str(e.payload)
                            for e in self.gui.ui_queue.queue))

    def test_auto_unrelated_failure_no_session(self):
        self.gui._try_ytdlp_download.side_effect = app.DownloadError("video unavailable")
        self.assertEqual(self.run_worker(app.AUTO_COOKIE_LABEL, file=self.fake_cookie_file())["failures"], 1)
        self.assertEqual(self.gui._try_ytdlp_download.call_count, 1)

    def test_auto_cancel_before_cookie_retry(self):
        def cancel(*args):
            self.gui.cancel_event.set()
            raise app.DownloadError("login required")
        self.gui._try_ytdlp_download.side_effect = cancel
        self.assertTrue(self.run_worker(app.AUTO_COOKIE_LABEL, file=self.fake_cookie_file())["cancelled"])
        self.assertEqual(self.gui._try_ytdlp_download.call_count, 1)

    def test_auto_reuses_same_path_across_queue(self):
        file = self.fake_cookie_file()
        urls = [self.url, self.url + "?second=1"]
        self.gui._try_ytdlp_download.side_effect = [
            app.DownloadError("sign in"), None, app.DownloadError("login required"), None,
        ]
        self.gui._download_worker(urls, self.folder, "Automática", app.AUTO_COOKIE_LABEL, file, True)
        calls = self.gui._try_ytdlp_download.call_args_list
        self.assertEqual(len(calls), 4)
        self.assertEqual(calls[1].args[1]["cookiefile"], file)
        self.assertEqual(calls[3].args[1]["cookiefile"], file)

    def test_invalid_file_never_passed_to_downloader(self):
        file = self.folder / "documento.txt"
        file.write_text("não é arquivo de sessão", encoding="utf-8")
        self.assertEqual(self.run_worker(app.AUTO_COOKIE_LABEL, file=str(file))["successes"], 1)
        self.assertNotIn("cookiefile", self.gui._try_ytdlp_download.call_args.args[1])
        self.assertEqual(file.read_text(encoding="utf-8"), "não é arquivo de sessão")

    def test_cookie_preferences_persist_path_only(self):
        config = self.folder / "app" / "preferences.json"
        file = self.fake_cookie_file()
        self.assertEqual(app.load_cookie_path(config), "")
        app.save_cookie_path(config, file)
        self.assertEqual(app.load_cookie_path(config), file)
        self.assertNotIn("Netscape", config.read_text(encoding="utf-8"))
        app.save_cookie_path(config, "")
        self.assertEqual(app.load_cookie_path(config), "")
        config.write_text("{invalid", encoding="utf-8")
        self.assertEqual(app.load_cookie_path(config), "")

    def test_auto_reddit_public_first(self):
        file = self.fake_cookie_file()
        self.gui._try_ytdlp_download.side_effect = [app.DownloadError("login required"), None]
        self.gui._download_reddit_public_fallback = Mock(side_effect=RuntimeError("public failed"))
        self.gui._download_reddit_smart("https://www.reddit.com/r/example/comments/abc/example/", self.folder,
                                       {"cookiefile": file}, app.AUTO_COOKIE_LABEL, "auto_file")
        calls = self.gui._try_ytdlp_download.call_args_list
        self.assertNotIn("cookiefile", calls[0].args[1])
        self.assertEqual(calls[1].args[1]["cookiefile"], file)

    def test_auto_instagram_public_first(self):
        file = self.fake_cookie_file()
        self.gui._instagram_url_variants = Mock(return_value=["https://www.instagram.com/reel/abc/"])
        self.gui._try_ytdlp_download.side_effect = [app.DownloadError("sign in"), None]
        self.gui._download_instagram_public_fallback = Mock(side_effect=RuntimeError("public failed"))
        self.gui._download_instagram_smart("https://www.instagram.com/reel/abc/", self.folder,
                                          {"cookiefile": file}, app.AUTO_COOKIE_LABEL, "auto_file")
        calls = self.gui._try_ytdlp_download.call_args_list
        self.assertNotIn("cookiefile", calls[0].args[1])
        self.assertEqual(calls[1].args[1]["cookiefile"], file)

    def test_extension_public_no_session(self):
        self.gui._brave_bridge = Mock()
        result = self.run_worker(app.AUTO_EXTENSION_LABEL)
        self.assertEqual(result["successes"], 1)
        self.gui._brave_bridge.session_for.assert_not_called()
        self.assertNotIn("cookiefile", self.gui._try_ytdlp_download.call_args.args[1])

    def test_access_restriction_does_not_trigger_auth_retry(self):
        for text in ("Sign in to confirm you're not a bot", "Login required behind a paywall",
                     "Login required for DRM protected media", "Sign in and complete the CAPTCHA"):
            self.assertFalse(app.VideoDownloaderApp._looks_like_auth_required(text))

    def test_youtube_confirmation_uses_one_authorized_retry(self):
        self.url = "https://www.youtube.com/watch?v=SZTDUvti8AE&t=115s"
        self.gui._brave_bridge = Mock()
        stream = io.StringIO("# Netscape HTTP Cookie File\n")
        self.gui._brave_bridge.session_for.return_value = stream
        error = app.DownloadError("ERROR: [youtube] SZTDUvti8AE: Sign in to confirm you’re not a bot. Use --cookies-from-browser or --cookies for the authentication.")
        self.gui._try_ytdlp_download.side_effect = [error, None]
        self.assertEqual(self.run_worker(app.AUTO_EXTENSION_LABEL)["successes"], 1)
        self.gui._brave_bridge.session_for.assert_called_once_with(self.url)
        first, second = self.gui._try_ytdlp_download.call_args_list
        self.assertNotIn("cookiefile", first.args[1])
        self.assertIs(second.args[1]["cookiefile"], stream)
        self.assertTrue(stream.closed)

    def test_youtube_retry_log(self):
        self.url = "https://www.youtube.com/watch?v=SZTDUvti8AE&t=115s"
        def attempt(url, opts):
            if "cookiesfrombrowser" in opts:
                return
            logger = opts["logger"]
            logger.warning("[youtube] No title found in player responses; falling back to title from initial data")
            msg = "ERROR: [youtube] Sign in to confirm you’re not a bot"
            logger.error(msg)
            raise app.DownloadError(msg)
        self.gui._try_ytdlp_download.side_effect = attempt
        self.assertEqual(self.run_worker(app.AUTO_FIREFOX_LABEL)["successes"], 1)
        log = str([e.payload for e in self.gui.ui_queue.queue if e.kind == "log"])
        self.assertNotIn("❌", log)
        self.assertNotIn("No title found", log)
        self.assertIn("YouTube solicitou login", log)

    def test_nonzero_download_is_failure(self):
        with patch.object(app.yt_dlp, "YoutubeDL", create=True) as factory:
            factory.return_value.__enter__.return_value.download.return_value = 1
            with self.assertRaises(app.DownloadError):
                app.VideoDownloaderApp._try_ytdlp_download(self.gui, self.url, {})

    def test_youtube_confirmation_stops_on_rejection(self):
        self.url = "https://youtu.be/SZTDUvti8AE"
        self.gui._try_ytdlp_download.side_effect = app.DownloadError("Sign in to confirm you're not a bot")
        self.assertEqual(self.run_worker(app.AUTO_FIREFOX_LABEL)["failures"], 1)
        self.assertEqual(self.gui._try_ytdlp_download.call_count, 2)
        self.gui._try_ytdlp_download.reset_mock()
        self.assertEqual(self.run_worker("Não usar login/cookies")["failures"], 1)
        self.assertEqual(self.gui._try_ytdlp_download.call_count, 1)

    def test_extension_login_uses_memory_only(self):
        self.gui._brave_bridge = Mock()
        session = io.StringIO("# Netscape HTTP Cookie File\n")
        self.gui._brave_bridge.session_for.return_value = session
        seen = []
        def download(url, opts):
            seen.append(opts)
            if len(seen) == 1:
                raise app.DownloadError("login required")
            self.assertIs(opts["cookiefile"], session)
            self.assertFalse(session.closed)
        self.gui._try_ytdlp_download.side_effect = download
        result = self.run_worker(app.AUTO_EXTENSION_LABEL)
        self.assertEqual(result["successes"], 1)
        self.gui._brave_bridge.session_for.assert_called_once_with(self.url)
        self.assertTrue(session.closed)

    def test_extension_not_connected_clear_error(self):
        self.gui._brave_bridge = None
        self.gui._try_ytdlp_download.side_effect = app.DownloadError("login required")
        result = self.run_worker(app.AUTO_EXTENSION_LABEL)
        self.assertEqual(result["failures"], 1)
        self.assertEqual(self.gui._try_ytdlp_download.call_count, 1)

    def test_extension_session_not_requested_for_format_error(self):
        self.gui._brave_bridge = Mock()
        self.gui._try_ytdlp_download.side_effect = app.DownloadError("Requested format is not available")
        result = self.run_worker(app.AUTO_EXTENSION_LABEL)
        self.assertEqual(result["failures"], 1)
        self.gui._brave_bridge.session_for.assert_not_called()

    def test_extension_mode_persisted(self):
        config = self.folder / "prefs.json"
        app.save_cookie_path(config, "", app.AUTO_EXTENSION_LABEL)
        self.assertEqual(app.load_cookie_mode(config), app.AUTO_EXTENSION_LABEL)

    def test_auto_firefox_public_does_not_use_browser(self):
        result = self.run_worker(app.AUTO_FIREFOX_LABEL)
        self.assertEqual(result["successes"], 1)
        self.assertNotIn("cookiesfrombrowser", self.gui._try_ytdlp_download.call_args.args[1])
        self.gui._warn_if_chromium_running.assert_not_called()

    def test_auto_firefox_login_uses_opted_in_session(self):
        self.gui._try_ytdlp_download.side_effect = [app.DownloadError("login required"), None]
        result = self.run_worker(app.AUTO_FIREFOX_LABEL)
        self.assertEqual(result["successes"], 1)
        calls = self.gui._try_ytdlp_download.call_args_list
        self.assertNotIn("cookiesfrombrowser", calls[0].args[1])
        self.assertEqual(calls[1].args[1]["cookiesfrombrowser"], ("firefox",))

    def test_auto_firefox_session_failure(self):
        self.gui._try_ytdlp_download.side_effect = [app.DownloadError("login required"), app.CookieLoadError("failed to load cookies")]
        result = self.run_worker(app.AUTO_FIREFOX_LABEL)
        self.assertEqual(result["failures"], 1)
        self.assertTrue(any("Entre novamente no site pelo Firefox" in str(e.payload)
                            for e in self.gui.ui_queue.queue))

    def test_auto_firefox_mode_persistence(self):
        config = self.folder / "prefs.json"
        self.assertEqual(app.load_cookie_mode(config), app.AUTO_EXTENSION_LABEL)
        app.save_cookie_path(config, "", app.AUTO_FIREFOX_LABEL)
        self.assertEqual(app.load_cookie_mode(config), app.AUTO_FIREFOX_LABEL)
        app.save_cookie_path(config, "", "Não usar login/cookies")
        self.assertEqual(app.load_cookie_mode(config), "Não usar login/cookies")

    def test_youtube_js_runtime_passed_to_api(self):
        self.url = "https://www.youtube.com/watch?v=example"
        with patch.object(app, "detect_runtime", return_value=("deno", "C:/tools/deno.exe", (2, 4, 1))), \
             patch.object(app, "ejs_version", return_value="1.2.3"):
            result = self.run_worker(app.AUTO_COOKIE_LABEL)
        self.assertEqual(result["successes"], 1)
        opts = self.gui._try_ytdlp_download.call_args.args[1]
        self.assertEqual(opts["js_runtimes"], {"deno": {"path": "C:/tools/deno.exe"}})
        self.assertNotIn("cookiesfrombrowser", opts)

    def test_youtube_format_error_does_not_retry_cookie(self):
        self.url = "https://www.youtube.com/watch?v=example"
        self.gui._try_ytdlp_download.side_effect = app.DownloadError("Requested format is not available")
        with patch.object(app, "detect_runtime", return_value=None), patch.object(app, "ejs_version", return_value=None):
            result = self.run_worker(app.AUTO_FIREFOX_LABEL)
        self.assertEqual(result["failures"], 1)
        self.assertEqual(self.gui._try_ytdlp_download.call_count, 1)
        self.assertTrue(any("JavaScript/EJS" in str(e.payload) for e in self.gui.ui_queue.queue))

    def test_auto_firefox_instagram_login(self):
        self.gui._instagram_url_variants = Mock(return_value=["https://www.instagram.com/reel/abc/"])
        self.gui._try_ytdlp_download.side_effect = [app.DownloadError("sign in"), None]
        self.gui._download_instagram_public_fallback = Mock(side_effect=RuntimeError("public failed"))
        self.gui._download_instagram_smart("https://www.instagram.com/reel/abc/", self.folder,
                                          {"cookiesfrombrowser": ("firefox",)}, app.AUTO_FIREFOX_LABEL, "auto_firefox")
        calls = self.gui._try_ytdlp_download.call_args_list
        self.assertNotIn("cookiesfrombrowser", calls[0].args[1])
        self.assertEqual(calls[1].args[1]["cookiesfrombrowser"], ("firefox",))

    def test_youtube_host_detection(self):
        self.assertTrue(app.VideoDownloaderApp._is_youtube_url("https://youtu.be/example"))
        self.assertTrue(app.VideoDownloaderApp._is_youtube_url("https://www.youtube.com/watch?v=example"))
        self.assertFalse(app.VideoDownloaderApp._is_youtube_url("https://youtube.com.example.org/"))

    def test_error_classification(self):
        self.assertEqual(app.VideoDownloaderApp._cookie_error_kind("failed to decrypt with DPAPI"), "encryption")
        self.assertEqual(app.VideoDownloaderApp._cookie_error_kind("could not find brave cookies database"), "profile")
        self.assertIsNone(app.VideoDownloaderApp._cookie_error_kind("HTTP Error 403"))
        try:
            try:
                raise app.DownloadError("Could not copy Chrome cookie database")
            except app.DownloadError as exc:
                raise app.CookieLoadError("failed to load cookies") from exc
        except app.CookieLoadError as exc:
            self.assertEqual(app.VideoDownloaderApp._cookie_error_kind(exc), "locked")

    def test_reddit_no_premature_block(self):
        self.gui._chromium_running_list = Mock(return_value=["brave.exe"])
        self.gui._try_ytdlp_download.side_effect = [app.DownloadError("public failed"), None]
        self.gui._download_reddit_public_fallback = Mock(side_effect=RuntimeError("public fallback failed"))
        self.gui._download_reddit_smart("https://www.reddit.com/r/example/comments/abc/example/", self.folder,
                                       {"cookiesfrombrowser": ("brave",)}, "Brave", "brave")
        self.assertEqual(self.gui._try_ytdlp_download.call_count, 2)
        self.assertIn("cookiesfrombrowser", self.gui._try_ytdlp_download.call_args.args[1])

    def test_instagram_no_premature_block(self):
        self.gui._chromium_running_list = Mock(return_value=["brave.exe"])
        self.gui._instagram_url_variants = Mock(return_value=["https://www.instagram.com/reel/abc/"])
        self.gui._try_ytdlp_download.side_effect = [app.DownloadError("public failed"), None]
        self.gui._download_instagram_public_fallback = Mock(side_effect=RuntimeError("public fallback failed"))
        self.gui._download_instagram_smart("https://www.instagram.com/reel/abc/", self.folder,
                                          {"cookiesfrombrowser": ("brave",)}, "Brave", "brave")
        self.assertEqual(self.gui._try_ytdlp_download.call_count, 2)
        self.assertIn("cookiesfrombrowser", self.gui._try_ytdlp_download.call_args.args[1])


if __name__ == "__main__":
    unittest.main()
