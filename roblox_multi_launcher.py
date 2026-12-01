"""
Roblox Multi Launcher — Windows GUI with persistent preferences.
Python 3.9+, Windows 10/11. Optional dependency: pywebview.
"""
import base64
import ctypes
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import urllib.error
import urllib.parse
import urllib.request
from ctypes import wintypes
from tkinter import messagebox, simpledialog, ttk

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "roblox_accounts.json")
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
LOGIN_URL = "https://www.roblox.com/login"
COOKIE_NAME = ".ROBLOSECURITY"
ERROR_ALREADY_EXISTS = 183

DEFAULTS = {
    "accounts": [], "last_place": "", "delay": 10,
    "language": "en", "theme": "dark", "font_family": "Segoe UI",
    "font_size": 10, "window_size": "640x620", "window_style": "standard",
    "save_accounts": True,
}

TEXT = {
    "en": {
        "title": "Roblox Multi Launcher", "accounts": "Accounts", "add_site": "Add account (Roblox website)",
        "add_cookie": "Add by cookie", "check": "Check sessions", "select_all": "Select all",
        "remove": "Remove selected", "start": "Start", "initial_status": "Add accounts, then press Start.",
        "settings": "Settings", "language": "Language", "theme": "Theme", "font": "Font",
        "font_size": "Font size", "window_size": "Window size", "window_style": "Window style",
        "save_accounts": "Save accounts on this computer", "apply": "Apply settings",
        "saved": "Settings saved.", "dark": "Dark", "light": "Light", "system": "System",
        "standard": "Standard", "compact": "Compact", "place_prompt": "Place ID or game URL",
        "delay_prompt": "Delay between windows (seconds)", "launch_count": "Accounts to launch:",
        "launch": "Launch", "add_first": "Add accounts first.", "place_error": "Enter a Place ID or a Roblox game URL.",
        "added": "Account {name} added.", "checking": "Checking {name}...", "check_done": "Session check complete.",
        "launching": "Launching game {place}...", "launched": "Launched accounts: {count}. Roblox windows are opening...",
        "remove_confirm": "Remove selected accounts?", "login_status": "Sign in to Roblox. The login window will close automatically.",
        "login_cancel": "Login was not completed.", "session_invalid": "Session rejected: {error}",
        "roblox_running": "Roblox is already running. Close all Roblox windows and restart this app.",
        "mutex_title": "Roblox is already running", "mutex_body": "Close all Roblox windows and restart this app, otherwise only one window may open.",
        "cookie_title": "Add by cookie", "cookie_prompt": "Paste your own .ROBLOSECURITY session value.\nIt is sensitive and will be stored encrypted if account saving is enabled.",
        "pywebview_title": "pywebview required", "pywebview_body": "pywebview could not be loaded:\n{error}\n\nInstall it in this Python environment now?",
        "installing": "Installing pywebview...", "install_failed": "Could not install pywebview.",
        "no_webview": "Without pywebview, use Add by cookie.", "login_error": "Could not open login window: {error}",
        "session_check_error": "Error: {error}", "launch_errors": "Finished with errors: ",
        "launch_error": "Could not launch: {error}", "account_removed": "Selected accounts removed.",
        "save_off_notice": "Account saving is off. Accounts will be kept only until the app closes.",
        "theme_help": "System uses the standard Windows appearance where available.",
    },
    "ru": {
        "title": "Roblox Multi Launcher", "accounts": "Аккаунты", "add_site": "Добавить аккаунт (сайт Roblox)",
        "add_cookie": "По cookie", "check": "Проверить сессии", "select_all": "Выбрать все",
        "remove": "Удалить выбранные", "start": "Start", "initial_status": "Добавьте аккаунты, затем нажмите Start.",
        "settings": "Настройки", "language": "Язык", "theme": "Тема", "font": "Шрифт",
        "font_size": "Размер шрифта", "window_size": "Размер окна", "window_style": "Стиль окна",
        "save_accounts": "Сохранять аккаунты на этом компьютере", "apply": "Применить настройки",
        "saved": "Настройки сохранены.", "dark": "Тёмная", "light": "Светлая", "system": "Системная",
        "standard": "Стандартный", "compact": "Компактный", "place_prompt": "Place ID или ссылка на игру",
        "delay_prompt": "Пауза между окнами (секунды)", "launch_count": "Аккаунтов к запуску:",
        "launch": "Запустить", "add_first": "Сначала добавьте аккаунты.", "place_error": "Укажите Place ID или ссылку на игру Roblox.",
        "added": "Аккаунт {name} добавлен.", "checking": "Проверка {name}...", "check_done": "Проверка сессий завершена.",
        "launching": "Запуск игры {place}...", "launched": "Запущено аккаунтов: {count}. Окна Roblox открываются...",
        "remove_confirm": "Удалить выбранные аккаунты?", "login_status": "Войдите в Roblox. Окно входа закроется автоматически.",
        "login_cancel": "Вход не завершён.", "session_invalid": "Сессия не принята: {error}",
        "roblox_running": "Roblox уже запущен. Закройте все окна Roblox и перезапустите программу.",
        "mutex_title": "Roblox уже запущен", "mutex_body": "Закройте все окна Roblox и перезапустите программу, иначе может открыться только одно окно.",
        "cookie_title": "Добавить по cookie", "cookie_prompt": "Вставьте значение сессии .ROBLOSECURITY своего аккаунта.\nЭто секретные данные; при включённом сохранении они будут зашифрованы.",
        "pywebview_title": "Требуется pywebview", "pywebview_body": "Не удалось загрузить pywebview:\n{error}\n\nУстановить его в это окружение Python?",
        "installing": "Установка pywebview...", "install_failed": "Не удалось установить pywebview.",
        "no_webview": "Без pywebview используйте кнопку «По cookie».", "login_error": "Не удалось открыть окно входа: {error}",
        "session_check_error": "Ошибка: {error}", "launch_errors": "Завершено с ошибками: ",
        "launch_error": "Не удалось запустить: {error}", "account_removed": "Выбранные аккаунты удалены.",
        "save_off_notice": "Сохранение аккаунтов выключено. Они останутся только до закрытия программы.",
        "theme_help": "Системная тема использует стандартное оформление Windows, если оно доступно.",
    },
}


