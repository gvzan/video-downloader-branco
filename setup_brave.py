"""Register the local native host for Brave (HKCU only)."""
from __future__ import annotations
import base64
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from brave_bridge import HOST_NAME, write_atomic

ROOT = Path(__file__).resolve().parent
# Recent Brave Windows builds use Chromium's registry lookup.
REG_PATHS = (
    rf"Software\Google\Chrome\NativeMessagingHosts\{HOST_NAME}",
    rf"Software\Microsoft\Edge\NativeMessagingHosts\{HOST_NAME}",
    rf"Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\{HOST_NAME}",
    rf"Software\Chromium\NativeMessagingHosts\{HOST_NAME}",
)
HOST_MANIFEST = ROOT / "brave_native_manifest.json"


def extension_id() -> str:
    manifest = json.loads((ROOT / "extensao_brave" / "manifest.json").read_text(encoding="utf-8"))
    digest = hashlib.sha256(base64.b64decode(manifest["key"], validate=True)).hexdigest()[:32]
    return "".join(chr(ord("a") + int(char, 16)) for char in digest)


def host_manifest() -> dict:
    return {"name": HOST_NAME, "description": "Video Downloader Branco local",
            "path": str(ROOT / "native_host.bat"), "type": "stdio",
            "allowed_origins": ["chrome-extension://" + extension_id() + "/"]}


def registration_ready() -> bool:
    if sys.platform != "win32":
        return False
    import winreg
    try:
        if json.loads(HOST_MANIFEST.read_text(encoding="utf-8")) != host_manifest():
            return False
    except (OSError, ValueError):
        return False
    if not all((ROOT / name).is_file() for name in (
        "native_host.bat", "native_host.py", ".venv/Scripts/python.exe"
    )):
        return False
    return all(any(_registration_matches(path, view) for view in (
        winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY
    )) for path in REG_PATHS)


def _registration_matches(path: str, view: int) -> bool:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_READ | view) as key:
            value, kind = winreg.QueryValueEx(key, "")
    except FileNotFoundError:
        return False
    return kind == winreg.REG_SZ and Path(value) == HOST_MANIFEST


def open_extensions(browser: str = "brave") -> bool:
    locations = {"brave": ("BraveSoftware/Brave-Browser/Application/brave.exe", "brave://extensions"), "chrome": ("Google/Chrome/Application/chrome.exe", "chrome://extensions"), "edge": ("Microsoft/Edge/Application/msedge.exe", "edge://extensions")}
    relative, url = locations[browser]
    candidates = []
    for env in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if os.environ.get(env):
            candidates.append(Path(os.environ[env]) / relative)
    for executable in candidates:
        if executable.is_file():
            try:
                subprocess.Popen([str(executable), url])
                return True
            except OSError:
                continue
    return False


def install() -> None:
    if sys.platform != "win32":
        raise OSError("O registro da extensao e para Windows.")
    import winreg
    if not (ROOT / ".venv" / "Scripts" / "python.exe").is_file():
        raise OSError("Ambiente virtual ausente; execute iniciar.bat.")
    first_setup = not registration_ready()
    write_atomic(HOST_MANIFEST, host_manifest())
    for path in REG_PATHS:
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE | view) as key:
                    winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(HOST_MANIFEST))
            except OSError:
                if view == winreg.KEY_WOW64_32KEY:
                    raise
    if not registration_ready():
        raise OSError("Nao consegui verificar o registro do host nativo.")
    print("[OK] Host nativo do Brave, Chrome e Edge registrado para este usuario.")
    print("Primeira vez: brave://extensions, chrome://extensions ou edge://extensions > Modo do desenvolvedor > Carregar sem compactacao.")
    print("Pasta da extensao: " + str(ROOT / "extensao_brave"))
    print("ID: " + extension_id())
    if first_setup and "--no-open" not in sys.argv:
        open_extensions()


def uninstall() -> None:
    if sys.platform != "win32":
        raise OSError("Operacao disponivel no Windows.")
    import winreg
    for path in REG_PATHS:
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                if _registration_matches(path, view):
                    winreg.DeleteKeyEx(winreg.HKEY_CURRENT_USER, path, view)
            except FileNotFoundError:
                continue
    HOST_MANIFEST.unlink(missing_ok=True)
    print("Registro desta instalacao removido. Remova tambem a extensao nos navegadores usados.")


if __name__ == "__main__":
    try:
        if "--uninstall" in sys.argv:
            uninstall()
        elif "--open" in sys.argv:
            browser = next((b for b in ("brave", "chrome", "edge") if "--" + b in sys.argv), "brave")
            if not open_extensions(browser):
                print("Abra a pagina de extensoes do navegador manualmente.")
        else:
            install()
    except (OSError, ValueError) as error:
        print("[AVISO] " + str(error))
        sys.exit(1)
