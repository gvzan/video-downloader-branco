"""
Video Downloader Branco V10 — extensão Brave
Aplicativo local em Python + CustomTkinter para baixar vídeos em MP4, até 1080p, usando yt-dlp.

Use somente para conteúdo próprio, com autorização, em domínio público ou licenciado
para download. Este app não remove DRM, não contorna paywall/restrições e não deve
ser usado para baixar conteúdo privado, pago, protegido ou sem permissão.

A opção de cookies do navegador usa uma sessão local já existente para sites que
exigem login. Não exporte, envie ou compartilhe seus cookies.
"""

from __future__ import annotations

import html as html_lib
import json
import os
import queue
import re
import subprocess
import sys
import threading
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from http.cookiejar import DefaultCookiePolicy
from io import StringIO
from pathlib import Path
from typing import Any

import customtkinter as ctk
from tkinter import filedialog, messagebox
import yt_dlp
from yt_dlp.utils import DownloadError
from yt_dlp.cookies import CookieLoadError
from runtime_setup import detect_ffmpeg, detect_runtime, ejs_version
from brave_bridge import BraveBridge, BridgeError, site_for_url
from setup_brave import registration_ready
from rate_limit import InstagramCooldown, is_rate_limit, retry_after_seconds


# ──────────────────────────────────────────────────────────────────────────────
# Constantes de aplicação
# ──────────────────────────────────────────────────────────────────────────────

APP_TITLE  = "Video Downloader Branco V10.0.11"
APP_SIZE   = "1120x820"
MIN_SIZE   = (820, 580)

COLORS = {
    "bg":            "#F5F5F4",
    "card":          "#FFFFFF",
    "card_alt":      "#FAFAF9",
    "card_2":        "#EDEDEB",
    "border":        "#E2E2DF",
    "text":          "#171717",
    "muted":         "#626262",
    "muted_light":   "#777777",
    "accent":        "#202020",
    "accent_hover":  "#404040",
    "accent_light":  "#EAEAEA",
    "danger":        "#DC2626",
    "danger_hover":  "#B91C1C",
    "success":       "#23734D",
    "success_hover": "#19583A",
    "warning":       "#F59E0B",
    "link_bg":       "#F7F7F6",
    "link_border":   "#E2E2DF",
}

QUALITY_PRESETS: dict[str, str] = {
    "Automática":       (
        "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/"
        "b[height<=1080][ext=mp4]/"
        "bv*[height<=720]+ba/best"
    ),
    "Até 1080p":        (
        "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/"
        "bv*[height<=1080]+ba/"
        "b[height<=1080][ext=mp4]/b[height<=1080]/b"
    ),
    "Até 720p":         (
        "bv*[height<=720][ext=mp4]+ba[ext=m4a]/"
        "bv*[height<=720]+ba/"
        "b[height<=720][ext=mp4]/b[height<=720]/b"
    ),
    "Até 480p":         (
        "bv*[height<=480][ext=mp4]+ba[ext=m4a]/"
        "bv*[height<=480]+ba/"
        "b[height<=480][ext=mp4]/b[height<=480]/b"
    ),
    "Melhor disponível":"bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b[ext=mp4]/b",
    "Arquivo leve":     "b[height<=720]/b[height<=480]/worst",
}

AUTO_EXTENSION_LABEL = "Automático (Extensão do navegador)"
INSTAGRAM_SESSION_LABEL = "Instagram logado (Extensão do navegador)"
AUTO_COOKIE_LABEL = "Automático (Brave aberto)"
AUTO_FIREFOX_LABEL = "Automático (Firefox logado)"
AUTO_SESSION_MODES = {"auto_file", "auto_firefox", "auto_brave_extension"}
BROWSER_COOKIE_OPTIONS: dict[str, str | None] = {
    AUTO_EXTENSION_LABEL:             "auto_brave_extension",
    INSTAGRAM_SESSION_LABEL:          "auto_brave_extension",
    AUTO_COOKIE_LABEL:                "auto_file",
    AUTO_FIREFOX_LABEL:               "auto_firefox",
    "Não usar login/cookies":         None,
    "Arquivo cookies.txt (Netscape)": "cookies_txt",
    "Firefox (recomendado)":          "firefox",
    "Chrome (feche antes)":           "chrome",
    "Microsoft Edge (feche antes)":   "edge",
    "Brave (feche antes)":            "brave",
    "Vivaldi (feche antes)":          "vivaldi",
    "Opera (feche antes)":            "opera",
    "Safari":                         "safari",
}

CHROMIUM_PROCESS_HINTS: dict[str, list[str]] = {
    "chrome":  ["chrome.exe"],
    "edge":    ["msedge.exe"],
    "brave":   ["brave.exe"],
    "vivaldi": ["vivaldi.exe"],
    "opera":   ["opera.exe", "opera_gx.exe"],
}

ANSI_RE        = re.compile(r"\x1b\[[0-9;]*m")
REDDIT_HOST_RE = re.compile(r"(^|\.)reddit\.com$|(^|\.)redd\.it$", re.IGNORECASE)

DEFAULT_HEADERS: dict[str, str] = {
    "User-Agent":      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept":          "application/json,text/html,video/mp4,*/*",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "Connection":      "close",
}

REDDIT_API_HEADERS: dict[str, str] = {
    "User-Agent":      "VideoDownloaderBranco/9.0 local-app by yt-dlp-user",
    "Accept":          "application/json,text/plain,*/*",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer":         "https://www.reddit.com/",
    "Connection":      "close",
}

REDDIT_BROWSER_HEADERS: dict[str, str] = {
    "User-Agent":              DEFAULT_HEADERS["User-Agent"],
    "Accept":                  "application/json,text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language":         DEFAULT_HEADERS["Accept-Language"],
    "Referer":                 "https://www.reddit.com/",
    "DNT":                     "1",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest":          "document",
    "Sec-Fetch-Mode":          "navigate",
    "Sec-Fetch-Site":          "none",
    "Connection":              "close",
}

INSTAGRAM_HOST_RE = re.compile(r"(^|\.)instagram\.com$", re.IGNORECASE)

# Instagram muda como um camaleão bêbado. Estes cabeçalhos imitam uma navegação
# normal o suficiente para consultar páginas públicas, sem tentar burlar login,
# paywall, DRM ou conteúdo privado.
INSTAGRAM_HEADERS: dict[str, str] = {
    "User-Agent":              DEFAULT_HEADERS["User-Agent"],
    "Accept":                  "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language":         DEFAULT_HEADERS["Accept-Language"],
    "Referer":                 "https://www.instagram.com/",
    "DNT":                     "1",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest":          "document",
    "Sec-Fetch-Mode":          "navigate",
    "Sec-Fetch-Site":          "none",
    "Connection":              "close",
}

INSTAGRAM_GRAPHQL_HEADERS: dict[str, str] = {
    "User-Agent":       DEFAULT_HEADERS["User-Agent"],
    "Accept":           "application/json,*/*",
    "Accept-Language":  DEFAULT_HEADERS["Accept-Language"],
    "Content-Type":     "application/x-www-form-urlencoded",
    "Origin":           "https://www.instagram.com",
    "Referer":          "https://www.instagram.com/",
    "X-IG-App-ID":      "936619743392459",
    "X-FB-Friendly-Name":"PolarisPostActionLoadPostQueryQuery",
    "X-Requested-With": "XMLHttpRequest",
    "Connection":       "close",
}

# Doc_id público conhecido para xdt_shortcode_media. Pode mudar do lado da Meta;
# por isso o app mantém yt-dlp/cookies como fallback e o botão de atualização.
INSTAGRAM_GRAPHQL_DOC_IDS: tuple[str, ...] = (
    "8845758582119845",
)


# ──────────────────────────────────────────────────────────────────────────────
# Helpers globais
# ──────────────────────────────────────────────────────────────────────────────

class DownloadCancelled(Exception):
    """Interrompe o download de forma controlada."""


class InstagramRateLimitError(DownloadError):
    def __init__(self, retry_after: float | None):
        self.retry_after = retry_after
        super().__init__("Instagram: HTTP 429 (excesso de requisições). "
                         "Tentativas interrompidas para não prolongar o bloqueio.")


@dataclass
class UiEvent:
    kind:    str
    payload: Any = None


def strip_ansi(text: object) -> str:
    clean = ANSI_RE.sub("", str(text))
    return clean.replace("\r", "").strip()


def cookie_preferences_path() -> Path:
    if sys.platform.startswith("win"):
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return root / "VideoDownloaderBranco" / "cookie_preferences.json"


def load_cookie_path(config: Path) -> str:
    try:
        data = json.loads(config.read_text(encoding="utf-8"))
        value = data.get("cookie_file") if isinstance(data, dict) else None
        return value if isinstance(value, str) else ""
    except (OSError, ValueError):
        return ""


def load_cookie_mode(config: Path) -> str:
    try:
        data = json.loads(config.read_text(encoding="utf-8"))
        mode = data.get("cookie_mode") if isinstance(data, dict) else None
        # V10 defaults to its requested extension; preserve a previous explicit no-login choice.
        if isinstance(data, dict) and data.get("version") != 10 and mode != "Não usar login/cookies":
            return AUTO_EXTENSION_LABEL
        mode = {"Automático (Extensão Brave)": AUTO_EXTENSION_LABEL, "Instagram logado (Extensão Brave)": INSTAGRAM_SESSION_LABEL}.get(mode, mode)
        if mode in (AUTO_EXTENSION_LABEL, INSTAGRAM_SESSION_LABEL, AUTO_COOKIE_LABEL, AUTO_FIREFOX_LABEL, "Não usar login/cookies"):
            return mode
    except (OSError, ValueError):
        pass
    return AUTO_EXTENSION_LABEL


def save_cookie_path(config: Path, value: str, mode: str = AUTO_EXTENSION_LABEL) -> None:
    # Retain only the user-selected filename and opt-in mode, not cookie contents.
    if mode not in (AUTO_EXTENSION_LABEL, INSTAGRAM_SESSION_LABEL, AUTO_COOKIE_LABEL, AUTO_FIREFOX_LABEL, "Não usar login/cookies"):
        mode = AUTO_EXTENSION_LABEL
    config.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=config.parent, delete=False
        ) as handle:
            temporary = Path(handle.name)
            json.dump({"version": 10, "cookie_file": value, "cookie_mode": mode}, handle, ensure_ascii=False)
        temporary.replace(config)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def valid_cookie_file(value: str) -> Path | None:
    # Check format without reading any session values. Prevent accidentally
    # passing a non-cookie file to yt-dlp, which can update the cookie jar.
    if not value.strip():
        return None
    try:
        candidate = Path(value.strip().strip('"')).expanduser().resolve()
        if not candidate.is_file():
            return None
        with candidate.open("r", encoding="utf-8-sig", errors="replace") as handle:
            header = handle.readline(256).strip()
        if header in ("# Netscape HTTP Cookie File", "# HTTP Cookie File"):
            return candidate
    except (OSError, ValueError, RuntimeError):
        pass
    return None


class SessionLogger:
    """Suppress extractor messages that can contain signed media URLs."""

    def debug(self, message: str) -> None:
        pass

    warning = error = info = debug


class QueueLogger:
    """Logger que joga avisos/erros do yt-dlp na fila de UI."""

    def __init__(self, ui_queue: queue.Queue[UiEvent], *, youtube_probe: bool = False) -> None:
        self.ui_queue = ui_queue
        self.youtube_probe = youtube_probe
        self.title_warning = None

    def debug(self, msg: str) -> None:   return
    def info(self, msg: str) -> None:    return

    def warning(self, msg: str) -> None:
        if self.youtube_probe and "No title found in player responses" in msg:
            self.title_warning = strip_ansi(msg)
            return
        self.ui_queue.put(UiEvent("log", f"⚠️ {strip_ansi(msg)}"))
        lower = str(msg).lower()
        if "challenge solving failed" in lower or "no supported javascript runtime" in lower:
            self.ui_queue.put(UiEvent("log", "   ⚙️ YouTube: verifique JavaScript/EJS. Reabra iniciar.bat para preparar o runtime. Cookies não resolvem este aviso por si só."))
        if VideoDownloaderApp._cookie_error_kind(str(msg)) == "encryption":
            self.ui_queue.put(UiEvent("log", "   O yt-dlp não conseguiu ler cookies protegidos. Se o login falhar, use Firefox logado ou cookies.txt autorizado."))

    def error(self, msg: str) -> None:
        if self.youtube_probe:
            return  # A fila informa a falha definitiva após decidir sobre o login.
        self.ui_queue.put(UiEvent("log", f"❌ {strip_ansi(msg)}"))


# ──────────────────────────────────────────────────────────────────────────────
# Aplicação principal
# ──────────────────────────────────────────────────────────────────────────────