class RobloxError(Exception):
    """Error returned while communicating with Roblox."""


# ---------- Windows DPAPI ----------
class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data: bytes, encrypt: bool) -> bytes:
    if os.name != "nt":
        raise OSError("Windows DPAPI is available only on Windows")
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    buf = ctypes.create_string_buffer(data, len(data))
    blob_in, blob_out = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), _Blob()
    func = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    if not func(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
        raise OSError("DPAPI could not process the data")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))


def protect(value: str) -> str:
    return base64.b64encode(_dpapi(value.encode("utf-8"), True)).decode("ascii")


def unprotect(value: str) -> str:
    return _dpapi(base64.b64decode(value), False).decode("utf-8")


# ---------- Configuration ----------
def load_config() -> dict:
    cfg = DEFAULTS.copy()
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, encoding="utf-8") as file:
                loaded = json.load(file)
            if isinstance(loaded, dict):
                cfg.update({k: v for k, v in loaded.items() if k in DEFAULTS})
        except (json.JSONDecodeError, OSError):
            pass

    if cfg.get("language") not in ("en", "ru"):
        cfg["language"] = "en"
    if cfg.get("theme") not in ("dark", "light", "system"):
        cfg["theme"] = "dark"
    if cfg.get("font_family") not in ("Segoe UI", "Arial", "Consolas", "Tahoma"):
        cfg["font_family"] = "Segoe UI"
    try:
        cfg["font_size"] = max(9, min(14, int(cfg["font_size"])))
    except (TypeError, ValueError):
        cfg["font_size"] = 10
    if cfg.get("window_size") not in ("520x520", "640x620", "800x700"):
        cfg["window_size"] = "640x620"
    if cfg.get("window_style") not in ("standard", "compact"):
        cfg["window_style"] = "standard"
    cfg["save_accounts"] = bool(cfg.get("save_accounts", True))
    accounts = cfg.get("accounts", [])
    cfg["accounts"] = accounts if cfg["save_accounts"] and isinstance(accounts, list) else []
    cfg["accounts"] = [
        a for a in cfg["accounts"]
        if isinstance(a, dict) and all(k in a for k in ("user_id", "name", "cookie"))
    ]
    return cfg


