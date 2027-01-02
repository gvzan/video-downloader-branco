"""Local, opt-in Brave integration. No session material is stored on disk."""
from __future__ import annotations

import hmac
import io
import json
import math
import os
import secrets
import socket
import struct
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

HOST_NAME = "com.videodownloaderbranco.brave"
MAX_FRAME = 512_000
SITES = ("youtube.com", "instagram.com", "reddit.com", "tiktok.com", "facebook.com")
ALIASES = {"youtu.be": "youtube.com", "redd.it": "reddit.com", "fb.watch": "facebook.com"}


class BridgeError(Exception):
    pass


def app_config_dir() -> Path:
    if sys.platform.startswith("win"):
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return root / "VideoDownloaderBranco"


def descriptor_path() -> Path:
    return app_config_dir() / "brave_bridge_connection.json"


def domain_matches(domain: str, site: str) -> bool:
    host = domain.lower().removeprefix(".")
    return host == site or host.endswith("." + site)


def site_for_url(url: str) -> str | None:
    try:
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port not in (None, 443):
            return None
        host = (parsed.hostname or "").lower().rstrip(".")
        return ALIASES.get(host) or next((site for site in SITES if domain_matches(host, site)), None)
    except ValueError:
        return None


def _read_exact(reader, length: int) -> bytes:
    chunks = bytearray()
    while len(chunks) < length:
        chunk = reader(length - len(chunks))
        if not chunk:
            raise EOFError("Conexão encerrada")
        chunks.extend(chunk)
    return bytes(chunks)


def read_frame(reader) -> dict:
    length = struct.unpack("<I", _read_exact(reader, 4))[0]
    if length <= 0 or length > MAX_FRAME:
        raise BridgeError("Mensagem local inválida")
    try:
        payload = json.loads(_read_exact(reader, length).decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError):
        raise BridgeError("Mensagem local inválida") from None
    if not isinstance(payload, dict):
        raise BridgeError("Mensagem local inválida")
    return payload


def encode_frame(payload: dict) -> bytes:
    try:
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError):
        raise BridgeError("Mensagem local inválida") from None
    if not 0 < len(raw) <= MAX_FRAME:
        raise BridgeError("Mensagem local excedeu o limite")
    return struct.pack("<I", len(raw)) + raw


def write_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as fp:
            temp = Path(fp.name)
            json.dump(data, fp)
        temp.replace(path)
    finally:
        if temp:
            temp.unlink(missing_ok=True)


def _close_socket(sock: socket.socket | None) -> None:
    if sock is None:
        return
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    try:
        sock.close()
    except OSError:
        pass


