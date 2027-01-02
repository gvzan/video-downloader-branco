import sys
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import runtime_setup as runtime


class RuntimeTests(unittest.TestCase):
    def test_detect_prefers_deno(self):
        with patch.object(runtime, "candidate_paths", side_effect=lambda name: [Path("/test") / name]), \
             patch.object(runtime, "runtime_version", side_effect=lambda name, path: (2, 3, 0) if name == "deno" else (24, 0, 0)):
            self.assertEqual(runtime.detect_runtime()[0], "deno")

    def test_node_fallback_when_deno_old(self):
        with patch.object(runtime, "candidate_paths", side_effect=lambda name: [Path("/test") / name]), \
             patch.object(runtime, "runtime_version", side_effect=lambda name, path: (2, 2, 9) if name == "deno" else (24, 0, 0)):
            self.assertEqual(runtime.detect_runtime()[0], "node")

    def test_rejects_unsupported_versions(self):
        with patch.object(runtime, "candidate_paths", return_value=[Path("/test/runtime")]), \
             patch.object(runtime, "runtime_version", return_value=(1, 0, 0)):
            self.assertIsNone(runtime.detect_runtime())

    def test_setup_installs_only_if_missing(self):
        with patch.object(runtime.sys, "platform", "win32"), \
             patch.object(runtime, "detect_runtime", side_effect=[None, ("deno", "C:/deno.exe", (2, 3, 0))]), \
             patch.object(runtime, "install_deno", return_value=True) as installer, \
             patch.object(runtime, "ejs_version", return_value="1.0"):
            self.assertTrue(runtime.setup())
            installer.assert_called_once()

    def test_setup_does_not_install_if_runtime_exists(self):
        with patch.object(runtime.sys, "platform", "win32"), \
             patch.object(runtime, "detect_runtime", return_value=("node", "C:/node.exe", (24, 0, 0))), \
             patch.object(runtime, "install_deno") as installer, \
             patch.object(runtime, "ejs_version", return_value="1.0"):
            self.assertTrue(runtime.setup())
            installer.assert_not_called()

    def test_winget_command_uses_exact_official_id(self):
        with patch.object(runtime.sys, "platform", "win32"), \
             patch.object(runtime.shutil, "which", return_value="winget.exe"), \
             patch.object(runtime.subprocess, "run", return_value=Mock(returncode=0)) as run:
            self.assertTrue(runtime.install_deno())
            args = run.call_args.args[0]
            self.assertIn("DenoLand.Deno", args)
            self.assertIn("--exact", args)

    def test_missing_ejs_reports_not_ready(self):
        with patch.object(runtime, "detect_runtime", return_value=("node", "/node", (24, 0, 0))), \
             patch.object(runtime, "ejs_version", return_value=None):
            self.assertFalse(runtime.setup())


if __name__ == "__main__":
    unittest.main()