def save_config(cfg: dict) -> None:
    """Atomic save. Never write account sessions when the preference is disabled."""
    data = dict(cfg)
    data["accounts"] = list(cfg.get("accounts", [])) if cfg.get("save_accounts", True) else []
    directory = os.path.dirname(CONFIG_FILE)
    fd, temp_path = tempfile.mkstemp(prefix="roblox-config-", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_path, CONFIG_FILE)
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass


# ---------- Roblox API ----------
def clean_cookie(raw: str) -> str:
    value = raw.strip().strip('"')
    if value.upper().startswith(COOKIE_NAME + "="):
        value = value.split("=", 1)[1]
    if not value or re.search(r"[\s;]", value):
        raise RobloxError("Invalid cookie value")
    return value


def get_authenticated_user(cookie: str) -> dict:
    req = urllib.request.Request(
        "https://users.roblox.com/v1/users/authenticated",
        headers={"Cookie": f"{COOKIE_NAME}={cookie}", "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            raise RobloxError("Session is invalid; sign in again") from exc
        raise RobloxError(f"HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RobloxError("Could not connect to Roblox") from exc
    if "id" not in data or "name" not in data:
        raise RobloxError("Unexpected response from Roblox")
    return data


def get_auth_ticket(cookie: str, place_id: str) -> str:
    url = "https://auth.roblox.com/v1/authentication-ticket"
    headers = {
        "Cookie": f"{COOKIE_NAME}={cookie}", "User-Agent": USER_AGENT,
        "Referer": f"https://www.roblox.com/games/{place_id}",
        "Origin": "https://www.roblox.com", "Content-Type": "application/json",
    }
    csrf = ""
    for _ in range(2):
        req = urllib.request.Request(url, data=b"{}", method="POST",
                                     headers={**headers, "x-csrf-token": csrf})
        try:
            with urllib.request.urlopen(req, timeout=20) as response:
                ticket = response.headers.get("rbx-authentication-ticket")
                if ticket:
                    return ticket
                raise RobloxError("Roblox did not return a launch ticket")
        except urllib.error.HTTPError as exc:
            if exc.code == 403 and exc.headers.get("x-csrf-token"):
                csrf = exc.headers["x-csrf-token"]
                continue
            if exc.code == 401:
                raise RobloxError("Session expired; sign in again") from exc
            raise RobloxError(f"HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise RobloxError("Could not connect to Roblox") from exc
    raise RobloxError("Could not obtain launch ticket")


def build_launch_uri(ticket: str, place_id: str) -> str:
    tracker = random.randint(10_000_000_000, 99_999_999_999)
    place_url = ("https://assetgame.roblox.com/game/PlaceLauncher.ashx?request=RequestGame"
                 f"&browserTrackerId={tracker}&placeId={place_id}&isPlayTogetherGame=false")
    return ("roblox-player:1+launchmode:play"
            f"+gameinfo:{ticket}+launchtime:{int(time.time() * 1000)}"
            f"+placelauncherurl:{urllib.parse.quote(place_url, safe='')}"
            f"+browsertrackerid:{tracker}+robloxLocale:en_us+gameLocale:en_us+channel:+LaunchExp:InApp")


def parse_place_id(value: str):
    value = value.strip()
    match = (re.search(r"/games/(\d+)", value) or re.search(r"placeId=(\d+)", value)
             or re.fullmatch(r"(\d+)", value))
    return match.group(1) if match else None


def hold_roblox_mutex():
    if os.name != "nt":
        return None, False
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    handle = kernel32.CreateMutexW(None, True, "ROBLOX_singletonMutex")
    return handle, bool(handle) and ctypes.get_last_error() != ERROR_ALREADY_EXISTS


# ---------- Login window ----------
def login_window() -> int:
    try:
        import webview
    except Exception as exc:
        print("ERROR:IMPORT:" + repr(exc), flush=True)
        return 2
    closed = threading.Event()
    window = webview.create_window("Sign in to Roblox", LOGIN_URL, width=520, height=760)
    window.events.closed += lambda *_: closed.set()

    def watcher():
        while not closed.is_set():
            time.sleep(1.5)
            try:
                cookies = window.get_cookies()
            except Exception:
                continue
            for jar in cookies or []:
                morsel = jar.get(COOKIE_NAME)
                if morsel is not None and morsel.value:
                    print("COOKIE:" + morsel.value, flush=True)
                    window.destroy()
                    return

    webview.start(watcher, private_mode=True)
    return 0


def parse_login_output(stdout: str):
    cookie, error = "", ""
    for line in stdout.splitlines():
        if line.startswith("COOKIE:"):
            cookie = line[len("COOKIE:"):].strip()
        elif line.startswith("ERROR:IMPORT:"):
            error = line[len("ERROR:IMPORT:"):].strip()
    return cookie, error


# ---------- Application ----------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.cfg = load_config()
        self.notes = {}
        self.mutex_handle, self.mutex_ok = hold_roblox_mutex()
        self.status = tk.StringVar()
        self._apply_appearance()
        self._build_ui()
        self._refresh()
        self._set_status(self.t("initial_status"))
        if os.name == "nt" and not self.mutex_ok:
            self._set_status(self.t("roblox_running"))

    def t(self, key: str) -> str:
        return TEXT[self.cfg["language"]].get(key, key)

    def _apply_appearance(self):
        self.title(self.t("title"))
        self.geometry(self.cfg["window_size"])
        compact = self.cfg["window_style"] == "compact"
        self.minsize(480, 460)
        family, size = self.cfg["font_family"], self.cfg["font_size"]
        self.option_add("*Font", (family, size))
        style = ttk.Style(self)
        if self.cfg["theme"] == "system":
            try:
                style.theme_use("vista" if os.name == "nt" else "clam")
            except tk.TclError:
                style.theme_use("clam")
            bg, fg, field = self.cget("bg"), "#202020", "white"
        else:
            style.theme_use("clam")
            if self.cfg["theme"] == "dark":
                bg, fg, field = "#17191f", "#f0f2f7", "#252933"
                accent, button = "#7c5cff", "#303541"
            else:
                bg, fg, field = "#f3f5f8", "#20242c", "#ffffff"
                accent, button = "#5b50c8", "#e4e7ee"
            self.configure(bg=bg)
            style.configure(".", background=bg, foreground=fg, font=(family, size))
            style.configure("TFrame", background=bg)
            style.configure("TLabel", background=bg, foreground=fg)
            style.configure("TLabelframe", background=bg, foreground=fg, padding=6 if compact else 9)
            style.configure("TLabelframe.Label", background=bg, foreground=fg)
            style.configure("TButton", background=button, foreground=fg, padding=(7, 4) if compact else (10, 6))
            style.map("TButton", background=[("active", accent), ("pressed", accent)])
            style.configure("TNotebook", background=bg, borderwidth=0)
            style.configure("TNotebook.Tab", background=button, foreground=fg, padding=(8, 5) if compact else (12, 7))
            style.map("TNotebook.Tab", background=[("selected", accent)], foreground=[("selected", "#ffffff")])
            style.configure("TCombobox", fieldbackground=field, background=button, foreground=fg)
            style.configure("TSpinbox", fieldbackground=field, foreground=fg)
            style.configure("TCheckbutton", background=bg, foreground=fg)
        self._colors = (bg, fg, field)
        self._compact = compact

    def _build_ui(self):
        for child in self.winfo_children():
            child.destroy()
        pad = 5 if self._compact else 8
        bg, fg, field = self._colors
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=pad, pady=pad)
        self.accounts_tab = ttk.Frame(self.notebook)
        self.settings_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.accounts_tab, text=self.t("accounts"))
        self.notebook.add(self.settings_tab, text=self.t("settings"))

        box = ttk.LabelFrame(self.accounts_tab, text=self.t("accounts"))
        box.pack(fill="both", expand=True, padx=pad, pady=pad)
        self.listbox = tk.Listbox(
            box, selectmode="extended", height=8 if self._compact else 12,
            exportselection=False, bg=field, fg=fg, selectbackground="#6254c7",
            selectforeground="#ffffff", relief="flat", highlightthickness=1,
            highlightbackground="#555b68", font=(self.cfg["font_family"], self.cfg["font_size"]))
        self.listbox.pack(fill="both", expand=True, padx=4, pady=4)
        row = ttk.Frame(box)
        row.pack(fill="x", padx=4, pady=2)
        ttk.Button(row, text=self.t("add_site"), command=self.add_via_site).pack(side="left", padx=2, fill="x", expand=True)
        ttk.Button(row, text=self.t("add_cookie"), command=self.add_via_cookie).pack(side="left", padx=2)
        row2 = ttk.Frame(box)
        row2.pack(fill="x", padx=4, pady=2)
        ttk.Button(row2, text=self.t("check"), command=self.check_sessions).pack(side="left", padx=2)
        ttk.Button(row2, text=self.t("select_all"), command=lambda: self.listbox.select_set(0, "end")).pack(side="left", padx=2)
        ttk.Button(row2, text=self.t("remove"), command=self.remove_accounts).pack(side="left", padx=2)

        ttk.Button(self.accounts_tab, text=self.t("start"), command=self.start_dialog).pack(
            fill="x", padx=pad, pady=pad, ipady=5 if self._compact else 8)
        ttk.Label(self.accounts_tab, textvariable=self.status, wraplength=600).pack(
            anchor="w", padx=pad, pady=pad)

        self._build_settings()

    def _build_settings(self):
        pad = 8 if self._compact else 12
        panel = ttk.Frame(self.settings_tab)
        panel.pack(fill="both", expand=True, padx=pad, pady=pad)

        self.pref_vars = {
            "language": tk.StringVar(value=self.cfg["language"]),
            "theme": tk.StringVar(value=self.cfg["theme"]),
            "font_family": tk.StringVar(value=self.cfg["font_family"]),
            "font_size": tk.StringVar(value=str(self.cfg["font_size"])),
            "window_size": tk.StringVar(value=self.cfg["window_size"]),
            "window_style": tk.StringVar(value=self.cfg["window_style"]),
            "save_accounts": tk.BooleanVar(value=self.cfg["save_accounts"]),
        }
        rows = [
            ("language", [("English", "en"), ("Русский", "ru")]),
            ("theme", [(self.t("dark"), "dark"), (self.t("light"), "light"), (self.t("system"), "system")]),
            ("font_family", [("Segoe UI", "Segoe UI"), ("Arial", "Arial"), ("Consolas", "Consolas"), ("Tahoma", "Tahoma")]),
            ("font_size", [(str(n), str(n)) for n in range(9, 15)]),
            ("window_size", [("520 × 520", "520x520"), ("640 × 620", "640x620"), ("800 × 700", "800x700")]),
            ("window_style", [(self.t("standard"), "standard"), (self.t("compact"), "compact")]),
        ]
        for r, (key, choices) in enumerate(rows):
            ttk.Label(panel, text=self.t(key)).grid(row=r, column=0, sticky="w", padx=4, pady=6)
            combo = ttk.Combobox(panel, state="readonly", width=22,
                                 values=[label for label, _ in choices])
            current = self.pref_vars[key].get()
            selected = next((label for label, value in choices if value == current), choices[0][0])
            combo.set(selected)
            combo.grid(row=r, column=1, sticky="ew", padx=4, pady=6)
            combo.bind("<<ComboboxSelected>>", lambda _e, k=key, c=combo, opts=choices:
                       self.pref_vars[k].set(next(v for label, v in opts if label == c.get())))
        save_check = ttk.Checkbutton(panel, text=self.t("save_accounts"),
                                     variable=self.pref_vars["save_accounts"])
        save_check.grid(row=len(rows), column=0, columnspan=2, sticky="w", padx=4, pady=10)
        ttk.Label(panel, text=self.t("theme_help"), wraplength=520).grid(
            row=len(rows)+1, column=0, columnspan=2, sticky="w", padx=4, pady=5)
        ttk.Button(panel, text=self.t("apply"), command=self.apply_settings).grid(
            row=len(rows)+2, column=0, columnspan=2, sticky="ew", padx=4, pady=12)
        panel.columnconfigure(1, weight=1)

    def apply_settings(self):
        old_save = self.cfg["save_accounts"]
        for key, var in self.pref_vars.items():
            self.cfg[key] = var.get()
        try:
            self.cfg["font_size"] = max(9, min(14, int(self.cfg["font_size"])))
        except (ValueError, TypeError):
            self.cfg["font_size"] = 10
        save_config(self.cfg)
        self._apply_appearance()
        self._build_ui()
        self._refresh()
        self._set_status(self.t("saved"))
        if old_save and not self.cfg["save_accounts"]:
            self._set_status(self.t("save_off_notice"))

    def _set_status(self, text):
        self.after(0, lambda: self.status.set(text))

    def _label(self, account):
        note = self.notes.get(account["user_id"], "")
        display = f" ({account['display']})" if account.get("display") and account["display"] != account["name"] else ""
        return f"{account['name']}{display}   id {account['user_id']}" + (f"   [{note}]" if note else "")

    def _refresh(self):
        keep = {self.cfg["accounts"][i]["user_id"] for i in self.listbox.curselection()
                if i < len(self.cfg["accounts"])}
        self.listbox.delete(0, "end")
        for i, account in enumerate(self.cfg["accounts"]):
            self.listbox.insert("end", self._label(account))
            if account["user_id"] in keep:
                self.listbox.select_set(i)

    def _selected(self):
        indices = list(self.listbox.curselection())
        accounts = self.cfg["accounts"]
        return [accounts[i] for i in indices] if indices else list(accounts)

    def _store_account(self, cookie, user):
        record = {"user_id": user["id"], "name": user["name"],
                  "display": user.get("displayName", ""), "cookie": protect(cookie)}
        for i, account in enumerate(self.cfg["accounts"]):
            if account["user_id"] == user["id"]:
                self.cfg["accounts"][i] = record
                break
        else:
            self.cfg["accounts"].append(record)
        save_config(self.cfg)
        self.notes.pop(user["id"], None)
        self._refresh()
        self._set_status(self.t("added").format(name=user["name"]))

    def add_via_site(self):
        self._set_status(self.t("login_status"))

        def job():
            try:
                proc = subprocess.run([sys.executable, os.path.abspath(__file__), "--login"],
                                      capture_output=True, text=True)
            except OSError as exc:
                self._set_status(self.t("login_error").format(error=exc))
                return
            cookie, import_error = parse_login_output(proc.stdout)
            if import_error:
                self.after(0, lambda: self._offer_install(import_error))
                return
            if not cookie:
                self._set_status(self.t("login_cancel"))
                return
            try:
                user = get_authenticated_user(clean_cookie(cookie))
            except RobloxError as exc:
                self._set_status(self.t("session_invalid").format(error=exc))
                return
            self.after(0, lambda: self._store_account(cookie, user))
        threading.Thread(target=job, daemon=True).start()

    def _offer_install(self, detail):
        agree = messagebox.askyesno(
            self.t("pywebview_title"),
            self.t("pywebview_body").format(error=detail), parent=self)
        if not agree:
            self._set_status(self.t("no_webview"))
            return
        self._set_status(self.t("installing"))

        def job():
            try:
                proc = subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", "pywebview"],
                                      capture_output=True, text=True)
            except OSError as exc:
                self._set_status(f"{self.t('install_failed')} {exc}")
                return
            if proc.returncode:
                lines = (proc.stderr or proc.stdout).strip().splitlines()
                self._set_status(self.t("install_failed") + (" " + lines[-1] if lines else ""))
            else:
                self._set_status(self.t("saved"))
        threading.Thread(target=job, daemon=True).start()

    def add_via_cookie(self):
        raw = simpledialog.askstring(self.t("cookie_title"), self.t("cookie_prompt"),
                                     parent=self, show="*")
        if not raw:
            return

        def job():
            try:
                cookie = clean_cookie(raw)
                user = get_authenticated_user(cookie)
            except RobloxError as exc:
                self._set_status(self.t("session_invalid").format(error=exc))
                return
            self.after(0, lambda: self._store_account(cookie, user))
        threading.Thread(target=job, daemon=True).start()

    def remove_accounts(self):
        indices = set(self.listbox.curselection())
        if not indices:
            return
        if not messagebox.askyesno(self.t("remove"), self.t("remove_confirm"), parent=self):
            return
        self.cfg["accounts"] = [a for i, a in enumerate(self.cfg["accounts"]) if i not in indices]
        save_config(self.cfg)
        self._refresh()
        self._set_status(self.t("account_removed"))

    def check_sessions(self):
        accounts = list(self.cfg["accounts"])

        def job():
            for i, account in enumerate(accounts, 1):
                self._set_status(f"[{i}/{len(accounts)}] {self.t('checking').format(name=account['name'])}")
                try:
                    get_authenticated_user(unprotect(account["cookie"]))
                    self.notes[account["user_id"]] = "active" if self.cfg["language"] == "en" else "активна"
                except (RobloxError, OSError) as exc:
                    self.notes[account["user_id"]] = self.t("session_check_error").format(error=exc)
            self.after(0, self._refresh)
            self._set_status(self.t("check_done"))
        threading.Thread(target=job, daemon=True).start()

    def start_dialog(self):
        accounts = self._selected()
        if not accounts:
            messagebox.showinfo(self.t("start"), self.t("add_first"), parent=self)
            return
        if os.name == "nt" and not self.mutex_ok:
            messagebox.showwarning(self.t("mutex_title"), self.t("mutex_body"), parent=self)
            return
        window = tk.Toplevel(self)
        window.title(self.t("start"))
        window.attributes("-topmost", True)
        window.resizable(False, False)
        ttk.Label(window, text=self.t("place_prompt")).grid(row=0, column=0, sticky="w", padx=10, pady=(10, 2))
        place_entry = ttk.Entry(window, width=40)
        place_entry.grid(row=1, column=0, padx=10)
        place_entry.insert(0, self.cfg.get("last_place", ""))
        ttk.Label(window, text=self.t("delay_prompt")).grid(row=2, column=0, sticky="w", padx=10, pady=(8, 2))
        delay_var = tk.StringVar(value=str(self.cfg.get("delay", 10)))
        ttk.Spinbox(window, from_=3, to=60, textvariable=delay_var, width=6).grid(
            row=3, column=0, sticky="w", padx=10)
        ttk.Label(window, text=f"{self.t('launch_count')} {len(accounts)}").grid(
            row=4, column=0, sticky="w", padx=10, pady=4)

        def go():
            place_id = parse_place_id(place_entry.get())
            if not place_id:
                messagebox.showerror("Place ID", self.t("place_error"), parent=window)
                return
            try:
                delay = max(3, min(60, int(delay_var.get())))
            except ValueError:
                delay = 10
            self.cfg["last_place"], self.cfg["delay"] = place_id, delay
            save_config(self.cfg)
            window.destroy()
            self._launch(accounts, place_id, delay)

        ttk.Button(window, text=self.t("launch"), command=go).grid(row=5, column=0, pady=(2, 10))
        place_entry.focus_set()
        place_entry.bind("<Return>", lambda _event: go())

    def _launch(self, accounts, place_id, delay):
        def job():
            failed = []
            for i, account in enumerate(accounts, 1):
                self._set_status(f"[{i}/{len(accounts)}] {account['name']}: {self.t('launching').format(place=place_id)}")
                try:
                    ticket = get_auth_ticket(unprotect(account["cookie"]), place_id)
                    os.startfile(build_launch_uri(ticket, place_id))
                except (RobloxError, OSError, AttributeError) as exc:
                    failed.append(f"{account['name']} ({exc})")
                    continue
                if i < len(accounts):
                    time.sleep(delay)
            if failed:
                self._set_status(self.t("launch_errors") + "; ".join(failed))
            else:
                self._set_status(self.t("launched").format(count=len(accounts)))
        threading.Thread(target=job, daemon=True).start()


if __name__ == "__main__":
    if "--login" in sys.argv:
        sys.exit(login_window())
    App().mainloop()