class VideoDownloaderApp(ctk.CTk):

    # ── init ──────────────────────────────────────────────────────────────────

    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")

        self.title(APP_TITLE)
        self._apply_brand_icon()
        self.after(350, self._apply_brand_icon)
        self.geometry(APP_SIZE)
        self.minsize(*MIN_SIZE)
        self.configure(fg_color=COLORS["bg"])

        # Estado
        self.links_queue:          list[str]              = []
        self.log_lines:            list[str]              = []
        self.ui_queue:             queue.Queue[UiEvent]   = queue.Queue()
        self.cancel_event          = threading.Event()
        self.worker_thread:        threading.Thread | None = None
        self._last_target_dir:     Path | None            = None
        self._last_downloaded_file:Path | None            = None
        self._layout_mode:         str | None             = None
        self._brave_bridge:        BraveBridge | None     = None

        # Vars Tkinter
        default_dl   = Path.home() / "Downloads" / "VideoDownloaderBranco"
        self.download_dir_var   = ctk.StringVar(value=str(default_dl))
        self.quality_var        = ctk.StringVar(value="Automática")
        self._cookie_preferences = cookie_preferences_path()
        self._instagram_cooldown = InstagramCooldown(
            self._cookie_preferences.with_name("instagram_retry_after.json"))
        self.cookie_browser_var = ctk.StringVar(value=load_cookie_mode(self._cookie_preferences))
        self.cookie_file_var    = ctk.StringVar(value=load_cookie_path(self._cookie_preferences))
        self.cookie_profile_var = ctk.StringVar(value="")
        self.responsibility_var = ctk.BooleanVar(value=False)
        self.reddit_rescue_var  = ctk.BooleanVar(value=True)

        self._build_ui()
        self._refresh_cookie_hint()
        self._configure_brave_bridge()
        self.protocol("WM_DELETE_WINDOW", self._close_app)
        self.after(120, self._process_ui_queue)
        self.after(300, lambda: self._apply_responsive_layout(force=True))
        self.bind("<Configure>", self._on_resize)

    # ── construção UI ─────────────────────────────────────────────────────────

    def _apply_brand_icon(self) -> None:
        # CustomTkinter may install its default icon shortly after startup.
        from tkinter import PhotoImage, TclError
        assets = Path(__file__).resolve().parent / "assets"
        try:
            if sys.platform == "win32":
                self.iconbitmap(default=str(assets / "branco.ico"))
            else:
                self._brand_icon = PhotoImage(file=str(assets / "branco.png"))
                self.iconphoto(True, self._brand_icon)
        except (TclError, OSError):
            pass

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_header()

        self.main_scroll = ctk.CTkScrollableFrame(
            self,
            fg_color=COLORS["bg"],
            corner_radius=0,
            scrollbar_button_color=COLORS["card_2"],
            scrollbar_button_hover_color=COLORS["border"],
        )
        self.main_scroll.grid(row=1, column=0, sticky="nsew", padx=0, pady=0)
        self.main_scroll.grid_columnconfigure(0, weight=3)
        self.main_scroll.grid_columnconfigure(1, weight=2)

        self.left_card    = self._make_card(self.main_scroll)
        self.right_card   = self._make_card(self.main_scroll)
        self.control_card = self._make_card(self.main_scroll)
        self.log_card     = self._make_card(self.main_scroll)

        self._build_links_card(self.left_card)
        self._build_settings_card(self.right_card)
        self._build_control_card(self.control_card)
        self._build_log_card(self.log_card)

        self._log("✨ V10 iniciado. Adicione links, configure e baixe.")
        self._log(self._ffmpeg_status())

    def _build_header(self) -> None:
        # BRANCO_VISUAL_1
        header = ctk.CTkFrame(self, fg_color=COLORS["card"], corner_radius=0)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(1, weight=1)
        mark = ctk.CTkFrame(header, fg_color=COLORS["accent"], corner_radius=13, width=58, height=58)
        mark.grid(row=0, column=0, rowspan=2, padx=(24, 14), pady=18)
        mark.pack_propagate(False)
        ctk.CTkLabel(mark, text="b/", text_color="#FFFFFF", font=ctk.CTkFont(size=30, weight="bold")).pack(expand=True)
        ctk.CTkLabel(header, text="br/anco", font=ctk.CTkFont(size=32, weight="bold"), text_color=COLORS["text"]).grid(row=0, column=1, sticky="sw", pady=(12, 0))
        ctk.CTkLabel(header, text="VIDEO DOWNLOADER  /  Sua biblioteca, do seu jeito.", font=ctk.CTkFont(size=12), text_color=COLORS["muted"]).grid(row=1, column=1, sticky="nw", pady=(0, 14))
        ctk.CTkLabel(header, text="MP4  ·  V10.0.11", font=ctk.CTkFont(size=12, weight="bold"), text_color=COLORS["muted"]).grid(row=0, column=2, rowspan=2, padx=24)
        ctk.CTkFrame(header, height=1, fg_color=COLORS["border"], corner_radius=0).grid(row=2, column=0, columnspan=3, sticky="ew")

    def _make_card(self, parent: ctk.CTkBaseClass) -> ctk.CTkFrame:
        return ctk.CTkFrame(
            parent,
            fg_color=COLORS["card"],
            border_width=1,
            border_color=COLORS["border"],
            corner_radius=20,
        )

    # ── Card: Adicionar links ──────────────────────────────────────────────────

    def _build_links_card(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)

        # Título
        self._card_title(parent, "01  /  Links", row=0,
                         sub="Cole um link e clique + para adicionar à fila")

        # Campo de entrada + botão +
        entry_row = ctk.CTkFrame(parent, fg_color="transparent")
        entry_row.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 10))
        entry_row.grid_columnconfigure(0, weight=1)

        self.link_entry = ctk.CTkEntry(
            entry_row,
            placeholder_text="https://www.tiktok.com/... ou qualquer link suportado",
            fg_color="#FFFFFF",
            border_color=COLORS["border"],
            border_width=1,
            text_color=COLORS["text"],
            corner_radius=14,
            height=44,
            font=ctk.CTkFont(size=14),
        )
        self.link_entry.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        self.link_entry.bind("<Return>", lambda _e: self._add_link_from_entry())

        ctk.CTkButton(
            entry_row,
            text="+",
            command=self._add_link_from_entry,
            width=44,
            height=44,
            corner_radius=14,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            font=ctk.CTkFont(size=18),
        ).grid(row=0, column=1)

        # Botões auxiliares (colar vários / limpar)
        aux_row = ctk.CTkFrame(parent, fg_color="transparent")
        aux_row.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 10))
        aux_row.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            aux_row,
            text="Colar vários",
            command=self._paste_multiple,
            height=36,
            corner_radius=12,
            fg_color=COLORS["card_alt"],
            hover_color=COLORS["card_2"],
            border_width=1,
            border_color=COLORS["border"],
            text_color=COLORS["text"],
            font=ctk.CTkFont(size=13),
        ).grid(row=0, column=0, sticky="ew", padx=(0, 6))

        ctk.CTkButton(
            aux_row,
            text="Limpar fila",
            command=self._clear_links,
            height=36,
            corner_radius=12,
            fg_color=COLORS["card_alt"],
            hover_color=COLORS["card_2"],
            border_width=1,
            border_color=COLORS["border"],
            text_color=COLORS["muted"],
            font=ctk.CTkFont(size=13),
        ).grid(row=0, column=1, sticky="ew", padx=(6, 0))

        # Contador de links
        self.links_count_label = ctk.CTkLabel(
            parent,
            text="Nenhum link na fila",
            font=ctk.CTkFont(size=12),
            text_color=COLORS["muted_light"],
        )
        self.links_count_label.grid(row=4, column=0, sticky="w", padx=22, pady=(0, 6))

        # Frame scrollável com os links
        self.links_list_frame = ctk.CTkScrollableFrame(
            parent,
            fg_color=COLORS["card_alt"],
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
            scrollbar_button_color=COLORS["card_2"],
            scrollbar_button_hover_color=COLORS["border"],
            height=220,
        )
        self.links_list_frame.grid(row=5, column=0, sticky="nsew", padx=20, pady=(0, 18))
        self.links_list_frame.grid_columnconfigure(0, weight=1)

        self._render_links_list()

    def _render_links_list(self) -> None:
        """Redesenha a lista visual de links na fila."""
        for widget in self.links_list_frame.winfo_children():
            widget.destroy()

        if not self.links_queue:
            ctk.CTkLabel(
                self.links_list_frame,
                text="Nenhum link adicionado ainda.\nCole um link acima e clique +",
                font=ctk.CTkFont(size=13),
                text_color=COLORS["muted_light"],
                justify="center",
            ).pack(pady=30)
            self.links_count_label.configure(text="Nenhum link na fila")
            return

        n = len(self.links_queue)
        self.links_count_label.configure(
            text=f"{n} link{'s' if n != 1 else ''} na fila"
        )

        for idx, url in enumerate(self.links_queue):
            self._make_link_row(self.links_list_frame, idx, url)

    def _make_link_row(self, parent: ctk.CTkFrame, idx: int, url: str) -> None:
        platform = self._detect_platform(url)
        short    = url if len(url) <= 60 else url[:57] + "…"

        row_frame = ctk.CTkFrame(
            parent,
            fg_color=COLORS["link_bg"],
            border_width=1,
            border_color=COLORS["link_border"],
            corner_radius=12,
        )
        row_frame.pack(fill="x", padx=6, pady=4)
        row_frame.grid_columnconfigure(1, weight=1)

        # Número/plataforma
        ctk.CTkLabel(
            row_frame,
            text=f"{idx + 1}",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=COLORS["accent"],
            width=26,
        ).grid(row=0, column=0, sticky="w", padx=(12, 6), pady=10)

        # Info do link
        info_frame = ctk.CTkFrame(row_frame, fg_color="transparent")
        info_frame.grid(row=0, column=1, sticky="ew", pady=6)
        info_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            info_frame,
            text=platform,
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=COLORS["accent"],
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            info_frame,
            text=short,
            font=ctk.CTkFont(size=12),
            text_color=COLORS["muted"],
            anchor="w",
        ).grid(row=1, column=0, sticky="w")

        # Botão remover
        ctk.CTkButton(
            row_frame,
            text="✕",
            command=lambda i=idx: self._remove_link(i),
            width=30,
            height=30,
            corner_radius=8,
            fg_color="transparent",
            hover_color=COLORS["card_2"],
            text_color=COLORS["muted"],
            font=ctk.CTkFont(size=14),
        ).grid(row=0, column=2, padx=(6, 10), pady=8)

    # ── Card: Configurações ───────────────────────────────────────────────────

    def _build_settings_card(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)

        self._card_title(parent, "02  /  Preferências", row=0,
                         sub="Qualidade, cookies e pasta de destino")

        # Qualidade
        self._section_label(parent, "Qualidade do vídeo", row=2)
        self.quality_menu = ctk.CTkOptionMenu(
            parent,
            values=list(QUALITY_PRESETS.keys()),
            variable=self.quality_var,
            fg_color="#FFFFFF",
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            dropdown_fg_color="#FFFFFF",
            text_color=COLORS["text"],
            dropdown_text_color=COLORS["text"],
            corner_radius=14,
            height=42,
            font=ctk.CTkFont(size=14),
        )
        self.quality_menu.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 14))

        # Cookies
        self._section_label(parent, "Login / cookies", row=4)
        self.cookie_menu = ctk.CTkOptionMenu(
            parent,
            values=list(BROWSER_COOKIE_OPTIONS.keys()),
            variable=self.cookie_browser_var,
            command=lambda _v: self._on_cookie_mode_changed(),
            fg_color="#FFFFFF",
            button_color=COLORS["accent"],
            button_hover_color=COLORS["accent_hover"],
            dropdown_fg_color="#FFFFFF",
            text_color=COLORS["text"],
            dropdown_text_color=COLORS["text"],
            corner_radius=14,
            height=42,
            font=ctk.CTkFont(size=14),
        )
        self.cookie_menu.grid(row=5, column=0, sticky="ew", padx=20, pady=(0, 6))

        self.cookie_hint = ctk.CTkLabel(
            parent,
            text="Use sem cookies para links públicos.",
            font=ctk.CTkFont(size=11),
            text_color=COLORS["muted"],
            justify="left",
            anchor="w",
        )
        self.cookie_hint.grid(row=6, column=0, sticky="ew", padx=22, pady=(0, 8))

        # cookies.txt
        cfile_row = ctk.CTkFrame(parent, fg_color="transparent")
        cfile_row.grid(row=7, column=0, sticky="ew", padx=20, pady=(0, 8))
        cfile_row.grid_columnconfigure(0, weight=1)

        self.cookie_file_entry = ctk.CTkEntry(
            cfile_row,
            textvariable=self.cookie_file_var,
            placeholder_text="Arquivo de sessão (opcional)",
            fg_color="#FFFFFF",
            border_color=COLORS["border"],
            text_color=COLORS["text"],
            corner_radius=12,
            height=36,
            font=ctk.CTkFont(size=12),
        )
        self.cookie_file_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ctk.CTkButton(
            cfile_row,
            text="cookies.txt",
            command=self._choose_cookie_file,
            width=106,
            height=36,
            corner_radius=12,
            fg_color=COLORS["card_alt"],
            hover_color=COLORS["card_2"],
            border_width=1,
            border_color=COLORS["border"],
            text_color=COLORS["text"],
            font=ctk.CTkFont(size=12),
        ).grid(row=0, column=1)

        self.brave_profile_entry = ctk.CTkEntry(
            cfile_row,
            textvariable=self.cookie_profile_var,
            placeholder_text="Perfil do Brave (opcional: Default, Profile 1…)",
            fg_color="#FFFFFF",
            border_color=COLORS["border"],
            text_color=COLORS["text"],
            corner_radius=12,
            height=36,
            font=ctk.CTkFont(size=12),
        )
        self.brave_profile_entry.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.brave_profile_entry.grid_remove()

        ctk.CTkButton(
            parent,
            text="❓  Ajuda — erro de cookies",
            command=self._show_cookie_help,
            height=32,
            corner_radius=12,
            fg_color=COLORS["card_alt"],
            hover_color=COLORS["card_2"],
            border_width=1,
            border_color=COLORS["border"],
            text_color=COLORS["muted"],
            font=ctk.CTkFont(size=12),
        ).grid(row=8, column=0, sticky="ew", padx=20, pady=(0, 10))

        self.extension_test_button = ctk.CTkButton(
            parent, text="Testar extensão", command=self._test_brave_extension,
            height=32, corner_radius=12, fg_color=COLORS["card_alt"],
            hover_color=COLORS["card_2"], border_width=1,
            border_color=COLORS["border"], text_color=COLORS["muted"],
            font=ctk.CTkFont(size=12),
        )
        self.extension_test_button.grid(row=12, column=0, sticky="ew", padx=20, pady=(0, 14))

        # Checkbox Reddit rescue
        self.reddit_rescue_checkbox = ctk.CTkCheckBox(
            parent,
            text="Reddit público sem cookies + anti-403",
            variable=self.reddit_rescue_var,
            checkbox_width=18,
            checkbox_height=18,
            corner_radius=6,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            text_color=COLORS["muted"],
            font=ctk.CTkFont(size=12),
        )
        self.reddit_rescue_checkbox.grid(row=9, column=0, sticky="w", padx=22, pady=(0, 14))

        # Pasta de destino
        self._section_label(parent, "Pasta de destino", row=10)

        folder_row = ctk.CTkFrame(parent, fg_color="transparent")
        folder_row.grid(row=11, column=0, sticky="ew", padx=20, pady=(0, 16))
        folder_row.grid_columnconfigure(0, weight=1)

        self.folder_entry = ctk.CTkEntry(
            folder_row,
            textvariable=self.download_dir_var,
            fg_color="#FFFFFF",
            border_color=COLORS["border"],
            text_color=COLORS["text"],
            corner_radius=12,
            height=40,
            font=ctk.CTkFont(size=12),
        )
        self.folder_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ctk.CTkButton(
            folder_row,
            text="Escolher",
            command=self._choose_folder,
            width=92,
            height=40,
            corner_radius=12,
            fg_color=COLORS["card_alt"],
            hover_color=COLORS["card_2"],
            border_width=1,
            border_color=COLORS["border"],
            text_color=COLORS["text"],
            font=ctk.CTkFont(size=13),
        ).grid(row=0, column=1, padx=(0, 8))

        ctk.CTkButton(
            folder_row,
            text="📁",
            command=self._open_output_folder,
            width=40,
            height=40,
            corner_radius=12,
            fg_color=COLORS["success"],
            hover_color=COLORS["success_hover"],
            font=ctk.CTkFont(size=16),
        ).grid(row=0, column=2)

    # ── Card: Controle / Download ─────────────────────────────────────────────

    def _build_control_card(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)

        self._card_title(parent, "03  /  Download", row=0, sub=None)

        # Checkbox de responsabilidade
        terms_outer = ctk.CTkFrame(
            parent,
            fg_color=COLORS["card_alt"],
            border_width=1,
            border_color=COLORS["border"],
            corner_radius=14,
        )
        terms_outer.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 14))
        terms_outer.grid_columnconfigure(1, weight=1)

        self.terms_checkbox = ctk.CTkCheckBox(
            terms_outer,
            text="",
            variable=self.responsibility_var,
            command=self._toggle_download_button,
            checkbox_width=20,
            checkbox_height=20,
            width=24,
            corner_radius=6,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
        )
        self.terms_checkbox.grid(row=0, column=0, sticky="nw", padx=(14, 8), pady=14)

        self.terms_label = ctk.CTkLabel(
            terms_outer,
            text=(
                "Confirmo que sou responsável pelo uso deste programa e que só vou baixar "
                "conteúdo que tenho direito, autorização, licença ou que seja de domínio público."
            ),
            font=ctk.CTkFont(size=12),
            text_color=COLORS["text"],
            justify="left",
            anchor="w",
        )
        self.terms_label.grid(row=0, column=1, sticky="ew", padx=(0, 14), pady=14)
        self.terms_label.bind("<Button-1>", lambda _e: self._toggle_terms_label())

        # Botão principal
        self.download_button = ctk.CTkButton(
            parent,
            text="Baixar fila  ↓",
            command=self._start_downloads,
            height=52,
            corner_radius=16,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            font=ctk.CTkFont(size=16, weight="bold"),
            state="disabled",
        )
        self.download_button.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 10))

        # Botões secundários
        sec_row = ctk.CTkFrame(parent, fg_color="transparent")
        sec_row.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 12))
        sec_row.grid_columnconfigure((0, 1, 2), weight=1)

        self.cancel_button = ctk.CTkButton(
            sec_row,
            text="Cancelar",
            command=self._cancel_downloads,
            height=40,
            corner_radius=14,
            fg_color=COLORS["danger"],
            hover_color=COLORS["danger_hover"],
            font=ctk.CTkFont(size=13, weight="bold"),
            state="disabled",
        )
        self.cancel_button.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        ctk.CTkButton(
            sec_row,
            text="Abrir pasta",
            command=self._open_output_folder,
            height=40,
            corner_radius=14,
            fg_color=COLORS["success"],
            hover_color=COLORS["success_hover"],
            font=ctk.CTkFont(size=13, weight="bold"),
        ).grid(row=0, column=1, sticky="ew", padx=3)

        ctk.CTkButton(
            sec_row,
            text="Último arquivo",
            command=self._open_last_file_folder,
            height=40,
            corner_radius=14,
            fg_color=COLORS["card_alt"],
            hover_color=COLORS["card_2"],
            border_width=1,
            border_color=COLORS["border"],
            text_color=COLORS["text"],
            font=ctk.CTkFont(size=13),
        ).grid(row=0, column=2, sticky="ew", padx=(6, 0))

        # Status + barra de progresso
        self.status_label = ctk.CTkLabel(
            parent,
            text="Pronto para começar.",
            font=ctk.CTkFont(size=13),
            text_color=COLORS["muted"],
            anchor="w",
            justify="left",
        )
        self.status_label.grid(row=4, column=0, sticky="ew", padx=22, pady=(4, 6))

        self.progress_bar = ctk.CTkProgressBar(
            parent,
            mode="determinate",
            height=12,
            corner_radius=10,
            fg_color=COLORS["card_2"],
            progress_color=COLORS["accent"],
        )
        self.progress_bar.grid(row=5, column=0, sticky="ew", padx=20, pady=(0, 20))
        self.progress_bar.set(0.0)

    # ── Card: Log ─────────────────────────────────────────────────────────────

    def _build_log_card(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(1, weight=1)

        self._card_title(parent, "04  /  Atividade", row=0,
                         sub="Histórico completo das operações")

        self.log_box = ctk.CTkTextbox(
            parent,
            height=200,
            corner_radius=14,
            border_width=1,
            border_color=COLORS["border"],
            fg_color=COLORS["card_alt"],
            text_color=COLORS["text"],
            scrollbar_button_color=COLORS["card_2"],
            scrollbar_button_hover_color=COLORS["border"],
            font=ctk.CTkFont(family="Consolas", size=12),
            wrap="word",
        )
        self.log_box.grid(row=1, column=0, sticky="nsew", padx=20, pady=(0, 12))

        # Botões do log
        log_btns = ctk.CTkFrame(parent, fg_color="transparent")
        log_btns.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 16))
        log_btns.grid_columnconfigure((0, 1, 2, 3), weight=1)

        _btn_specs = [
            ("Copiar log",       self._copy_log,          COLORS["card_alt"], COLORS["text"]),
            ("Salvar relatório", self._save_log_report,    COLORS["card_alt"], COLORS["text"]),
            ("Limpar log",       self._clear_log,          COLORS["card_alt"], COLORS["muted"]),
            ("Atualizar yt-dlp", self._update_ytdlp_thread,COLORS["accent"],   "#FFFFFF"),
        ]
        for col, (label, cmd, bg, fg) in enumerate(_btn_specs):
            ctk.CTkButton(
                log_btns,
                text=label,
                command=cmd,
                height=36,
                corner_radius=12,
                fg_color=bg,
                hover_color=COLORS["card_2"] if bg != COLORS["accent"] else COLORS["accent_hover"],
                border_width=1 if bg != COLORS["accent"] else 0,
                border_color=COLORS["border"],
                text_color=fg,
                font=ctk.CTkFont(size=12),
            ).grid(row=0, column=col, sticky="ew", padx=3)

    # ── Helpers de construção ──────────────────────────────────────────────────

    def _card_title(self, parent: ctk.CTkFrame, title: str, row: int,
                    sub: str | None) -> None:
        ctk.CTkLabel(
            parent,
            text=title,
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color=COLORS["text"],
        ).grid(row=row, column=0, sticky="w", padx=22, pady=(20, 2 if sub else 14))

        if sub:
            ctk.CTkLabel(
                parent,
                text=sub,
                font=ctk.CTkFont(size=12),
                text_color=COLORS["muted"],
            ).grid(row=row + 1, column=0, sticky="w", padx=22, pady=(0, 14))

    def _section_label(self, parent: ctk.CTkFrame, text: str, row: int) -> None:
        ctk.CTkLabel(
            parent,
            text=text,
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COLORS["muted"],
        ).grid(row=row, column=0, sticky="w", padx=22, pady=(8, 4))

    # ── Layout responsivo ──────────────────────────────────────────────────────

    def _on_resize(self, _event: object | None = None) -> None:
        self._apply_responsive_layout()
        self._update_wrap_lengths()

    def _apply_responsive_layout(self, force: bool = False) -> None:
        width = max(self.winfo_width(), MIN_SIZE[0])
        mode  = "compact" if width < 1000 else "wide"
        if mode == self._layout_mode and not force:
            return
        self._layout_mode = mode

        for w in (self.left_card, self.right_card, self.control_card, self.log_card):
            w.grid_forget()

        for col in range(2):
            self.main_scroll.grid_columnconfigure(col, weight=0)

        if mode == "compact":
            self.main_scroll.grid_columnconfigure(0, weight=1)
            self.left_card.grid(   row=0, column=0, sticky="nsew", padx=18, pady=(0, 14))
            self.right_card.grid(  row=1, column=0, sticky="nsew", padx=18, pady=(0, 14))
            self.control_card.grid(row=2, column=0, sticky="nsew", padx=18, pady=(0, 14))
            self.log_card.grid(    row=3, column=0, sticky="nsew", padx=18, pady=(0, 18))
        else:
            self.main_scroll.grid_columnconfigure(0, weight=3)
            self.main_scroll.grid_columnconfigure(1, weight=2)
            self.left_card.grid(   row=0, column=0, sticky="nsew", padx=(18, 8),  pady=(0, 14))
            self.right_card.grid(  row=0, column=1, sticky="nsew", padx=(8, 18),  pady=(0, 14))
            self.control_card.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=18, pady=(0, 14))
            self.log_card.grid(    row=2, column=0, columnspan=2, sticky="nsew", padx=18, pady=(0, 18))

        self._update_wrap_lengths()

    def _update_wrap_lengths(self) -> None:
        try:
            ctrl_w = max(self.control_card.winfo_width(), 340)
            wrap   = max(260, ctrl_w - 120)
            self.terms_label.configure(wraplength=wrap)
            self.cookie_hint.configure(wraplength=max(240, self.right_card.winfo_width() - 80))
            self.status_label.configure(wraplength=wrap)
        except Exception:
            pass

    # ── Gestão da fila de links ────────────────────────────────────────────────

    def _add_link_from_entry(self) -> None:
        raw = self.link_entry.get().strip()
        if not raw:
            self._log("⚠️ Cole um link antes de adicionar.")
            return

        urls   = self._extract_urls(raw)
        added  = 0
        skipped = 0

        for url in urls:
            if not url.startswith(("http://", "https://")):
                continue
            if url in self.links_queue:
                skipped += 1
                continue
            self.links_queue.append(url)
            added += 1

        self.link_entry.delete(0, "end")
        self._render_links_list()

        if added:
            self._log(f"➕ {added} link{'s' if added != 1 else ''} adicionado{'s' if added != 1 else ''} à fila.")
        if skipped:
            self._log(f"⚠️ {skipped} link{'s' if skipped != 1 else ''} duplicado{'s' if skipped != 1 else ''} ignorado{'s' if skipped != 1 else ''}.")
        if not added and not skipped:
            self._log("⚠️ Nenhum link válido encontrado. Use URLs que comecem com http:// ou https://")

    def _paste_multiple(self) -> None:
        try:
            text = self.clipboard_get()
        except Exception:
            messagebox.showwarning("Área de transferência", "Não consegui ler da área de transferência.")
            return
        if not text.strip():
            self._log("⚠️ Área de transferência vazia.")
            return

        urls   = self._extract_urls(text)
        added  = 0
        skipped = 0
        for url in urls:
            if url in self.links_queue:
                skipped += 1
            else:
                self.links_queue.append(url)
                added += 1

        self._render_links_list()
        self._log(f"📋 Colados: {added} novo{'s' if added != 1 else ''}, {skipped} duplicado{'s' if skipped != 1 else ''} ignorado{'s' if skipped != 1 else ''}.")

    def _remove_link(self, idx: int) -> None:
        if 0 <= idx < len(self.links_queue):
            removed = self.links_queue.pop(idx)
            self._render_links_list()
            self._log(f"🗑️ Removido: {removed}")

    def _clear_links(self) -> None:
        if not self.links_queue:
            return
        n = len(self.links_queue)
        self.links_queue.clear()
        self._render_links_list()
        self._log(f"🧹 Fila limpa ({n} link{'s' if n != 1 else ''} removido{'s' if n != 1 else ''}).")

    # ── Ações de pasta ─────────────────────────────────────────────────────────

    def _choose_folder(self) -> None:
        selected = filedialog.askdirectory(title="Escolha a pasta para salvar os vídeos")
        if selected:
            self.download_dir_var.set(selected)
            self._last_target_dir = Path(selected)

    def _open_output_folder(self) -> None:
        target = self._last_target_dir or Path(self.download_dir_var.get()).expanduser()
        self._open_path(target)

    def _open_last_file_folder(self) -> None:
        if not self._last_downloaded_file:
            self._log("⚠️ Nenhum arquivo baixado nesta sessão.")
            return
        folder = self._last_downloaded_file.parent
        if folder.exists():
            self._open_path(folder)
        else:
            self._log("⚠️ A pasta do último arquivo não existe mais.")

    def _open_path(self, path: Path) -> None:
        try:
            path.mkdir(parents=True, exist_ok=True)
            if sys.platform.startswith("win"):
                os.startfile(str(path))            # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.run(["open", str(path)], check=False)
            else:
                subprocess.run(["xdg-open", str(path)], check=False)
        except Exception as exc:
            messagebox.showerror("Não consegui abrir", str(exc))

    # ── Cookies ────────────────────────────────────────────────────────────────

    def _choose_cookie_file(self) -> None:
        selected = filedialog.askopenfilename(
            title="Escolha um arquivo cookies.txt em formato Netscape",
            filetypes=[("Cookies Netscape", "*.txt"), ("Todos os arquivos", "*.*")],
        )
        if selected:
            path = valid_cookie_file(selected)
            if path is None:
                messagebox.showwarning("Arquivo inválido", "Escolha um cookies.txt válido em formato Netscape.")
                return
            self.cookie_file_var.set(str(path))
            if BROWSER_COOKIE_OPTIONS.get(self.cookie_browser_var.get()) != "cookies_txt":
                self.cookie_browser_var.set(AUTO_COOKIE_LABEL)
            self._on_cookie_mode_changed()

    def _configure_brave_bridge(self) -> None:
        if BROWSER_COOKIE_OPTIONS.get(self.cookie_browser_var.get()) != "auto_brave_extension":
            if self._brave_bridge is not None:
                self._brave_bridge.close()
                self._brave_bridge = None
            return
        if self._brave_bridge is None:
            bridge = BraveBridge()
            try:
                bridge.start()
                self._brave_bridge = bridge
                self._log("🔌 Integração local pronta. No Brave, Chrome ou Edge, ative a extensão e autorize somente o site desejado.")
            except BridgeError as exc:
                bridge.close()
                self._log(f"⚠️ {exc}. Links públicos continuam disponíveis.")

    def _test_brave_extension(self) -> None:
        if not self._is_worker_running():
            self._configure_brave_bridge()
        bridge = self._brave_bridge
        site = next((site for url in self.links_queue if (site := site_for_url(url))), None)
        self.extension_test_button.configure(state="disabled")

        def test():
            lines = []
            try:
                lines.append("Registro do host: " + (
                    "confirmado" if registration_ready() else "ausente ou incorreto. Execute iniciar.bat."
                ))
                if bridge is None:
                    lines.append("Conexão: selecione Automático (Extensão do navegador).")
                else:
                    try:
                        permission, session = bridge.diagnose(site)
                        lines.append("Conexão: confirmada pelo host nativo.")
                        if site:
                            permissions = {"granted": "concedida", "required": "autorize no painel da extensão",
                                           "not_checked": "não verificada", "unavailable": "indisponível"}
                            sessions = {"present": "cookies presentes, login não confirmado",
                                        "empty": "nenhum cookie elegível encontrado",
                                        "not_checked": "não consultada", "unavailable": "indisponível"}
                            lines.extend((f"Permissão ({site}): {permissions[permission]}.",
                                          f"Sessão: {sessions[session]}."))
                        else:
                            lines.append("Adicione um link compatível à fila para testar permissão e sessão.")
                    except BridgeError as error:
                        lines.append(f"Conexão: {error}")
                runtime = detect_runtime()
                lines.append("JavaScript: " + (runtime[0] if runtime else "Deno/Node compatível ausente"))
                lines.append("EJS: " + ("disponível" if ejs_version() else "ausente"))
                lines.append("FFmpeg/FFprobe: " + ("disponíveis" if detect_ffmpeg() else "ausentes"))
            except Exception:
                lines.append("Diagnóstico interrompido. Execute iniciar.bat para verificar as dependências.")
            self.ui_queue.put(UiEvent("extension_test", "\n".join(lines)))

        threading.Thread(target=test, daemon=True).start()

    def _close_app(self) -> None:
        self.cancel_event.set()
        if self._brave_bridge is not None:
            self._brave_bridge.close()
        self.destroy()

    def _on_cookie_mode_changed(self) -> None:
        self._remember_cookie_path()
        self._refresh_cookie_hint()
        if not self._is_worker_running():
            self._configure_brave_bridge()

    def _remember_cookie_path(self) -> None:
        selected = self.cookie_file_var.get().strip()
        path = valid_cookie_file(selected)
        # Preserve a temporarily missing path so the user can replace the file
        # in place; an empty input explicitly forgets the saved path.
        value = str(path) if path is not None else selected
        try:
            save_cookie_path(self._cookie_preferences, value, self.cookie_browser_var.get())
        except OSError:
            self._log("⚠️ Não consegui salvar a preferência de cookies. A sessão atual ainda pode ser usada.")

    def _refresh_cookie_hint(self) -> None:
        sel = self.cookie_browser_var.get()
        if BROWSER_COOKIE_OPTIONS.get(sel) == "brave":
            self.brave_profile_entry.grid()
            text = "Use o perfil de brave://version. Se houver erro de acesso, feche o Brave por completo."
        else:
            self.brave_profile_entry.grid_remove()
            if sel == INSTAGRAM_SESSION_LABEL:
                text = "Instagram: usa diretamente a sessão autorizada da extensão. Outros sites continuam no modo automático."
            elif sel == AUTO_EXTENSION_LABEL:
                text = "Navegador aberto: autorize o site na extensão uma vez. A sessão será usada apenas se o site solicitar login."
            elif sel == AUTO_COOKIE_LABEL:
                text = ("Brave pode ficar aberto. Público primeiro; arquivo de sessão só se precisar de login."
                        if self.cookie_file_var.get().strip() else
                        "Brave pode ficar aberto. Para login, selecione um cookies.txt uma vez.")
            elif sel == AUTO_FIREFOX_LABEL:
                text = "Brave aberto: entre no site pelo Firefox uma vez. Login usado só quando necessário."
            elif "cookies.txt" in sel:
                text = "Modo mais estável: sem dependência de navegador aberto."
            elif any(b in sel for b in ("Chrome", "Edge", "Vivaldi", "Opera")):
                text = "Feche TODAS as janelas desse navegador antes de baixar."
            elif "Firefox" in sel:
                text = "Firefox costuma funcionar melhor no Windows com yt-dlp."
            else:
                text = "Use sem cookies para links públicos. Cookies só quando o site exige login."
        self.cookie_hint.configure(text=text)

    def _show_cookie_help(self) -> None:
        messagebox.showinfo(
            "Ajuda para cookies",
            "Automático (Extensão do navegador): abra brave://extensions, chrome://extensions ou edge://extensions e carregue a pasta extensao_brave. "
            "Abra a extensão, conecte ao programa e autorize o site desejado. O navegador fica aberto; "
            "a sessão é consultada apenas quando o site pedir login.\n\n"
              "Instagram logado (Extensão do navegador): autorize Instagram na extensão e use este modo "
              "para tentar diretamente com sua sessão, sem tentativa pública inicial. "
              "Se houver HTTP 429 mesmo com login, aguarde a liberação pelo Instagram.\n\n"
            "Modo Automático (Brave aberto): tenta sem cookies primeiro. Se o site pedir login, "
            "usa o cookies.txt selecionado. O caminho e o modo escolhido ficam salvos, não os cookies.\n"
            "Renove o arquivo apenas quando a sessão deixar de funcionar.\n\n"
            "Sem exportar arquivos: escolha Automático (Firefox logado) e entre no site "
            "pelo Firefox usando sua própria conta. O Brave pode continuar aberto.\n\n"
            "Leitura direta do Brave: abra brave://version e veja o Caminho do perfil.\n"
            "Preencha o caminho (ou Default / Profile 1) no campo opcional.\n\n"
            "Erro de acesso/cópia: feche o Brave por completo, inclusive na bandeja.\n"
            "Erro DPAPI ou v20: pode ser a proteção dos cookies do Chromium. "
            "Fechar o navegador não resolve a criptografia.\n\n"
            "Links públicos: tente sem cookies. Para login obrigatório, use Firefox "
            "logado ou um cookies.txt autorizado em formato Netscape.\n"
            "Depois de atualizar o yt-dlp, feche e abra o programa.\n\n"
            "Cookies são como senha de sessão. Nunca compartilhe.",
        )

    # ── Controle de download ────────────────────────────────────────────────────

    def _toggle_terms_label(self) -> None:
        self.responsibility_var.set(not self.responsibility_var.get())
        self._toggle_download_button()

    def _toggle_download_button(self) -> None:
        if self.responsibility_var.get() and not self._is_worker_running():
            self.download_button.configure(state="normal")
        else:
            self.download_button.configure(state="disabled")

    def _start_downloads(self) -> None:
        if self._is_worker_running():
            return

        if not self.responsibility_var.get():
            messagebox.showwarning("Responsabilidade necessária",
                                   "Confirme a responsabilidade antes de baixar.")
            return

        if not self.links_queue:
            messagebox.showwarning("Fila vazia",
                                   "Adicione pelo menos um link à fila antes de baixar.")
            return

        target_dir = Path(self.download_dir_var.get()).expanduser()
        try:
            target_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            messagebox.showerror("Pasta inválida", f"Não consegui criar/acessar a pasta:\n{exc}")
            return

        self._remember_cookie_path()
        self._configure_brave_bridge()
        self._last_target_dir = target_dir
        self.cancel_event.clear()
        self.progress_bar.set(0.0)
        self.status_label.configure(text="Preparando downloads…")
        self.download_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self._log(f"📦 {len(self.links_queue)} link(s) na fila. Iniciando…")

        urls_snapshot = list(self.links_queue)

        self.worker_thread = threading.Thread(
            target=self._download_worker,
            args=(
                urls_snapshot,
                target_dir,
                self.quality_var.get(),
                self.cookie_browser_var.get(),
                self.cookie_file_var.get().strip(),
                self.reddit_rescue_var.get(),
                self.cookie_profile_var.get().strip(),
            ),
            daemon=True,
        )
        self.worker_thread.start()

    def _cancel_downloads(self) -> None:
        if self._is_worker_running():
            self.cancel_event.set()
            self.cancel_button.configure(state="disabled")
            self.status_label.configure(text="Cancelando assim que o download permitir…")
            self._log("🛑 Cancelamento solicitado.")

    # ── Log / Relatório ────────────────────────────────────────────────────────

    def _log(self, message: str) -> None:
        clean = strip_ansi(message).rstrip()
        self.log_lines.append(clean)
        self.log_box.configure(state="normal")
        self.log_box.insert("end", clean + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _copy_log(self) -> None:
        text = "\n".join(self.log_lines).strip()
        if not text:
            self._log("⚠️ Log vazio.")
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self._log("📋 Log copiado para a área de transferência.")

    def _save_log_report(self) -> None:
        out_dir = Path(self.download_dir_var.get()).expanduser() / "relatorios"
        out_dir.mkdir(parents=True, exist_ok=True)
        ts       = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = out_dir / f"relatorio_download_{ts}.txt"
        filename.write_text("\n".join(self.log_lines), encoding="utf-8")
        self._log(f"💾 Relatório salvo em: {filename}")
        self._open_path(out_dir)

    def _clear_log(self) -> None:
        self.log_lines.clear()
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    # ── Atualizar yt-dlp ───────────────────────────────────────────────────────

    def _update_ytdlp_thread(self) -> None:
        if self._is_worker_running():
            self._log("⚠️ Não é possível atualizar o yt-dlp durante um download.")
            return
        threading.Thread(target=self._update_ytdlp_worker, daemon=True).start()

    def _update_ytdlp_worker(self) -> None:
        self.ui_queue.put(UiEvent("log", "🔄 Atualizando yt-dlp…"))
        try:
            result = subprocess.run(
                [sys.executable, "-m", "pip", "install", "-U", "yt-dlp[default]"],
                capture_output=True,
                text=True,
                timeout=300,
            )
            if result.stdout:
                for line in result.stdout.strip().splitlines():
                    self.ui_queue.put(UiEvent("log", f"   {line}"))
            if result.stderr:
                for line in result.stderr.strip().splitlines()[:6]:
                    self.ui_queue.put(UiEvent("log", f"   {line}"))
            if result.returncode == 0:
                self.ui_queue.put(UiEvent("log", "✅ yt-dlp atualizado. Feche e reabra o programa para carregar a nova versão."))
            else:
                self.ui_queue.put(UiEvent("log", f"❌ yt-dlp retornou código {result.returncode}."))
        except Exception as exc:
            self.ui_queue.put(UiEvent("log", f"❌ Falha ao atualizar yt-dlp: {exc}"))

    # ── Processamento de eventos de UI ─────────────────────────────────────────

    def _process_ui_queue(self) -> None:
        try:
            while True:
                event = self.ui_queue.get_nowait()
                if event.kind == "log":
                    self._log(str(event.payload))
                elif event.kind == "status":
                    self.status_label.configure(text=str(event.payload))
                elif event.kind == "progress":
                    self.progress_bar.set(float(event.payload))
                elif event.kind == "extension_test":
                    self.extension_test_button.configure(state="normal")
                    messagebox.showinfo("Testar extensão", str(event.payload), parent=self)
                elif event.kind == "done":
                    self._on_done(event.payload)
        except queue.Empty:
            pass
        finally:
            self.after(120, self._process_ui_queue)

    def _on_done(self, payload: dict[str, Any]) -> None:
        self.cancel_button.configure(state="disabled")
        self.worker_thread = None
        self._toggle_download_button()

        successes = payload.get("successes", 0)
        failures  = payload.get("failures",  0)
        deferred  = payload.get("deferred", 0)
        pending = f"  Adiados: {deferred}" if deferred else ""
        cancelled = payload.get("cancelled", False)
        target    = payload.get("target_dir", "")

        if cancelled:
            self.status_label.configure(text=f"Cancelado — Concluídos: {successes}  Falhas: {failures}{pending}")
            self._log(f"🟡 Cancelado. Arquivos salvos em: {target}")
        else:
            self.status_label.configure(text=f"Fila concluída — Sucessos: {successes}  Falhas: {failures}{pending}")
            summary = f"🏁 Fila concluída — Sucessos: {successes}  Falhas: {failures}{pending}"
            self._log(summary + (f". Arquivos em: {target}" if successes else ". Nenhum download concluído."))

    # ── Helpers de download ────────────────────────────────────────────────────

    def _ffmpeg_status(self) -> str:
        if detect_ffmpeg():
            return "✅ FFmpeg encontrado. MP4/mesclagem funcionarão corretamente."
        return "⚠️ FFmpeg ou FFprobe indisponível. Alguns downloads podem falhar ao mesclar áudio+vídeo em MP4."

    def _is_worker_running(self) -> bool:
        return self.worker_thread is not None and self.worker_thread.is_alive()

    @staticmethod
    def _extract_urls(text: str) -> list[str]:
        raw = re.findall(r"https?://[^\s<>'\"]+", text, flags=re.IGNORECASE)
        seen:    set[str]  = set()
        cleaned: list[str] = []
        for url in raw:
            url = url.strip().rstrip(".,;)]}")
            if url and url not in seen:
                cleaned.append(url)
                seen.add(url)
        return cleaned

    @staticmethod
    def _detect_platform(url: str) -> str:
        lower = url.lower()
        if "tiktok.com"    in lower: return "TikTok"
        if "reddit.com"    in lower: return "Reddit"
        if "redd.it"       in lower: return "Reddit"
        if "youtube.com"   in lower: return "YouTube"
        if "youtu.be"      in lower: return "YouTube"
        if "instagram.com" in lower: return "Instagram"
        if "facebook.com"  in lower: return "Facebook"
        if "fb.watch"      in lower: return "Facebook"
        if "twitter.com"   in lower: return "X / Twitter"
        if "x.com"         in lower: return "X / Twitter"
        if "twitch.tv"     in lower: return "Twitch"
        if "vimeo.com"     in lower: return "Vimeo"
        try:
            host = urllib.parse.urlparse(url).netloc.replace("www.", "")
            return host.split(".")[0].capitalize() if host else "Link"
        except Exception:
            return "Link"

    # ── Instagram público / fallback ───────────────────────────────────────────

    @staticmethod
    def _is_instagram_url(url: str) -> bool:
        try:
            host = urllib.parse.urlparse(url).netloc.lower().split(":", 1)[0]
        except Exception:
            return False
        return bool(INSTAGRAM_HOST_RE.search(host))

    @staticmethod
    def _instagram_shortcode(url: str) -> str | None:
        try:
            path = urllib.parse.urlparse(url).path or ""
        except Exception:
            path = url
        match = re.search(r"/(?:reel|p|tv)/([A-Za-z0-9_-]+)", path)
        return match.group(1) if match else None

    @staticmethod
    def _strip_tracking_query(url: str) -> str:
        parsed = urllib.parse.urlparse(url)
        clean_query = []
        tracking_keys = {"igsh", "fbclid", "gclid", "p", "impressionid"}
        if VideoDownloaderApp._is_instagram_url(url) and VideoDownloaderApp._instagram_shortcode(url):
            tracking_keys.update({"knvt", "avpt"})
        for key, value in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True):
            if key.lower().startswith("utm_") or key.lower() in tracking_keys:
                continue
            clean_query.append((key, value))
        return urllib.parse.urlunparse(parsed._replace(query=urllib.parse.urlencode(clean_query, doseq=True), fragment=""))

    @staticmethod
    def _instagram_url_variants(url: str) -> list[str]:
        parsed = urllib.parse.urlparse(url)
        shortcode = VideoDownloaderApp._instagram_shortcode(url)
        base_clean = VideoDownloaderApp._strip_tracking_query(url)
        cands = [base_clean]
        if shortcode:
            cands += [
                f"https://www.instagram.com/reel/{shortcode}/",
                f"https://www.instagram.com/p/{shortcode}/",
                f"https://www.instagram.com/reel/{shortcode}/embed/",
            ]
        if parsed.netloc and parsed.path:
            cands.append(urllib.parse.urlunparse(("https", parsed.netloc, parsed.path, "", "", "")))
        seen: set[str] = set()
        return [c for c in cands if c and not (c in seen or seen.add(c))]  # type: ignore[func-returns-value]

    @staticmethod
    def _decode_possible_json_string(value: str) -> str:
        value = value.replace("\\/", "/").replace("\\u0026", "&")
        try:
            return json.loads(f'"{value}"')
        except Exception:
            return html_lib.unescape(value)

    @staticmethod
    def _is_instagram_video_direct_url(url: str) -> bool:
        if not isinstance(url, str) or not url.startswith("http"):
            return False
        lower = url.lower().split("?", 1)[0]
        return lower.endswith((".mp4", ".m3u8", ".mpd")) or any(ext in lower for ext in (".mp4", ".m3u8", ".mpd"))

    def _fetch_instagram_graphql(self, shortcode: str, doc_id: str) -> Any:
        endpoint = "https://www.instagram.com/graphql/query"
        variables_list: list[dict[str, Any]] = [
            {"shortcode": shortcode, "__relay_internal__pv__PolarisIsLoggedInrelayprovider": False},
            {"shortcode": shortcode},
        ]
        last_error: Exception | None = None
        for variables in variables_list:
            body = urllib.parse.urlencode({
                "doc_id": doc_id,
                "variables": json.dumps(variables, separators=(",", ":"), ensure_ascii=False),
            }).encode("utf-8")
            headers = dict(INSTAGRAM_GRAPHQL_HEADERS)
            headers["Referer"] = f"https://www.instagram.com/reel/{shortcode}/"
            try:
                req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=30) as resp:
                    raw = resp.read()
                return json.loads(raw.decode("utf-8", errors="replace"))
            except Exception as exc:
                self._stop_instagram_rate_limit(exc)
                last_error = exc
        raise RuntimeError(f"GraphQL Instagram falhou: {strip_ansi(last_error)}")

    def _extract_instagram_media_from_graphql(self, data: Any, shortcode: str) -> dict[str, Any]:
        videos: list[str] = []
        titles: list[str] = []

        for item in self._walk_dicts(data):
            # Formato atual mais comum: data.xdt_shortcode_media.video_url
            for key in ("video_url", "playback_url", "url"):
                value = item.get(key)
                if isinstance(value, str):
                    value = self._decode_possible_json_string(value).replace("&amp;", "&")
                    if self._is_instagram_video_direct_url(value):
                        videos.append(value)

            # Alguns retornos trazem lista video_versions: [{url: ...}]
            versions = item.get("video_versions")
            if isinstance(versions, list):
                for version in versions:
                    if isinstance(version, dict) and isinstance(version.get("url"), str):
                        value = self._decode_possible_json_string(version["url"]).replace("&amp;", "&")
                        if self._is_instagram_video_direct_url(value):
                            videos.append(value)

            caption = item.get("caption")
            if isinstance(caption, dict):
                text = caption.get("text")
                if isinstance(text, str) and text.strip():
                    titles.append(text.strip()[:80])
            edge_caption = item.get("edge_media_to_caption")
            try:
                text = edge_caption["edges"][0]["node"]["text"]
                if isinstance(text, str) and text.strip():
                    titles.append(text.strip()[:80])
            except Exception:
                pass

        seen: set[str] = set()
        clean_videos = [v for v in videos if not (v in seen or seen.add(v))]  # type: ignore[func-returns-value]
        if not clean_videos:
            raise RuntimeError("GraphQL respondeu, mas sem video_url utilizável")
        return {
            "title": titles[0] if titles else "instagram_reel",
            "id": shortcode,
            "media_url": clean_videos[0],
            "kind": "instagram_graphql",
            "all_media_urls": clean_videos,
        }

    def _extract_instagram_media_from_html(self, html_text: str, shortcode: str) -> dict[str, Any]:
        text = html_lib.unescape(html_text).replace("\\/", "/").replace("\\u0026", "&")
        patterns = [
            r'"video_url"\s*:\s*"([^"\\]*(?:\\.[^"\\]*)*)"',
            r'"contentUrl"\s*:\s*"([^"\\]*(?:\\.[^"\\]*)*)"',
            r'"playback_url"\s*:\s*"([^"\\]*(?:\\.[^"\\]*)*)"',
            r'https?://[^"\'<>{}\s]+?\.mp4[^"\'<>{}\s]*',
        ]
        found: list[str] = []
        for pattern in patterns:
            for match in re.findall(pattern, text, flags=re.IGNORECASE):
                candidate = match if isinstance(match, str) else match[0]
                candidate = self._decode_possible_json_string(candidate).replace("&amp;", "&")
                candidate = candidate.rstrip('\\",\';) ]}')
                if self._is_instagram_video_direct_url(candidate):
                    found.append(candidate)
        seen: set[str] = set()
        clean = [v for v in found if not (v in seen or seen.add(v))]  # type: ignore[func-returns-value]
        if not clean:
            raise RuntimeError("HTML lido, mas sem video_url pública")
        return {"title": "instagram_reel", "id": shortcode, "media_url": clean[0], "kind": "instagram_html", "all_media_urls": clean}

    def _download_instagram_public_fallback(self, url: str, target_dir: Path) -> Path:
        shortcode = self._instagram_shortcode(url)
        if not shortcode:
            raise RuntimeError("não consegui extrair o shortcode do Instagram")

        last_error: Exception | None = None
        info: dict[str, Any] | None = None

        for doc_id in INSTAGRAM_GRAPHQL_DOC_IDS:
            if self.cancel_event.is_set():
                raise DownloadCancelled()
            self.ui_queue.put(UiEvent("log", f"   Tentando Instagram GraphQL público doc_id={doc_id}…"))
            try:
                data = self._fetch_instagram_graphql(shortcode, doc_id)
                info = self._extract_instagram_media_from_graphql(data, shortcode)
                break
            except Exception as exc:
                self._stop_instagram_rate_limit(exc)
                last_error = exc
                self.ui_queue.put(UiEvent("log", f"   Não serviu: {strip_ansi(exc)}"))

        if not info:
            for html_url in self._instagram_url_variants(url):
                if self.cancel_event.is_set():
                    raise DownloadCancelled()
                self.ui_queue.put(UiEvent("log", f"   Tentando Instagram HTML: {html_url}"))
                try:
                    req = urllib.request.Request(html_url, headers=dict(INSTAGRAM_HEADERS))
                    with urllib.request.urlopen(req, timeout=30) as resp:
                        html_text = resp.read().decode("utf-8", errors="replace")
                    info = self._extract_instagram_media_from_html(html_text, shortcode)
                    break
                except Exception as exc:
                    self._stop_instagram_rate_limit(exc)
                    last_error = exc
                    self.ui_queue.put(UiEvent("log", f"   Não serviu: {strip_ansi(exc)}"))

        if not info:
            raise RuntimeError(f"Instagram público não entregou video_url. Último erro: {strip_ansi(last_error)}")

        title_safe = self._safe_filename(str(info.get("title") or "instagram_reel"), "instagram_reel")
        post_id = self._safe_filename(str(info.get("id") or shortcode), shortcode)
        media_url = str(info["media_url"]).replace("&amp;", "&")
        self.ui_queue.put(UiEvent("log", f"   Mídia via {info.get('kind', 'instagram')}: {media_url[:160]}..."))

        lower_path = urllib.parse.urlparse(media_url).path.lower()
        if lower_path.endswith((".m3u8", ".mpd")):
            local_opts = {
                "format": "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b[ext=mp4]/b",
                "outtmpl": str(target_dir / f"{title_safe} [instagram_{post_id}].%(ext)s"),
                "merge_output_format": "mp4",
                "remuxvideo": "mp4",
                "noplaylist": True,
                "windowsfilenames": True,
                "quiet": True,
                "no_warnings": False,
                "logger": QueueLogger(self.ui_queue),
                "progress_hooks": [self._progress_hook],
                "http_headers": dict(INSTAGRAM_HEADERS, Referer=url),
            }
            self._try_ytdlp_download(media_url, self._instagram_request_options(local_opts))
            candidates_out = sorted(
                target_dir.glob(f"{title_safe} [instagram_{post_id}]*"),
                key=lambda p: p.stat().st_mtime, reverse=True,
            )
            return candidates_out[0] if candidates_out else target_dir / f"{title_safe} [instagram_{post_id}].mp4"

        output_path = target_dir / f"{title_safe} [instagram_{post_id}].mp4"
        self._download_direct_file(media_url, output_path, referer=url, extra_headers=dict(INSTAGRAM_HEADERS))
        return output_path

    @staticmethod
    def _is_rate_limit(error: Any) -> bool:
        return is_rate_limit(error)

    @classmethod
    def _stop_instagram_rate_limit(cls, error: Any) -> None:
        if isinstance(error, InstagramRateLimitError):
            raise error from None
        if cls._is_rate_limit(error):
            raise InstagramRateLimitError(retry_after_seconds(error)) from None

    @staticmethod
    def _instagram_request_options(opts: dict[str, Any]) -> dict[str, Any]:
        # Do not let yt-dlp retry a throttled Instagram download internally.
        return dict(opts, retries=0, fragment_retries=0, extractor_retries=0,
                    file_access_retries=0, concurrent_fragment_downloads=1,
                    skip_unavailable_fragments=False)

    def _record_instagram_limit(self, error: Any) -> None:
        wait = retry_after_seconds(error)
        stored = self._instagram_cooldown.record(wait)
        remaining = self._instagram_cooldown.remaining()
        self.ui_queue.put(UiEvent("log", "Instagram: HTTP 429 (excesso de requisições). "
            "Tentativas interrompidas para não prolongar o bloqueio."))
        if remaining:
            self.ui_queue.put(UiEvent("log", f"   Instagram pausado por {remaining // 60} min {remaining % 60:02d} s "
                "(Retry-After do servidor). O prazo não garante a liberação; aguarde e tente manualmente depois."))
        else:
            self.ui_queue.put(UiEvent("log", "   Sem prazo de espera ativo informado pelo Instagram. "
                "Não há bloqueio fixo do aplicativo: quando achar adequado, inicie uma nova fila manualmente. "
                "Evite insistir se o HTTP 429 persistir."))
        self.ui_queue.put(UiEvent("log", "   Os demais links do Instagram nesta fila serão adiados. "
            "Outras plataformas continuam normalmente."))
        if not stored:
            self.ui_queue.put(UiEvent("log", "   Aviso: não foi possível salvar a pausa no disco; "
                "ela permanece ativa nesta execução."))

    def _download_instagram_smart(
        self,
        url: str,
        target_dir: Path,
        ydl_opts: dict[str, Any],
        cookie_browser_label: str,
        browser_for_cookies: str | None,
    ) -> Path | None:
        ydl_opts = self._instagram_request_options(ydl_opts)
        if cookie_browser_label == INSTAGRAM_SESSION_LABEL:
            self.ui_queue.put(UiEvent("log", "🔐 Instagram: usando diretamente a sessão escolhida, sem tentativa pública."))
            self._try_saved_session(self._strip_tracking_query(url), ydl_opts, "auto_brave_extension")
            return None
        auth_needed = False
        public_opts = self._copy_without_cookie_options(ydl_opts)
        public_opts["http_headers"] = dict(INSTAGRAM_HEADERS)

        self.ui_queue.put(UiEvent("log", "🛟 Instagram público: tentando yt-dlp sem cookies e sem rastreadores…"))
        for candidate in self._instagram_url_variants(url)[:3]:
            try:
                self.ui_queue.put(UiEvent("log", f"   Tentando URL limpa: {candidate}"))
                self._try_ytdlp_download(candidate, public_opts)
                return None
            except DownloadCancelled:
                raise
            except (DownloadError, Exception) as exc:
                self._stop_instagram_rate_limit(exc)
                auth_needed |= self._looks_like_auth_required(str(exc))
                self.ui_queue.put(UiEvent("log", f"   yt-dlp público falhou: {strip_ansi(exc)}"))

        self.ui_queue.put(UiEvent("log", "🧭 Tentando resgate Instagram público por GraphQL/HTML…"))
        try:
            return self._download_instagram_public_fallback(url, target_dir)
        except DownloadCancelled:
            raise
        except Exception as exc:
            self._stop_instagram_rate_limit(exc)
            auth_needed |= self._looks_like_auth_required(str(exc))
            self.ui_queue.put(UiEvent("log", f"   Resgate Instagram público falhou: {strip_ansi(exc)}"))

        if browser_for_cookies in AUTO_SESSION_MODES:
            if auth_needed:
                self._try_saved_session(self._strip_tracking_query(url), ydl_opts, browser_for_cookies)
                return None
            raise DownloadError("Instagram público falhou sem indicação clara de login. Atualize o yt-dlp ou, se tiver autorização, selecione Arquivo cookies.txt manualmente.")

        has_cookie = "cookiesfrombrowser" in ydl_opts or "cookiefile" in ydl_opts
        if has_cookie:
            self.ui_queue.put(UiEvent("log", f"🔐 Tentando Instagram com cookies: {cookie_browser_label}"))
            self._try_ytdlp_download(self._strip_tracking_query(url), ydl_opts)
            return None

        raise DownloadError("Instagram público falhou. Tente Atualizar yt-dlp; se continuar, use Firefox logado ou cookies.txt.")

    def _emit_instagram_help(self, cookie_browser_label: str) -> None:
        self.ui_queue.put(UiEvent("log", "🧭 Para Instagram com 'empty media response':"))
        self.ui_queue.put(UiEvent("log", "   1) Clique em 'Atualizar yt-dlp' e tente de novo."))
        self.ui_queue.put(UiEvent("log", "   2) Se for público, deixe sem cookies e use a URL limpa do Reel."))
        self.ui_queue.put(UiEvent("log", "   3) Se o Instagram bloquear, use Firefox logado ou cookies.txt."))
        if BROWSER_COOKIE_OPTIONS.get(cookie_browser_label) in CHROMIUM_PROCESS_HINTS:
            self.ui_queue.put(UiEvent("log", "   4) Na leitura direta do navegador, feche-o completamente antes de usar cookies."))
        self.ui_queue.put(UiEvent("log", f"   Seleção atual: {cookie_browser_label}"))

    # ── Motor de download (preservado da V7) ──────────────────────────────────

    @staticmethod
    def _copy_without_cookie_options(opts: dict[str, Any]) -> dict[str, Any]:
        clean = dict(opts)
        for key in ("cookiesfrombrowser", "cookiefile", "username", "password",
                    "netrc", "netrc_cmd", "ap_mso", "ap_username", "ap_password"):
            clean.pop(key, None)
        return clean

    def _chromium_running_list(self, browser_key: str | None) -> list[str]:
        if not browser_key or not sys.platform.startswith("win"):
            return []
        targets = CHROMIUM_PROCESS_HINTS.get(browser_key)
        if not targets:
            return []
        try:
            result = subprocess.run(["tasklist"], capture_output=True, text=True, check=False, timeout=5)
            proc   = result.stdout.lower()
        except Exception:
            return []
        return [name for name in targets if name.lower() in proc]

    def _try_saved_session(self, url: str, opts: dict[str, Any], mode: str | None = None) -> None:
        if self.cancel_event.is_set():
            raise DownloadCancelled()
        if mode == "auto_brave_extension":
            bridge = self._brave_bridge
            if bridge is None:
                raise DownloadError("Integração da extensão indisponível. Abra pelo iniciar.bat e conecte a extensão.")
            try:
                stream = bridge.session_for(url)
            except BridgeError as exc:
                raise DownloadError(str(exc)) from None
            try:
                if self.cancel_event.is_set():
                    raise DownloadCancelled()
                self.ui_queue.put(UiEvent("log", "🔐 Usando temporariamente a sessão autorizada do navegador, sem arquivo."))
                authenticated_opts = dict(
                    self._copy_without_cookie_options(opts), cookiefile=stream,
                    cachedir=False, logger=SessionLogger(),
                )
                try:
                    self._try_ytdlp_download(url, authenticated_opts)
                except DownloadCancelled:
                    raise
                except Exception as exc:
                    if "not a bot" in strip_ansi(exc).lower() and self._is_youtube_url(url):
                        raise DownloadError("O YouTube ainda pede confirmação após usar a sessão do navegador.") from None
                    if self._is_instagram_url(url):
                        self._stop_instagram_rate_limit(exc)
                    raise DownloadError(
                        "O download autenticado falhou. Confira o login no navegador, a autorização "
                        "do site e a disponibilidade do formato."
                    ) from None
            finally:
                stream.close()
            return
        firefox = opts.get("cookiesfrombrowser") == ("firefox",)
        if firefox:
            authenticated_opts = dict(opts)
            self.ui_queue.put(UiEvent("log", "🔐 O site solicitou login. Usando a sessão Firefox escolhida…"))
        else:
            path = valid_cookie_file(str(opts.get("cookiefile") or ""))
            if path is None:
                raise DownloadError("O site solicitou login. Selecione um cookies.txt Netscape válido ou o modo Automático (Firefox logado). O Brave pode permanecer aberto.")
            authenticated_opts = dict(opts, cookiefile=str(path))
            self.ui_queue.put(UiEvent("log", "🔐 O site solicitou login. Tentando com o arquivo de sessão salvo…"))
        try:
            self._try_ytdlp_download(url, authenticated_opts)
        except (DownloadError, CookieLoadError) as exc:
            if self._looks_like_auth_required(str(exc)) or self._cookie_error_kind(exc):
                hint = ("Entre novamente no site pelo Firefox." if firefox else
                        "Confira o login e, se necessário, renove o cookies.txt.")
                self.ui_queue.put(UiEvent("log", "⚠️ A sessão não foi aceita ou não pôde ser lida. " + hint))
            raise

    def _download_auto_file(self, url: str, opts: dict[str, Any], mode: str | None = None) -> None:
        public = self._copy_without_cookie_options(opts)
        probe = None
        if site_for_url(url) == "youtube.com":
            probe = QueueLogger(self.ui_queue, youtube_probe=True)
            public["logger"] = probe
        try:
            self._try_ytdlp_download(url, public)
        except DownloadError as exc:
            if not self._looks_like_auth_required(strip_ansi(exc), url):
                raise
            if probe:
                self.ui_queue.put(UiEvent("log", "🔄 O YouTube solicitou login. Tentando com a sessão escolhida…"))
            self._try_saved_session(url, opts, mode)
        else:
            if probe and probe.title_warning:
                self.ui_queue.put(UiEvent("log", f"⚠️ {probe.title_warning}"))

    def _try_ytdlp_download(self, url: str, opts: dict[str, Any]) -> None:
        with yt_dlp.YoutubeDL(opts) as ydl:
            if isinstance(opts.get("cookiefile"), StringIO):
                ydl.cookiejar.set_policy(DefaultCookiePolicy(
                    strict_ns_domain=DefaultCookiePolicy.DomainStrictNonDomain
                ))
            if ydl.download([url]):
                raise DownloadError("O yt-dlp informou que o download falhou.")

    def _progress_hook(self, data: dict[str, Any]) -> None:
        if self.cancel_event.is_set():
            raise DownloadCancelled()

        status = data.get("status")
        if status == "downloading":
            downloaded = data.get("downloaded_bytes") or 0
            total      = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            percent    = max(0.0, min(float(downloaded) / float(total), 1.0)) if total else 0.0
            speed      = str(data.get("_speed_str", "")).strip()
            eta        = str(data.get("_eta_str",   "")).strip()
            filename   = Path(str(data.get("filename", "vídeo"))).name
            bits       = [f"Baixando: {filename}"]
            if speed: bits.append(f"vel. {speed}")
            if eta:   bits.append(f"ETA {eta}")
            self.ui_queue.put(UiEvent("progress", percent))
            self.ui_queue.put(UiEvent("status",   " • ".join(bits)))

        elif status == "finished":
            raw_filename = data.get("filename")
            if raw_filename:
                self._last_downloaded_file = Path(str(raw_filename))
            self.ui_queue.put(UiEvent("progress", 1.0))
            self.ui_queue.put(UiEvent("status",   "Download concluído. Processando/mesclando para MP4…"))

    def _download_worker(
        self,
        urls:                  list[str],
        target_dir:            Path,
        quality_label:         str,
        cookie_browser_label:  str,
        cookie_file_path:      str,
        reddit_rescue_enabled: bool,
        cookie_profile:       str = "",
    ) -> None:
        total           = len(urls)
        format_selector = QUALITY_PRESETS.get(quality_label, QUALITY_PRESETS["Automática"])

        ydl_opts: dict[str, Any] = {
            "format":                    format_selector,
            "outtmpl":                   str(target_dir / "%(title).180s [%(id)s].%(ext)s"),
            "merge_output_format":       "mp4",
            "remuxvideo":                "mp4",
            "noplaylist":                True,
            "windowsfilenames":          True,
            "continuedl":               True,
            "retries":                   5,
            "fragment_retries":          5,
            "concurrent_fragment_downloads": 4,
            "quiet":                     True,
            "no_warnings":               False,
            "logger":                    QueueLogger(self.ui_queue),
            "progress_hooks":            [self._progress_hook],
            "http_headers":              {"User-Agent": DEFAULT_HEADERS["User-Agent"]},
        }

        ffmpeg_location = detect_ffmpeg()
        if ffmpeg_location:
            ydl_opts["ffmpeg_location"] = ffmpeg_location

        if any(self._is_youtube_url(url) for url in urls):
            runtime = detect_runtime()
            ejs = ejs_version()
            if runtime:
                name, executable, version = runtime
                ydl_opts["js_runtimes"] = {name: {"path": executable}}
                self.ui_queue.put(UiEvent("log", f"✅ YouTube JavaScript: {name} {'.'.join(map(str, version))}"))
            else:
                self.ui_queue.put(UiEvent("log", "⚠️ YouTube: nenhum Deno ou Node compatível. Execute iniciar.bat para instalá-lo."))
            if ejs:
                self.ui_queue.put(UiEvent("log", f"✅ EJS: {ejs}"))
            else:
                self.ui_queue.put(UiEvent("log", "⚠️ EJS não instalado. Execute iniciar.bat para corrigir as dependências."))

        browser_for_cookies = BROWSER_COOKIE_OPTIONS.get(cookie_browser_label)

        if browser_for_cookies == "auto_brave_extension":
            if cookie_browser_label == INSTAGRAM_SESSION_LABEL:
                self.ui_queue.put(UiEvent("log", "🔐 Instagram com sessão da extensão; demais sites em modo automático."))
            else:
                self.ui_queue.put(UiEvent("log", "✅ Extensão do navegador: modo público primeiro; sessão autorizada somente se necessário."))
        elif browser_for_cookies == "auto_firefox":
            ydl_opts["cookiesfrombrowser"] = ("firefox",)
            self.ui_queue.put(UiEvent("log", "✅ Brave aberto: links públicos primeiro, Firefox logado quando necessário."))
        elif browser_for_cookies == "auto_file":
            cookie_path = valid_cookie_file(cookie_file_path)
            if cookie_path is not None:
                ydl_opts["cookiefile"] = str(cookie_path)
                self.ui_queue.put(UiEvent("log", "✅ Brave aberto: arquivo de sessão disponível; público primeiro."))
            else:
                self.ui_queue.put(UiEvent("log", "ℹ️ Brave aberto: sem arquivo de sessão válido; links públicos continuam disponíveis."))
        elif browser_for_cookies == "cookies_txt":
            cookie_path = valid_cookie_file(cookie_file_path)
            if cookie_path is None:
                self.ui_queue.put(UiEvent("log", "❌ Modo cookies.txt escolhido, mas nenhum arquivo válido selecionado."))
                self.ui_queue.put(UiEvent("done", {"successes": 0, "failures": len(urls),
                                                   "cancelled": False, "target_dir": str(target_dir)}))
                return
            ydl_opts["cookiefile"] = str(cookie_path)
            self.ui_queue.put(UiEvent("log", f"🔐 Usando cookies.txt: {cookie_path.name}"))
        elif browser_for_cookies:
            profile = cookie_profile.strip().strip('"') if browser_for_cookies == "brave" else ""
            ydl_opts["cookiesfrombrowser"] = (
                (browser_for_cookies, profile) if profile else (browser_for_cookies,)
            )
            self.ui_queue.put(UiEvent("log", f"🔐 Usando cookies do navegador: {cookie_browser_label}"))
            if profile:
                self.ui_queue.put(UiEvent("log", "   Perfil Brave informado manualmente."))
            self._warn_if_chromium_running(browser_for_cookies)

        successes = 0
        failures  = 0
        deferred  = 0
        instagram_limited = False

        for index, url in enumerate(urls, start=1):
            if self.cancel_event.is_set():
                self.ui_queue.put(UiEvent("log", "🛑 Fila cancelada."))
                break

            if self._is_instagram_url(url):
                remaining = self._instagram_cooldown.remaining()
                if remaining:
                    deferred += 1
                    self.ui_queue.put(UiEvent("log", f"Instagram adiado (Retry-After: {remaining // 60} min {remaining % 60:02d} s restantes): "
                        "nenhuma nova requisição enviada."))
                    continue
                if instagram_limited:
                    deferred += 1
                    self.ui_queue.put(UiEvent("log", "Instagram adiado após HTTP 429 nesta fila: "
                        "nenhuma nova requisição enviada. Inicie uma nova fila manualmente quando achar adequado."))
                    continue

            self.ui_queue.put(UiEvent("status",   f"Baixando {index}/{total}: {url}"))
            self.ui_queue.put(UiEvent("progress", 0.0))
            self.ui_queue.put(UiEvent("log",      f"▶️  [{index}/{total}] {url}"))

            try:
                if reddit_rescue_enabled and self._is_reddit_url(url):
                    saved = self._download_reddit_smart(
                        url, target_dir, ydl_opts, cookie_browser_label,
                        browser_for_cookies if isinstance(browser_for_cookies, str) else None,
                    )
                    successes += 1
                    self.ui_queue.put(UiEvent("progress", 1.0))
                    msg = f"✅ Reddit resgatado: {saved.name}" if saved else f"✅ Finalizado: {url}"
                    self.ui_queue.put(UiEvent("log", msg))
                elif self._is_instagram_url(url):
                    saved = self._download_instagram_smart(
                        url, target_dir, ydl_opts, cookie_browser_label,
                        browser_for_cookies if isinstance(browser_for_cookies, str) else None,
                    )
                    successes += 1
                    self.ui_queue.put(UiEvent("progress", 1.0))
                    msg = f"✅ Instagram resgatado: {saved.name}" if saved else f"✅ Finalizado: {url}"
                    self.ui_queue.put(UiEvent("log", msg))
                elif browser_for_cookies in AUTO_SESSION_MODES:
                    self._download_auto_file(url, ydl_opts, browser_for_cookies)
                    successes += 1
                    self.ui_queue.put(UiEvent("progress", 1.0))
                    self.ui_queue.put(UiEvent("log", f"✅ Finalizado: {url}"))
                else:
                    try:
                        self._try_ytdlp_download(url, ydl_opts)
                    except (DownloadError, CookieLoadError) as exc:
                        if browser_for_cookies != "brave" or not self._cookie_error_kind(exc):
                            raise
                        self._emit_cookie_database_help(cookie_browser_label, exc)
                        if self.cancel_event.is_set():
                            raise DownloadCancelled()
                        self.ui_queue.put(UiEvent("log", "🔄 Tentando o link público sem cookies do Brave…"))
                        self._try_ytdlp_download(url, self._copy_without_cookie_options(ydl_opts))
                    successes += 1
                    self.ui_queue.put(UiEvent("progress", 1.0))
                    self.ui_queue.put(UiEvent("log", f"✅ Finalizado: {url}"))

            except DownloadCancelled:
                self.ui_queue.put(UiEvent("log", "🛑 Download cancelado pelo usuário."))
                break
            except (DownloadError, CookieLoadError) as exc:
                failures  += 1
                if self._is_instagram_url(url) and self._is_rate_limit(exc):
                    instagram_limited = True
                    self._record_instagram_limit(exc)
                    continue
                clean_exc  = strip_ansi(exc)
                self.ui_queue.put(UiEvent("log", f"❌ Falha: {url}\n   {clean_exc}"))
                if self._is_youtube_url(url) and ("not a bot" in clean_exc.lower() or "ainda pede confirmação" in clean_exc):
                    self.ui_queue.put(UiEvent("log", "   Abra o vídeo no navegador, entre no YouTube e conclua a verificação. Para usar a extensão, autorize YouTube na extensão, selecione Automático (Extensão do navegador) e clique em Testar extensão."))
                if self._is_youtube_url(url) and ("requested format is not available" in clean_exc.lower() or "challenge solving failed" in clean_exc.lower()):
                    self.ui_queue.put(UiEvent("log", "   YouTube: confira os avisos JavaScript/EJS acima; este erro de formato não indica, por si só, falha de cookies."))
                if self._is_reddit_url(url):
                    self._emit_reddit_help(cookie_browser_label)
                if self._is_instagram_url(url) and not self._is_rate_limit(exc):
                    self._emit_instagram_help(cookie_browser_label)
                if self._cookie_error_kind(exc):
                    self._emit_cookie_database_help(cookie_browser_label, exc)
            except Exception as exc:
                failures += 1
                if self._is_instagram_url(url) and self._is_rate_limit(exc):
                    instagram_limited = True
                    self._record_instagram_limit(exc)
                    continue
                self.ui_queue.put(UiEvent("log", f"💥 Erro inesperado em {url}: {strip_ansi(exc)}"))
                if self._cookie_error_kind(exc):
                    self._emit_cookie_database_help(cookie_browser_label, exc)

        self.ui_queue.put(UiEvent("done", {
            "successes":  successes,
            "failures":   failures,
            "deferred":   deferred,
            "cancelled":  self.cancel_event.is_set(),
            "target_dir": str(target_dir),
        }))

    # ── Reddit (motor preservado da V7) ───────────────────────────────────────

    @staticmethod
    def _is_youtube_url(url: str) -> bool:
        try:
            host = (urllib.parse.urlparse(url).hostname or "").lower().rstrip(".")
        except ValueError:
            return False
        return host in ("youtu.be", "youtube.com", "youtube-nocookie.com") or host.endswith((".youtube.com", ".youtube-nocookie.com"))

    @staticmethod
    def _is_reddit_url(url: str) -> bool:
        try:
            host = urllib.parse.urlparse(url).netloc.lower().split(":", 1)[0]
        except Exception:
            return False
        return bool(REDDIT_HOST_RE.search(host))

    @staticmethod
    def _looks_like_auth_required(message: str, url: str = "") -> bool:
        lower = message.lower().replace("’", "'")
        blocked = ("drm protected", "drm protection", "paywall", "captcha")
        if any(term in lower for term in blocked):
            return False
        if "not a bot" in lower:
            return (site_for_url(url) == "youtube.com"
                    and "sign in to confirm you're not a bot" in lower)
        needles = ("account authentication is required", "authentication is required",
                   "provide account credentials", "use --cookies",
                   "use --cookies-from-browser", "sign in", "sign-in", "log in",
                   "login required", "login is required", "login to", "requires login",
                   "not logged in", "must be logged in", "authentication required",
                   "cookies are required", "cookies have expired", "cookies are no longer valid")
        return any(n in lower for n in needles)

    @staticmethod
    def _safe_filename(text: str, fallback: str = "reddit_video") -> str:
        value = strip_ansi(text or fallback)
        value = re.sub(r"[\\/:*?\"<>|]+", "_", value)
        value = re.sub(r"\s+", " ", value).strip(" ._")
        return (value or fallback)[:150]

    @staticmethod
    def _reddit_post_id(url: str) -> str | None:
        try:
            parsed = urllib.parse.urlparse(url)
            host   = parsed.netloc.lower().split(":", 1)[0]
            path   = parsed.path or "/"
        except Exception:
            return None
        if host.endswith("redd.it"):
            piece = path.strip("/").split("/", 1)[0]
            return piece if re.fullmatch(r"[a-z0-9]{5,12}", piece, re.IGNORECASE) else None
        match = re.search(
            r"/(?:r/[^/]+/|user/[^/]+/)?comments/([a-z0-9]{5,12})(?:/|$)",
            path, re.IGNORECASE,
        )
        return match.group(1) if match else None

    @staticmethod
    def _reddit_json_candidates(url: str) -> list[str]:
        parsed = urllib.parse.urlparse(url)
        path   = (parsed.path or "/").rstrip("/")
        cands: list[str] = []

        if path and path != "/":
            suffix  = ".json" if path.endswith(".json") else "/.json"
            original = urllib.parse.urlunparse(
                ("https", "www.reddit.com", path + ("" if path.endswith(".json") else suffix),
                 "", "raw_json=1", "")
            )
            cands.append(original)

        post_id = VideoDownloaderApp._reddit_post_id(url)
        if post_id:
            cands += [
                f"https://www.reddit.com/comments/{post_id}/.json?raw_json=1",
                f"https://old.reddit.com/comments/{post_id}/.json?raw_json=1",
                f"https://www.reddit.com/api/info.json?id=t3_{post_id}&raw_json=1",
            ]
        seen: set[str] = set()
        return [c for c in cands if not (c in seen or seen.add(c))]  # type: ignore[func-returns-value]

    @staticmethod
    def _reddit_html_candidates(url: str) -> list[str]:
        post_id = VideoDownloaderApp._reddit_post_id(url)
        parsed  = urllib.parse.urlparse(url)
        path    = parsed.path or "/"
        cands: list[str] = []
        if path and path != "/":
            cands += [
                urllib.parse.urlunparse(("https", "www.reddit.com", path, "", "", "")),
                urllib.parse.urlunparse(("https", "old.reddit.com", path, "", "", "")),
            ]
        if post_id:
            cands += [
                f"https://www.reddit.com/comments/{post_id}/",
                f"https://old.reddit.com/comments/{post_id}/",
                f"https://www.redditmedia.com/mediaembed/{post_id}?responsive=true&is_nightmode=false",
            ]
        seen: set[str] = set()
        return [c for c in cands if not (c in seen or seen.add(c))]  # type: ignore[func-returns-value]

    def _fetch_bytes_with_header_profiles(self, url: str, profiles: list[dict[str, str]]) -> bytes:
        last_error: Exception | None = None
        for headers in profiles:
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=30) as resp:
                    return resp.read()
            except urllib.error.HTTPError as exc:
                last_error = exc
                if exc.code not in (401, 403, 429):
                    raise
            except Exception as exc:
                last_error = exc
        raise RuntimeError(f"Todas as tentativas HTTP falharam para {url}: {strip_ansi(last_error)}")

    def _fetch_json(self, url: str) -> Any:
        profiles = [
            dict(REDDIT_API_HEADERS),
            dict(REDDIT_BROWSER_HEADERS),
            dict(DEFAULT_HEADERS, Referer="https://old.reddit.com/", Accept="application/json,text/plain,*/*"),
        ]
        raw = self._fetch_bytes_with_header_profiles(url, profiles)
        return json.loads(raw.decode("utf-8", errors="replace"))

    def _fetch_text(self, url: str) -> str:
        profiles = [
            dict(REDDIT_BROWSER_HEADERS, Accept="text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"),
            dict(REDDIT_API_HEADERS,     Accept="text/html,application/xhtml+xml,*/*"),
            dict(DEFAULT_HEADERS, Referer="https://old.reddit.com/", Accept="text/html,*/*"),
        ]
        raw = self._fetch_bytes_with_header_profiles(url, profiles)
        return raw.decode("utf-8", errors="replace")

    @staticmethod
    def _walk_dicts(value: Any):
        if isinstance(value, dict):
            yield value
            for child in value.values():
                yield from VideoDownloaderApp._walk_dicts(child)
        elif isinstance(value, list):
            for child in value:
                yield from VideoDownloaderApp._walk_dicts(child)

    @staticmethod
    def _first_post_from_reddit_json(data: Any) -> dict[str, Any]:
        try:
            post = data[0]["data"]["children"][0]["data"]
            if isinstance(post, dict): return post
        except Exception:
            pass
        try:
            post = data["data"]["children"][0]["data"]
            if isinstance(post, dict): return post
        except Exception:
            pass
        for item in VideoDownloaderApp._walk_dicts(data):
            if item.get("id") and ("title" in item or "url" in item or "url_overridden_by_dest" in item):
                return item
        raise RuntimeError("não consegui interpretar o JSON público do Reddit")

    @staticmethod
    def _looks_like_video_url(url: str) -> bool:
        lower = str(url).lower().split("?", 1)[0]
        video_exts  = (".mp4", ".m3u8", ".mpd", ".webm", ".mov")
        video_hosts = ("v.redd.it", "redgifs.com", "gfycat.com", "streamable.com",
                       "imgur.com", "i.imgur.com")
        try:
            host = urllib.parse.urlparse(str(url)).netloc.lower()
        except Exception:
            host = ""
        return lower.endswith(video_exts) or any(h in host for h in video_hosts)

    def _extract_reddit_media_info(self, data: Any) -> dict[str, Any]:
        post    = self._first_post_from_reddit_json(data)
        title   = post.get("title") or "reddit_video"
        post_id = post.get("id") or self._safe_filename(
            str(post.get("name", "reddit")).replace("t3_", ""), "reddit"
        )

        reddit_videos: list[dict[str, Any]] = []
        for item in self._walk_dicts(post):
            rv = item.get("reddit_video")
            if isinstance(rv, dict): reddit_videos.append(rv)
            rvp = item.get("reddit_video_preview")
            if isinstance(rvp, dict): reddit_videos.append(rvp)

        for rv in reddit_videos:
            media_url = rv.get("fallback_url") or rv.get("hls_url") or rv.get("dash_url")
            if media_url:
                media_url  = str(media_url).replace("&amp;", "&")
                lower_media = media_url.lower().split("?", 1)[0]
                direct      = lower_media.endswith((".mp4", ".webm", ".mov"))
                return {"title": title, "id": post_id, "media_url": media_url,
                        "has_audio": bool(rv.get("has_audio")),
                        "is_direct_file": direct, "delegate_to_ytdlp": not direct,
                        "kind": "reddit_video"}

        external: list[str] = []
        for key in ("url_overridden_by_dest", "url"):
            v = post.get(key)
            if isinstance(v, str) and v.startswith("http"):
                external.append(v.replace("&amp;", "&"))
        for item in self._walk_dicts(post):
            for key in ("media_domain_url", "url", "provider_url", "thumbnail_url"):
                v = item.get(key)
                if isinstance(v, str) and v.startswith("http"):
                    external.append(v.replace("&amp;", "&"))

        seen: set[str] = set()
        for candidate in external:
            if candidate in seen: continue
            seen.add(candidate)
            if self._looks_like_video_url(candidate):
                return {"title": title, "id": post_id, "media_url": candidate,
                        "has_audio": True,
                        "is_direct_file": candidate.lower().split("?", 1)[0].endswith((".mp4", ".webm", ".mov")),
                        "delegate_to_ytdlp": True, "kind": "external_video"}

        flags = []
        if post.get("over_18"):   flags.append("18+/NSFW")
        if post.get("is_gallery"): flags.append("galeria/imagens")
        if post.get("is_self"):    flags.append("post de texto")
        domain = post.get("domain")
        if domain: flags.append(f"domínio: {domain}")
        extra = " | ".join(flags) if flags else "sem mídia detectável"
        raise RuntimeError(f"JSON lido, mas sem vídeo utilizável ({extra})")

    def _extract_reddit_media_from_html(self, html_text: str, original_url: str) -> dict[str, Any]:
        post_id = self._reddit_post_id(original_url) or "reddit"
        text    = html_lib.unescape(html_text).replace("\\/", "/").replace("\\u0026", "&")

        urls = re.findall(
            r"https?://v\.redd\.it/[^\"'<>\s]+?(?:\.mp4|\.m3u8|\.mpd)(?:\?[^\"'<>\s]*)?",
            text, flags=re.IGNORECASE,
        )
        for candidate in urls:
            candidate = candidate.rstrip('\\",\';) ]}').replace("&amp;", "&")
            if candidate:
                lower = candidate.lower().split("?", 1)[0]
                return {"title": "reddit_video", "id": post_id, "media_url": candidate,
                        "has_audio": True,
                        "is_direct_file": lower.endswith((".mp4", ".webm", ".mov")),
                        "delegate_to_ytdlp": not lower.endswith((".mp4", ".webm", ".mov")),
                        "kind": "reddit_html_media"}

        slug_matches = re.findall(r"https?://v\.redd\.it/([a-z0-9]{6,20})", text, re.IGNORECASE)
        if not slug_matches:
            slug_matches = re.findall(r"v\.redd\.it/([a-z0-9]{6,20})", text, re.IGNORECASE)
        if slug_matches:
            return {"title": "reddit_video", "id": post_id,
                    "media_url": f"https://v.redd.it/{slug_matches[0]}",
                    "has_audio": True, "is_direct_file": False,
                    "delegate_to_ytdlp": True, "kind": "reddit_html_vredd_it"}

        raise RuntimeError("HTML lido, mas sem URL v.redd.it de vídeo")

    def _download_reddit_public_fallback(
        self, url: str, target_dir: Path, ydl_opts: dict[str, Any]
    ) -> Path:
        candidates = self._reddit_json_candidates(url)
        if not candidates:
            raise RuntimeError("não consegui extrair ID do post Reddit")

        last_error: Exception | None = None
        info: dict[str, Any] | None  = None
        used_json_url                = ""

        for json_url in candidates:
            if self.cancel_event.is_set():
                raise DownloadCancelled()
            self.ui_queue.put(UiEvent("log", f"   Tentando Reddit JSON: {json_url}"))
            try:
                data         = self._fetch_json(json_url)
                info         = self._extract_reddit_media_info(data)
                used_json_url = json_url
                break
            except Exception as exc:
                last_error = exc
                self.ui_queue.put(UiEvent("log", f"   Não serviu: {strip_ansi(exc)}"))

        if not info:
            for html_url in self._reddit_html_candidates(url):
                if self.cancel_event.is_set():
                    raise DownloadCancelled()
                self.ui_queue.put(UiEvent("log", f"   Tentando Reddit HTML/embed: {html_url}"))
                try:
                    text         = self._fetch_text(html_url)
                    info         = self._extract_reddit_media_from_html(text, url)
                    used_json_url = html_url
                    break
                except Exception as exc:
                    last_error = exc
                    self.ui_queue.put(UiEvent("log", f"   Não serviu: {strip_ansi(exc)}"))

        if not info:
            raise RuntimeError(
                f"Nenhum endpoint Reddit funcionou. Último erro: {strip_ansi(last_error)}"
            )

        title_safe = self._safe_filename(str(info.get("title") or "reddit_video"), "reddit_video")
        post_id    = self._safe_filename(
            str(info.get("id") or self._reddit_post_id(url) or "reddit"), "reddit"
        )
        media_url = str(info["media_url"]).replace("&amp;", "&")
        self.ui_queue.put(UiEvent("log", f"   Mídia via {info.get('kind', 'media')}: {media_url}"))
        self.ui_queue.put(UiEvent("log", f"   Fonte usada: {used_json_url}"))

        if info.get("is_direct_file") and not info.get("delegate_to_ytdlp"):
            suffix = Path(urllib.parse.urlparse(media_url).path).suffix or ".mp4"
            if suffix.lower() not in (".mp4", ".webm", ".mov"):
                suffix = ".mp4"
            output_path = target_dir / f"{title_safe} [reddit_{post_id}]{suffix}"
            self._download_direct_file(media_url, output_path, referer=url)
            return output_path

        local_opts = dict(ydl_opts)
        local_opts.update({
            "outtmpl":       str(target_dir / f"{title_safe} [reddit_{post_id}].%(ext)s"),
            "http_headers":  {"User-Agent": DEFAULT_HEADERS["User-Agent"], "Referer": url},
            "noplaylist":    True,
            "logger":        QueueLogger(self.ui_queue),
            "progress_hooks": [self._progress_hook],
        })
        with yt_dlp.YoutubeDL(local_opts) as ydl:
            ydl.download([media_url])
        candidates_out = sorted(
            target_dir.glob(f"{title_safe} [reddit_{post_id}]*"),
            key=lambda p: p.stat().st_mtime, reverse=True,
        )
        return candidates_out[0] if candidates_out else target_dir / f"{title_safe} [reddit_{post_id}].mp4"

    def _download_direct_file(
        self,
        url: str,
        output_path: Path,
        referer: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = output_path.with_suffix(output_path.suffix + ".part")
        headers  = dict(extra_headers or DEFAULT_HEADERS)
        headers.update({"Referer": referer, "Accept": "video/mp4,*/*"})
        request  = urllib.request.Request(url, headers=headers)

        self.ui_queue.put(UiEvent("status", f"Baixando Reddit direto: {output_path.name}"))
        with urllib.request.urlopen(request, timeout=60) as response, open(tmp_path, "wb") as f:
            total_raw  = response.headers.get("Content-Length")
            total      = int(total_raw) if total_raw and total_raw.isdigit() else 0
            downloaded = 0
            while True:
                if self.cancel_event.is_set():
                    raise DownloadCancelled()
                chunk = response.read(1024 * 512)
                if not chunk:
                    break
                f.write(chunk)
                downloaded += len(chunk)
                if total:
                    self.ui_queue.put(UiEvent("progress", max(0.0, min(downloaded / total, 1.0))))
                    mb_done  = downloaded / (1024 * 1024)
                    mb_total = total      / (1024 * 1024)
                    self.ui_queue.put(UiEvent("status",
                        f"Baixando Reddit direto: {mb_done:.1f}/{mb_total:.1f} MB"))
        tmp_path.replace(output_path)
        self._last_downloaded_file = output_path

    def _download_reddit_smart(
        self,
        url: str,
        target_dir: Path,
        ydl_opts: dict[str, Any],
        cookie_browser_label: str,
        browser_for_cookies:  str | None,
    ) -> Path | None:
        auth_needed = False
        public_opts = self._copy_without_cookie_options(ydl_opts)
        public_opts["http_headers"] = dict(DEFAULT_HEADERS)

        self.ui_queue.put(UiEvent("log", "🛟 Reddit público: tentando sem cookies primeiro."))
        try:
            self._try_ytdlp_download(url, public_opts)
            return None
        except DownloadCancelled:
            raise
        except (DownloadError, Exception) as exc:
            auth_needed |= self._looks_like_auth_required(str(exc))
            self.ui_queue.put(UiEvent("log", f"   yt-dlp sem cookies: {strip_ansi(exc)}"))

        self.ui_queue.put(UiEvent("log", "🧭 Tentando resgate Reddit JSON/HTML com cabeçalhos anti-403…"))
        try:
            return self._download_reddit_public_fallback(url, target_dir, public_opts)
        except DownloadCancelled:
            raise
        except Exception as exc:
            auth_needed |= self._looks_like_auth_required(str(exc))
            self.ui_queue.put(UiEvent("log", f"   Resgate público falhou: {strip_ansi(exc)}"))

        if browser_for_cookies in AUTO_SESSION_MODES:
            if auth_needed:
                self._try_saved_session(url, ydl_opts, browser_for_cookies)
                return None
            raise DownloadError("Reddit público falhou sem indicação clara de login. Atualize o yt-dlp ou, se tiver autorização, selecione Arquivo cookies.txt manualmente.")

        has_cookie = "cookiesfrombrowser" in ydl_opts or "cookiefile" in ydl_opts
        if has_cookie:
            self.ui_queue.put(UiEvent("log", f"🔐 Tentando com cookies: {cookie_browser_label}"))
            self._try_ytdlp_download(url, ydl_opts)
            return None

        raise DownloadError("Reddit público falhou — use Firefox logado ou cookies.txt.")

    def _warn_if_chromium_running(self, browser_key: str) -> None:
        if not sys.platform.startswith("win"):
            return
        running = self._chromium_running_list(browser_key)
        if running:
            self.ui_queue.put(UiEvent("log",
                "⚠️ Navegador ainda aberto: " + ", ".join(running) +
                " — pode causar erro 'Could not copy Chrome cookie database'."))
            self.ui_queue.put(UiEvent("log",
                "   Feche completamente ou use Firefox/cookies.txt."))

    def _emit_reddit_help(self, cookie_browser_label: str) -> None:
        self.ui_queue.put(UiEvent("log", "🧭 Para Reddit: se o resgate público não resolver, use cookies."))
        self.ui_queue.put(UiEvent("log", "   1) Entre no Reddit pelo Firefox ou outro navegador."))
        self.ui_queue.put(UiEvent("log", "   2) Selecione Firefox/Chrome/Edge ou cookies.txt no app."))
        if BROWSER_COOKIE_OPTIONS.get(cookie_browser_label) in CHROMIUM_PROCESS_HINTS:
            self.ui_queue.put(UiEvent("log", "   3) Na leitura direta do navegador, feche-o completamente antes de usar."))
        self.ui_queue.put(UiEvent("log", f"   Seleção atual: {cookie_browser_label}"))

    @staticmethod
    def _cookie_error_kind(message: str | BaseException) -> str | None:
        # yt-dlp wraps errors from its cookie reader in CookieLoadError.
        # Inspect the chain to distinguish database locks from encryption failures.
        parts = [str(message)]
        seen: set[int] = set()
        current = message if isinstance(message, BaseException) else None
        while current is not None and id(current) not in seen:
            seen.add(id(current))
            parts.append(str(current))
            current = current.__cause__ or current.__context__
        lower = " ".join(parts).lower()
        if any(term in lower for term in ("dpapi", "app-bound", "app bound", "failed to decrypt", "cookie version v20", "v20 cookies", "unsupported cookie version", "could not decrypt")):
            return "encryption"
        if "could not copy" in lower and "cookie" in lower:
            return "locked"
        if "cookie" in lower and any(term in lower for term in ("could not find", "not found", "no such file")):
            return "profile"
        if isinstance(message, CookieLoadError) or "failed to load cookies" in lower:
            return "load"
        return None

    def _emit_cookie_database_help(self, cookie_browser_label: str, message: str | BaseException = "") -> None:
        kind = self._cookie_error_kind(message)
        self.ui_queue.put(UiEvent("log", "🧩 Diagnóstico de cookies:"))
        mode = BROWSER_COOKIE_OPTIONS.get(cookie_browser_label)
        if mode in ("auto_file", "cookies_txt"):
            self.ui_queue.put(UiEvent("log", "   Confira o arquivo de sessão Netscape selecionado. Não é necessário fechar o Brave."))
            return
        if mode == "auto_brave_extension":
            self.ui_queue.put(UiEvent("log", "   Confira a conexão da extensão, a autorização para o site e o login no navegador."))
            return
        if mode == "auto_firefox":
            self.ui_queue.put(UiEvent("log", "   Confira se o Firefox está instalado e logado no site. O Brave pode permanecer aberto."))
            return
        if kind == "encryption":
            self.ui_queue.put(UiEvent("log", "   A criptografia do navegador não pôde ser lida pelo yt-dlp. Fechar o Brave pode não resolver."))
        elif kind == "profile":
            self.ui_queue.put(UiEvent("log", "   Banco de cookies não encontrado. No Brave, confira brave://version e informe o perfil correto."))
        elif kind == "locked":
            self.ui_queue.put(UiEvent("log", "   Feche completamente o navegador, incluindo processos em segundo plano, e tente novamente."))
        else:
            self.ui_queue.put(UiEvent("log", "   Não foi possível carregar os cookies. Confira o perfil, feche o navegador e veja os avisos anteriores."))
        self.ui_queue.put(UiEvent("log", "   Para links públicos: tente sem cookies. Para login: Firefox logado ou cookies.txt autorizado."))
        self.ui_queue.put(UiEvent("log", f"   Navegador atual: {cookie_browser_label}"))


# ──────────────────────────────────────────────────────────────────────────────
# Entry point
# ──────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Branco.VideoDownloader")
        except (AttributeError, OSError):
            pass
    app = VideoDownloaderApp()
    app.mainloop()
