"""Synthetic session only: protocol, consent errors, local relay and scope."""
import hashlib
import io
import json
import os
from queue import Queue
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import brave_bridge as b
import setup_brave


def sample(domain=".youtube.com", **overrides):
    return dict(domain=domain, hostOnly=False, path="/", name="test", value="synthetic",
                secure=True, httpOnly=True, expirationDate=0, **overrides)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.descriptor = self.folder / "VideoDownloaderBranco" / "brave_bridge_connection.json"
        self.bridge = b.BraveBridge(self.descriptor)
        self.bridge.start()
        self.addCleanup(self.bridge.close)

    def connect(self):
        data = json.loads(self.descriptor.read_text())
        sock = socket.create_connection(("127.0.0.1", data["port"]), timeout=2)
        self.addCleanup(sock.close)
        sock.sendall(b.encode_frame({"type":"hello", "token":data["token"]}))
        self.assertEqual(b.read_frame(sock.recv), {"type":"hello_ok"})
        deadline = time.monotonic() + 1
        while not self.bridge.connected() and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertTrue(self.bridge.connected())
        return sock

    def test_scope(self):
        for url in ("https://www.youtube.com/watch?v=x","https://youtu.be/x"):
            self.assertEqual(b.site_for_url(url), "youtube.com")
        for url in ("http://youtube.com/x","https://youtube.com.example.org/",
                    "https://youtube.com@evil.example/","https://accounts.google.com/",
                    "https://youtube.com:8080/"):
            self.assertIsNone(b.site_for_url(url))

    def test_cookie_scope_and_no_partition_leak(self):
        second = sample(".evil.example")
        third = sample() | {"partitionKey":{"topLevelSite":"https://example.org"}}
        stream = b.cookie_stream("youtube.com",[sample(), second | {"value":"other"}, third | {"value":"partitioned"}])
        text = stream.getvalue()
        self.assertIn("synthetic",text)
        self.assertNotIn("other",text)
        self.assertNotIn("partitioned",text)

    def test_hostonly_scope_not_promoted(self):
        stream = b.cookie_stream("youtube.com", [sample("www.youtube.com") | {"hostOnly":True}])
        self.assertIn("#HttpOnly_www.youtube.com\tFALSE",stream.getvalue())

    def test_malformed_cookie_not_serialized(self):
        for cookie in [sample() | {"value":"injected\nrow"}, sample() | {"expirationDate":1},
                       sample() | {"expirationDate":10**300}, sample() | {"hostOnly":1}]:
            with self.assertRaises(b.BridgeError):
                b.cookie_stream("youtube.com",[cookie])

    def test_unauthenticated_client_rejected(self):
        data = json.loads(self.descriptor.read_text())
        with socket.create_connection(("127.0.0.1",data["port"]),timeout=2) as sock:
            sock.sendall(b.encode_frame({"type":"hello","token":"invalid"}))
            self.assertEqual(sock.recv(1),b"")
        self.assertFalse(self.bridge.connected())

    def test_session_request_only_target(self):
        sock = self.connect()
        def reply():
            request = b.read_frame(sock.recv)
            self.assertEqual(request["site"],"youtube.com")
            sock.sendall(b.encode_frame({"type":"session_result","id":request["id"],"ok":True,"cookies":[sample()]}))
        thread=threading.Thread(target=reply)
        thread.start()
        stream = self.bridge.session_for("https://www.youtube.com/watch?v=x")
        thread.join(2)
        self.assertIn("synthetic", stream.getvalue())
        stream.close()
        self.assertNotIn("synthetic", self.descriptor.read_text())

    def test_diagnostic_recovers_from_disconnected_host(self):
        old = self.connect()
        old.shutdown(socket.SHUT_RDWR)
        old.close()
        replies = Queue()

        def probe():
            try:
                replies.put(self.bridge.diagnose(None))
            except b.BridgeError as error:
                replies.put(error)

        thread = threading.Thread(target=probe, daemon=True)
        thread.start()
        deadline = time.monotonic() + 2
        while self.bridge.connected() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertFalse(self.bridge.connected())
        replacement = self.connect()
        request = b.read_frame(replacement.recv)
        self.assertEqual(request["type"], "diagnostic_request")
        replacement.sendall(b.encode_frame({
            "type": "diagnostic_result", "id": request["id"],
            "permission": "not_checked", "session": "not_checked",
        }))
        self.assertEqual(replies.get(timeout=2), ("not_checked", "not_checked"))
        thread.join(2)

    def test_permission_denied(self):
        sock = self.connect()
        def reply():
            request=b.read_frame(sock.recv)
            sock.sendall(b.encode_frame({"type":"session_result","id":request["id"],"ok":False,"error":"permission_required"}))
        thread=threading.Thread(target=reply);thread.start()
        with self.assertRaisesRegex(b.BridgeError,"Autorize"):
            self.bridge.session_for("https://www.instagram.com/reel/x/")
        thread.join(2)

    def test_invalid_message_size(self):
        with self.assertRaises(b.BridgeError):
            b.encode_frame({"data":"x"*(b.MAX_FRAME+1)})

    def test_descriptor_removed_on_close(self):
        self.bridge.close()
        self.assertFalse(self.descriptor.exists())

    def test_descriptor_not_removed_if_another_instance(self):
        replacement=dict(port=12345,token="a"*64)
        b.write_atomic(self.descriptor,replacement)
        self.bridge.close()
        self.assertEqual(json.loads(self.descriptor.read_text()),replacement)

    def test_real_native_host_process_local_protocol(self):
        env = dict(os.environ, XDG_CONFIG_HOME=str(self.folder), LOCALAPPDATA=str(self.folder))
        command = ([os.environ["ComSpec"], "/d", "/c", "native_host.bat"]
                   if sys.platform == "win32" else [sys.executable, "-u", str(ROOT / "native_host.py")])
        proc=subprocess.Popen(command, cwd=ROOT,
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env)
        def cleanup():
            if proc.poll() is None:
                proc.terminate()
            proc.stdin.close()
            proc.wait(timeout=5)
            proc.stdout.close()
            proc.stderr.close()
        self.addCleanup(cleanup)
        # The relay and GUI really communicate over localhost with synthetic data.
        frames = Queue()

        def receive_frames():
            try:
                while True:
                    frames.put(b.read_frame(proc.stdout.read))
            except (EOFError, OSError, b.BridgeError):
                pass

        threading.Thread(target=receive_frames, daemon=True).start()

        def read_host():
            return frames.get(timeout=7)
        status=read_host()
        self.assertEqual(status,{"type":"bridge_status","status":"connected"})
        result=[]
        def request():
            try:
                result.append(self.bridge.session_for("https://www.youtube.com/watch?v=sample"))
            except Exception as exc:
                result.append(exc)
        thread=threading.Thread(target=request,daemon=True);thread.start()
        outgoing=read_host()
        self.assertEqual(outgoing["type"],"session_request")
        proc.stdin.write(b.encode_frame({"type":"session_result","id":outgoing["id"],"ok":True,"cookies":[sample()]}))
        proc.stdin.flush()
        thread.join(5)
        self.assertTrue(result)
        self.assertIsInstance(result[0],io.StringIO)
        self.assertIn("synthetic",result[0].getvalue())
        result[0].close()

        # Keep the same native process alive across an application restart.
        self.bridge.close()
        self.assertEqual(read_host()["status"], "waiting")
        self.bridge = b.BraveBridge(self.descriptor)
        self.bridge.start()
        self.addCleanup(self.bridge.close)
        self.assertEqual(read_host()["status"], "connected")

        def answer_probe():
            outgoing = read_host()
            proc.stdin.write(b.encode_frame({
                "type": "diagnostic_result", "id": outgoing["id"],
                "permission": "granted", "session": "present",
            }))
            proc.stdin.flush()

        thread = threading.Thread(target=answer_probe, daemon=True)
        thread.start()
        self.assertEqual(self.bridge.diagnose("youtube.com"), ("granted", "present"))
        thread.join(2)

    def test_manifest_exact_origin_and_no_unrestricted_permission(self):
        manifest=json.loads((ROOT/"extensao_brave"/"manifest.json").read_text())
        self.assertEqual(manifest["incognito"],"not_allowed")
        self.assertNotIn("<all_urls>", manifest["optional_host_permissions"])
        self.assertNotIn("host_permissions",manifest)
        self.assertEqual(set(manifest["optional_host_permissions"]),{"https://*."+site+"/*" for site in b.SITES})
        self.assertEqual(setup_brave.host_manifest()["allowed_origins"],["chrome-extension://"+setup_brave.extension_id()+"/"])
        self.assertEqual(len(setup_brave.extension_id()),32)


if __name__ == "__main__":
    unittest.main()
