import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import setup_brave
import test_cookies

class ChromiumTests(unittest.TestCase):
    def test_registry_paths(self):
        for vendor in ('Google\\Chrome', 'Microsoft\\Edge', 'BraveSoftware\\Brave-Browser'):
            self.assertIn(f'Software\\{vendor}\\NativeMessagingHosts\\{setup_brave.HOST_NAME}', setup_brave.REG_PATHS)
    def test_open_extensions(self):
        for browser, relative in [('brave','BraveSoftware/Brave-Browser/Application/brave.exe'),('chrome','Google/Chrome/Application/chrome.exe'),('edge','Microsoft/Edge/Application/msedge.exe')]:
            with tempfile.TemporaryDirectory() as folder:
                exe=Path(folder)/relative
                exe.parent.mkdir(parents=True); exe.touch()
                with patch.dict('os.environ', {'ProgramFiles':folder}, clear=True), patch('setup_brave.subprocess.Popen') as launch:
                    self.assertTrue(setup_brave.open_extensions(browser))
                    launch.assert_called_once_with([str(exe),browser+'://extensions'])
    def test_old_preferences(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'prefs.json'
            for old,new in [('Automático (Extensão Brave)',test_cookies.app.AUTO_EXTENSION_LABEL),('Instagram logado (Extensão Brave)',test_cookies.app.INSTAGRAM_SESSION_LABEL)]:
                p.write_text(json.dumps({'version':10,'cookie_mode':old}))
                self.assertEqual(test_cookies.app.load_cookie_mode(p),new)
