"""Locate a supported JS runtime and optionally install Deno via Windows WinGet."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from importlib import metadata
from pathlib import Path

MIN_VERSIONS = {"deno": (2, 3, 0), "node": (22, 0, 0)}


def candidate_paths(name: str):
    # On Windows the parent BAT's PATH may not include a just-installed package.
    found = shutil.which(name)
    if found:
        yield Path(found)
    if not sys.platform.startswith("win"):
        return
    local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    program_files = Path(os.environ.get("ProgramFiles") or r"C:\Program Files")
    if name == "deno":
        winget_roots = [local / "Microsoft" / "WinGet",
                        program_files / "WinGet",
                        program_files / "Microsoft" / "WinGet"]
        yield Path.home() / ".deno" / "bin" / "deno.exe"
        if os.environ.get("DENO_INSTALL"):
            yield Path(os.environ["DENO_INSTALL"]) / "bin" / "deno.exe"
        for winget in winget_roots:
            yield winget / "Links" / "deno.exe"
            try:
                for directory in sorted((winget / "Packages").glob("DenoLand.Deno_*")):
                    yield directory / "deno.exe"
            except OSError:
                continue
    elif name == "node":
        yield program_files / "nodejs" / "node.exe"


def runtime_version(name: str, executable: Path) -> tuple[int, int, int] | None:
    if not executable.is_file():
        return None
    try:
        result = subprocess.run(
            [str(executable), "--version"],
            capture_output=True, text=True, errors="replace", timeout=8,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode != 0:
            return None
        pattern = r"^deno\s+(\d+)\.(\d+)\.(\d+)" if name == "deno" else r"^v(\d+)\.(\d+)\.(\d+)"
        match = re.search(pattern, result.stdout.strip())
        if match:
            return tuple(map(int, match.groups()))
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def detect_runtime() -> tuple[str, str, tuple[int, int, int]] | None:
    for name, minimum in MIN_VERSIONS.items():
        seen = set()
        for executable in candidate_paths(name):
            if executable in seen:
                continue
            seen.add(executable)
            version = runtime_version(name, executable)
            if version is not None and version >= minimum:
                return name, str(executable.absolute()), version
    return None


def install_deno() -> bool:
    if not sys.platform.startswith("win"):
        return False
    winget = shutil.which("winget")
    if not winget:
        print("[AVISO] WinGet nao encontrado. Instale o Deno: https://docs.deno.com/runtime/getting_started/installation/")
        return False
    print("Instalando Deno pelo WinGet oficial (necessario para YouTube)...", flush=True)
    try:
        result = subprocess.run(
            [winget, "install", "--id", "DenoLand.Deno", "--exact", "--source", "winget",
             "--accept-package-agreements", "--accept-source-agreements"],
            timeout=600,
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def detect_ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    candidates = [Path(found)] if found else []
    if sys.platform == "win32":
        for env, suffix in (("LOCALAPPDATA", "Microsoft/WinGet/Packages"),
                            ("ProgramFiles", "WinGet/Packages")):
            root = os.environ.get(env)
            if root:
                candidates.extend(sorted((Path(root) / suffix).glob(
                    "Gyan.FFmpeg_*/ffmpeg*/bin/ffmpeg.exe"
                ), reverse=True))
    for path in candidates:
        probe = path.with_name("ffprobe" + path.suffix)
        if not probe.is_file():
            continue
        try:
            for executable in (path, probe):
                subprocess.run([str(executable), "-version"], check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError):
            continue
        return str(path.parent)
    return None


def setup_ffmpeg() -> bool:
    location = detect_ffmpeg()
    if not location and sys.platform == "win32":
        winget = shutil.which("winget")
        if winget:
            print("Instalando FFmpeg pelo WinGet...", flush=True)
            try:
                subprocess.run([winget, "install", "--id", "Gyan.FFmpeg", "--exact",
                                "--source", "winget", "--accept-package-agreements",
                                "--accept-source-agreements"], timeout=600, check=True)
            except (OSError, subprocess.SubprocessError):
                pass
            location = detect_ffmpeg()
    if location:
        print("[OK] FFmpeg e FFprobe disponiveis.")
    else:
        print("[AVISO] FFmpeg/FFprobe indisponiveis. Instale Gyan.FFmpeg ou ajuste o PATH.")
    return bool(location)


def ejs_version() -> str | None:
    try:
        return metadata.version("yt-dlp-ejs")
    except metadata.PackageNotFoundError:
        return None


def setup() -> bool:
    runtime = detect_runtime()
    if runtime is None and sys.platform.startswith("win"):
        install_deno()
        runtime = detect_runtime()
    ejs = ejs_version()
    if runtime:
        name, _, version = runtime
        print("[OK] JavaScript: " + name + " " + ".".join(map(str, version)))
    else:
        print("[AVISO] Nenhum Deno/Node compativel encontrado. YouTube pode ficar indisponivel.")
    if ejs:
        print("[OK] yt-dlp-ejs " + ejs)
    else:
        print("[AVISO] EJS ausente. Reabra iniciar.bat para instalar yt-dlp[default].")
    return bool(runtime and ejs)


if __name__ == "__main__":
    javascript_ready = setup()
    ffmpeg_ready = setup_ffmpeg()
    sys.exit(0 if javascript_ready and ffmpeg_ready else 1)