class BraveBridge:
    """Single connected native host. Random per-run authentication and loopback only."""

    def __init__(self, descriptor: Path | None = None):
        self.descriptor = descriptor or descriptor_path()
        self.token = secrets.token_hex(32)
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._request_lock = threading.Lock()
        self._connection: socket.socket | None = None
        self._listener: socket.socket | None = None

    def start(self) -> None:
        if self._listener is not None:
            return
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            listener.bind(("127.0.0.1", 0))
            listener.listen(2)
            listener.settimeout(0.5)
            write_atomic(self.descriptor, {"port": listener.getsockname()[1], "token": self.token})
        except OSError:
            listener.close()
            raise BridgeError("Não consegui iniciar a integração local do Brave") from None
        self._listener = listener
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self) -> None:
        listener = self._listener
        if listener is None:
            return
        while not self._stop.is_set():
            try:
                conn, _ = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            try:
                conn.settimeout(3)
                hello = read_frame(conn.recv)
                supplied = hello.get("token")
                if hello.get("type") != "hello" or not isinstance(supplied, str) or len(supplied) != 64 or not supplied.isascii() or not hmac.compare_digest(supplied, self.token):
                    _close_socket(conn)
                    continue
                conn.sendall(encode_frame({"type": "hello_ok"}))
                with self._lock:
                    if self._stop.is_set():
                        _close_socket(conn)
                        return
                    old, self._connection = self._connection, conn
                _close_socket(old)
            except (OSError, EOFError, BridgeError):
                _close_socket(conn)

    def connected(self) -> bool:
        with self._lock:
            return self._connection is not None

    def _exchange(self, kind: str, site: str | None) -> dict:
        if self._listener is None:
            raise BridgeError("Integração local indisponível. Reabra pelo iniciar.bat.")
        with self._request_lock:
            # Native host polls the local rendezvous after a program restart.
            deadline = time.monotonic() + 4
            while not self._stop.is_set() and time.monotonic() < deadline:
                with self._lock:
                    conn = self._connection
                if conn is None:
                    self._stop.wait(0.1)
                    continue
                req_id = secrets.token_hex(12)
                failure = None
                try:
                    conn.settimeout(8)
                    conn.sendall(encode_frame({"type": kind + "_request", "id": req_id, "site": site}))
                    response = read_frame(conn.recv)
                    if response.get("type") != kind + "_result" or response.get("id") != req_id:
                        raise BridgeError("Resposta inválida. Recarregue a extensão em brave://extensions.")
                    return response
                except socket.timeout:
                    failure = BridgeError("A extensão não respondeu a tempo. Recarregue-a e tente novamente.")
                except BridgeError as error:
                    failure = error
                except (OSError, EOFError):
                    # The browser may be reconnecting. Allow a new host within this attempt.
                    pass
                with self._lock:
                    if self._connection is conn:
                        self._connection = None
                _close_socket(conn)
                if failure:
                    raise failure from None
            raise BridgeError("Extensão do Brave desconectada. Abra a extensão e clique em Conectar ao programa.")

    def diagnose(self, site: str | None) -> tuple[str, str]:
        response = self._exchange("diagnostic", site)
        permission, session = response.get("permission"), response.get("session")
        if permission not in ("granted", "required", "not_checked", "unavailable") or session not in (
            "present", "empty", "not_checked", "unavailable"
        ):
            raise BridgeError("Diagnóstico inválido. Recarregue a extensão desta versão.")
        return permission, session

    def session_for(self, url: str) -> io.StringIO:
        site = site_for_url(url)
        if not site:
            raise BridgeError("Site indisponível na integração do Brave. Use o modo público.")
        response = self._exchange("session", site)
        if response.get("ok") is not True:
            if response.get("error") == "permission_required":
                raise BridgeError("Autorize este site no painel da extensão e tente novamente.")
            raise BridgeError("A extensão não conseguiu disponibilizar a sessão deste site.")
        return cookie_stream(site, response.get("cookies"))

    def close(self) -> None:
        self._stop.set()
        listener, self._listener = self._listener, None
        _close_socket(listener)
        with self._lock:
            conn, self._connection = self._connection, None
        _close_socket(conn)
        try:
            if json.loads(self.descriptor.read_text(encoding="utf-8")).get("token") == self.token:
                self.descriptor.unlink(missing_ok=True)
        except (OSError, ValueError, AttributeError):
            pass


def cookie_stream(site: str, cookies) -> io.StringIO:
    """Validate narrowly scoped cookies and produce an in-memory Netscape jar."""
    if site not in SITES or not isinstance(cookies, list) or len(cookies) > 256:
        raise BridgeError("Sessão local inválida")
    rows = ["# Netscape HTTP Cookie File"]
    now = time.time()
    for c in cookies:
        if not isinstance(c, dict) or c.get("partitionKey"):
            continue
        domain, path, name, value = (c.get(k) for k in ("domain", "path", "name", "value"))
        if not all(isinstance(x, str) and len(x) <= 8192 and not any(ch in x for ch in "\t\r\n\0") for x in (domain, path, name, value)):
            continue
        if not domain_matches(domain, site) or not path.startswith("/") or not name:
            continue
        if any(c.get(k) not in (True, False) or not isinstance(c.get(k), bool) for k in ("hostOnly", "secure", "httpOnly")):
            continue
        expiry = c.get("expirationDate", 0)
        if isinstance(expiry, bool) or not isinstance(expiry, (int, float)) or expiry < 0 or expiry > 10**12 or not math.isfinite(expiry):
            continue
        if expiry and expiry <= now:
            continue
        host = domain.lower().removeprefix(".")
        # Restore exact scope; never promote a host-only cookie to a domain cookie.
        domain_field = host if c["hostOnly"] else "." + host
        if c["httpOnly"]:
            domain_field = "#HttpOnly_" + domain_field
        rows.append("\t".join((domain_field, "FALSE" if c["hostOnly"] else "TRUE", path,
                               "TRUE" if c["secure"] else "FALSE", str(int(expiry)), name, value)))
    if len(rows) == 1:
        raise BridgeError("Nenhuma sessão válida deste site encontrada. Faça login no Brave e tente novamente.")
    return io.StringIO("\n".join(rows) + "\n")
