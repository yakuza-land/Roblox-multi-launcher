"""
Roblox Multi Launcher: несколько ваших аккаунтов Roblox -> несколько окон игры.

Как это работает:
  1. "Добавить аккаунт": открывается окно с настоящим сайтом Roblox. Вы входите в аккаунт
     (капча, 2FA - как обычно). Как только вход выполнен, окно закрывается, а программа
     сама подхватывает сессию и добавляет аккаунт.
  2. Кнопка "Start": в открывшемся окне вводите Place ID (или ссылку на игру), и программа
     по очереди открывает Roblox для каждого выбранного аккаунта.

Требования: Windows 10/11, Python 3.9+, установленный Roblox,
            pip install pywebview   (нужен только для окна входа)

Безопасность:
  * Сессия аккаунта (.ROBLOSECURITY) равна паролю. Она хранится в roblox_accounts.json
    в зашифрованном виде (Windows DPAPI): файл расшифровывается только вашей учётной
    записью Windows на этом компьютере. Никому не отправляйте этот файл.
  * Программа общается только с серверами Roblox.

Мульти-запуск: программа заранее занимает системный объект ROBLOX_singletonMutex,
из-за которого Roblox обычно не даёт открыть второе окно. Файлы и процессы Roblox
программа не изменяет. Закройте все окна Roblox ДО запуска этой программы.

Запуск: python roblox_multi_launcher.py
"""
import base64
import ctypes
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.error
import urllib.parse
import urllib.request
from ctypes import wintypes
from tkinter import messagebox, simpledialog, ttk

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "roblox_accounts.json")
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
LOGIN_URL = "https://www.roblox.com/login"
COOKIE_NAME = ".ROBLOSECURITY"
ERROR_ALREADY_EXISTS = 183


class RobloxError(Exception):
    """Ошибка при обращении к Roblox."""


# ---------- Шифрование (Windows DPAPI) ----------
class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data: bytes, encrypt: bool) -> bytes:
    if os.name != "nt":
        raise OSError("Шифрование DPAPI доступно только в Windows")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = _Blob()
    func = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    if not func(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
        raise OSError("Ошибка DPAPI: не удалось обработать данные")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))


def protect(text: str) -> str:
    return base64.b64encode(_dpapi(text.encode("utf-8"), True)).decode("ascii")


def unprotect(token: str) -> str:
    return _dpapi(base64.b64decode(token), False).decode("utf-8")


# ---------- Конфиг ----------
def load_config() -> dict:
    cfg = {"accounts": [], "last_place": "", "delay": 10}
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, encoding="utf-8") as f:
                cfg.update(json.load(f))
        except (json.JSONDecodeError, OSError):
            pass
    return cfg


def save_config(cfg: dict) -> None:
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


# ---------- API Roblox ----------
def clean_cookie(raw: str) -> str:
    value = raw.strip().strip('"')
    if value.upper().startswith(COOKIE_NAME + "="):
        value = value.split("=", 1)[1]
    if not value or re.search(r"[\s;]", value):
        raise RobloxError("некорректное значение cookie")
    return value


def get_authenticated_user(cookie: str) -> dict:
    """Проверяет сессию и возвращает {id, name, displayName}."""
    req = urllib.request.Request(
        "https://users.roblox.com/v1/users/authenticated",
        headers={"Cookie": f"{COOKIE_NAME}={cookie}", "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            raise RobloxError("сессия недействительна, войдите в аккаунт заново") from exc
        raise RobloxError(f"HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RobloxError("нет связи с Roblox") from exc
    if "id" not in data or "name" not in data:
        raise RobloxError("неожиданный ответ Roblox")
    return data


def get_auth_ticket(cookie: str, place_id: str) -> str:
    """Одноразовый билет для запуска игры от имени аккаунта."""
    url = "https://auth.roblox.com/v1/authentication-ticket"
    headers = {
        "Cookie": f"{COOKIE_NAME}={cookie}",
        "User-Agent": USER_AGENT,
        "Referer": f"https://www.roblox.com/games/{place_id}",
        "Origin": "https://www.roblox.com",
        "Content-Type": "application/json",
    }
    csrf = ""
    for _attempt in range(2):
        req = urllib.request.Request(url, data=b"{}", method="POST",
                                     headers={**headers, "x-csrf-token": csrf})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                ticket = resp.headers.get("rbx-authentication-ticket")
                if ticket:
                    return ticket
                raise RobloxError("Roblox не выдал билет запуска")
        except urllib.error.HTTPError as exc:
            if exc.code == 403 and exc.headers.get("x-csrf-token"):
                csrf = exc.headers["x-csrf-token"]  # первый запрос всегда возвращает токен
                continue
            if exc.code == 401:
                raise RobloxError("сессия истекла, войдите в аккаунт заново") from exc
            raise RobloxError(f"HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise RobloxError("нет связи с Roblox") from exc
    raise RobloxError("не удалось получить билет запуска")


def build_launch_uri(ticket: str, place_id: str) -> str:
    tracker = random.randint(10_000_000_000, 99_999_999_999)
    place_url = ("https://assetgame.roblox.com/game/PlaceLauncher.ashx?request=RequestGame"
                 f"&browserTrackerId={tracker}&placeId={place_id}&isPlayTogetherGame=false")
    return ("roblox-player:1+launchmode:play"
            f"+gameinfo:{ticket}+launchtime:{int(time.time() * 1000)}"
            f"+placelauncherurl:{urllib.parse.quote(place_url, safe='')}"
            f"+browsertrackerid:{tracker}+robloxLocale:en_us+gameLocale:en_us+channel:+LaunchExp:InApp")


def parse_place_id(text: str):
    text = text.strip()
    match = (re.search(r"/games/(\d+)", text) or re.search(r"placeId=(\d+)", text)
             or re.fullmatch(r"(\d+)", text))
    return match.group(1) if match else None


# ---------- Мульти-запуск ----------
def hold_roblox_mutex():
    """Занимает ROBLOX_singletonMutex. Возвращает (handle, мы_первые)."""
    if os.name != "nt":
        return None, False
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    handle = kernel32.CreateMutexW(None, True, "ROBLOX_singletonMutex")
    first = bool(handle) and ctypes.get_last_error() != ERROR_ALREADY_EXISTS
    return handle, first


# ---------- Окно входа (отдельный процесс) ----------
def login_window() -> int:
    """Показывает сайт Roblox. После входа печатает COOKIE:<значение> и закрывается."""
    try:
        import webview  # pywebview
    except Exception as exc:  # noqa: BLE001 - нет модуля или не загрузилась его зависимость
        print("ERROR:IMPORT:" + repr(exc), flush=True)
        return 2
    closed = threading.Event()
    window = webview.create_window("Вход в Roblox (окно закроется само после входа)",
                                   LOGIN_URL, width=520, height=760)
    window.events.closed += lambda *_: closed.set()

    def watcher() -> None:
        while not closed.is_set():
            time.sleep(1.5)
            try:
                jars = window.get_cookies()
            except Exception:  # noqa: BLE001 - окно может быть в процессе закрытия
                continue
            for jar in jars or []:
                morsel = jar.get(COOKIE_NAME)
                if morsel is not None and morsel.value:
                    print("COOKIE:" + morsel.value, flush=True)
                    window.destroy()
                    return

    webview.start(watcher, private_mode=True)  # приватный режим: аккаунты не смешиваются
    return 0


def parse_login_output(stdout: str):
    """Разбирает вывод окна входа: (cookie, ошибка_импорта)."""
    cookie, error = "", ""
    for line in stdout.splitlines():
        if line.startswith("COOKIE:"):
            cookie = line[len("COOKIE:"):].strip()
        elif line.startswith("ERROR:IMPORT:"):
            error = line[len("ERROR:IMPORT:"):].strip()
    return cookie, error


# ---------- Интерфейс ----------
class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Roblox Multi Launcher")
        self.geometry("520x520")
        self.cfg = load_config()
        self.notes = {}  # user_id -> пометка
        self.mutex_handle, self.mutex_ok = hold_roblox_mutex()
        self._build_ui()
        self._refresh()
        if os.name == "nt" and not self.mutex_ok:
            self._set_status("Roblox уже запущен: закройте все окна Roblox и перезапустите программу, "
                             "иначе второе окно не откроется.")

    def _build_ui(self) -> None:
        pad = {"padx": 8, "pady": 4}
        box = ttk.LabelFrame(self, text="Аккаунты")
        box.pack(fill="both", expand=True, **pad)
        self.listbox = tk.Listbox(box, selectmode="extended", height=12, exportselection=False)
        self.listbox.pack(fill="both", expand=True, padx=4, pady=4)
        row = ttk.Frame(box)
        row.pack(fill="x", padx=4, pady=2)
        ttk.Button(row, text="Добавить аккаунт (сайт Roblox)",
                   command=self.add_via_site).pack(side="left", padx=2)
        ttk.Button(row, text="По cookie", command=self.add_via_cookie).pack(side="left", padx=2)
        row2 = ttk.Frame(box)
        row2.pack(fill="x", padx=4, pady=2)
        ttk.Button(row2, text="Проверить сессии", command=self.check_sessions).pack(side="left", padx=2)
        ttk.Button(row2, text="Выбрать все",
                   command=lambda: self.listbox.select_set(0, "end")).pack(side="left", padx=2)
        ttk.Button(row2, text="Удалить выбранные", command=self.remove_accounts).pack(side="left", padx=2)

        ttk.Button(self, text="Start", command=self.start_dialog).pack(fill="x", padx=8, pady=6, ipady=8)
        self.status = tk.StringVar(value="Добавьте аккаунты, затем нажмите Start.")
        ttk.Label(self, textvariable=self.status, foreground="gray",
                  wraplength=490).pack(anchor="w", padx=8, pady=4)

    # ----- вспомогательное -----
    def _set_status(self, text: str) -> None:
        self.after(0, lambda: self.status.set(text))

    def _label(self, acc: dict) -> str:
        note = self.notes.get(acc["user_id"], "")
        display = f" ({acc['display']})" if acc.get("display") and acc["display"] != acc["name"] else ""
        return f"{acc['name']}{display}   id {acc['user_id']}" + (f"   [{note}]" if note else "")

    def _refresh(self) -> None:
        keep = {self.cfg["accounts"][i]["user_id"] for i in self.listbox.curselection()
                if i < len(self.cfg["accounts"])}
        self.listbox.delete(0, "end")
        for i, acc in enumerate(self.cfg["accounts"]):
            self.listbox.insert("end", self._label(acc))
            if acc["user_id"] in keep:
                self.listbox.select_set(i)

    def _selected(self) -> list:
        """Выбранные аккаунты (если ничего не выбрано - все)."""
        idx = list(self.listbox.curselection())
        accounts = self.cfg["accounts"]
        return [accounts[i] for i in idx] if idx else list(accounts)

    # ----- добавление аккаунтов -----
    def _store_account(self, cookie: str, user: dict) -> None:
        record = {"user_id": user["id"], "name": user["name"],
                  "display": user.get("displayName", ""), "cookie": protect(cookie)}
        for i, acc in enumerate(self.cfg["accounts"]):
            if acc["user_id"] == user["id"]:
                self.cfg["accounts"][i] = record  # повторный вход: обновляем сессию
                break
        else:
            self.cfg["accounts"].append(record)
        save_config(self.cfg)
        self.notes.pop(user["id"], None)
        self._refresh()
        self._set_status(f"Аккаунт {user['name']} добавлен.")

    def add_via_site(self) -> None:
        self._set_status("Откройте окно входа, войдите в аккаунт Roblox. Окно закроется само.")

        def job() -> None:
            try:
                proc = subprocess.run([sys.executable, os.path.abspath(__file__), "--login"],
                                      capture_output=True, text=True)
            except OSError as exc:
                self._set_status(f"Не удалось открыть окно входа: {exc}")
                return
            cookie, import_error = parse_login_output(proc.stdout)
            if import_error:
                self.after(0, lambda: self._offer_install(import_error))
                return
            if not cookie:
                lines = (proc.stderr or "").strip().splitlines()
                detail = f" Ошибка окна: {lines[-1]}" if proc.returncode != 0 and lines else ""
                self._set_status("Вход не завершён (окно закрыто без входа или сессия не получена)." + detail)
                return
            try:
                user = get_authenticated_user(clean_cookie(cookie))
            except RobloxError as exc:
                self._set_status(f"Сессия не принята: {exc}")
                return
            self.after(0, lambda: self._store_account(cookie, user))

        threading.Thread(target=job, daemon=True).start()

    def _offer_install(self, detail: str) -> None:
        """pywebview не загружается в том Python, в котором запущена программа: предлагаем поставить."""
        agree = messagebox.askyesno(
            "Нужен pywebview",
            f"Программа запущена в этом Python:\n{sys.executable}\n\n"
            f"В нём не загружается pywebview:\n{detail}\n\n"
            "Установить (или переустановить) pywebview в этот Python сейчас?")
        if not agree:
            self._set_status("Без pywebview используйте кнопку «По cookie».")
            return
        self._set_status("Установка pywebview, подождите...")

        def job() -> None:
            try:
                proc = subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", "pywebview"],
                                      capture_output=True, text=True)
            except OSError as exc:
                self._set_status(f"Не удалось запустить pip: {exc}")
                return
            if proc.returncode != 0:
                lines = (proc.stderr or proc.stdout).strip().splitlines()
                self._set_status("Не удалось установить pywebview: " + (lines[-1] if lines else "неизвестная ошибка"))
                return
            self._set_status("pywebview установлен. Нажмите «Добавить аккаунт (сайт Roblox)» ещё раз.")

        threading.Thread(target=job, daemon=True).start()

    def add_via_cookie(self) -> None:
        raw = simpledialog.askstring(
            "Добавить по cookie",
            "Вставьте значение .ROBLOSECURITY вашего аккаунта.\n"
            "Оно хранится только на этом компьютере в зашифрованном виде.",
            parent=self, show="*")
        if not raw:
            return

        def job() -> None:
            try:
                cookie = clean_cookie(raw)
                user = get_authenticated_user(cookie)
            except RobloxError as exc:
                self._set_status(f"Сессия не принята: {exc}")
                return
            self.after(0, lambda: self._store_account(cookie, user))

        threading.Thread(target=job, daemon=True).start()

    def remove_accounts(self) -> None:
        idx = set(self.listbox.curselection())
        if not idx:
            return
        self.cfg["accounts"] = [a for i, a in enumerate(self.cfg["accounts"]) if i not in idx]
        save_config(self.cfg)
        self._refresh()

    def check_sessions(self) -> None:
        accounts = list(self.cfg["accounts"])

        def job() -> None:
            for i, acc in enumerate(accounts, 1):
                self._set_status(f"[{i}/{len(accounts)}] Проверка {acc['name']}...")
                try:
                    get_authenticated_user(unprotect(acc["cookie"]))
                    self.notes[acc["user_id"]] = "сессия активна"
                except (RobloxError, OSError) as exc:
                    self.notes[acc["user_id"]] = f"ошибка: {exc}"
            self.after(0, self._refresh)
            self._set_status("Проверка завершена.")

        threading.Thread(target=job, daemon=True).start()

    # ----- запуск -----
    def start_dialog(self) -> None:
        accounts = self._selected()
        if not accounts:
            messagebox.showinfo("Start", "Сначала добавьте аккаунты.")
            return
        if os.name == "nt" and not self.mutex_ok:
            messagebox.showwarning(
                "Roblox уже запущен",
                "Закройте все окна Roblox и перезапустите программу, иначе откроется только одно окно.")
            return
        win = tk.Toplevel(self)
        win.title("Start")
        win.attributes("-topmost", True)
        win.resizable(False, False)
        ttk.Label(win, text="Place ID или ссылка на игру").grid(row=0, column=0, sticky="w", padx=10, pady=(10, 2))
        place_entry = ttk.Entry(win, width=40)
        place_entry.grid(row=1, column=0, padx=10)
        place_entry.insert(0, self.cfg.get("last_place", ""))
        ttk.Label(win, text="Пауза между окнами, сек").grid(row=2, column=0, sticky="w", padx=10, pady=(8, 2))
        delay_var = tk.StringVar(value=str(self.cfg.get("delay", 10)))
        ttk.Spinbox(win, from_=3, to=60, textvariable=delay_var, width=6).grid(row=3, column=0, sticky="w", padx=10)
        ttk.Label(win, foreground="gray", text=f"Аккаунтов к запуску: {len(accounts)}").grid(
            row=4, column=0, sticky="w", padx=10, pady=4)

        def go() -> None:
            place_id = parse_place_id(place_entry.get())
            if not place_id:
                messagebox.showerror("Place ID", "Укажите число (Place ID) или ссылку вида roblox.com/games/123...",
                                     parent=win)
                return
            try:
                delay = max(3, min(60, int(delay_var.get())))
            except ValueError:
                delay = 10
            self.cfg["last_place"] = place_id
            self.cfg["delay"] = delay
            save_config(self.cfg)
            win.destroy()
            self._launch(accounts, place_id, delay)

        ttk.Button(win, text="Запустить", command=go).grid(row=5, column=0, pady=(2, 10))
        place_entry.focus_set()
        place_entry.bind("<Return>", lambda _e: go())

    def _launch(self, accounts: list, place_id: str, delay: int) -> None:
        def job() -> None:
            failed = []
            for i, acc in enumerate(accounts, 1):
                name = acc["name"]
                self._set_status(f"[{i}/{len(accounts)}] {name}: запуск игры {place_id}...")
                try:
                    ticket = get_auth_ticket(unprotect(acc["cookie"]), place_id)
                    os.startfile(build_launch_uri(ticket, place_id))  # noqa: S606 - протокол roblox-player:
                except (RobloxError, OSError, AttributeError) as exc:
                    failed.append(f"{name} ({exc})")
                    continue
                if i < len(accounts):
                    time.sleep(delay)
            if failed:
                self._set_status("Готово, но были ошибки: " + "; ".join(failed))
            else:
                self._set_status(f"Запущено аккаунтов: {len(accounts)}. Окна Roblox открываются...")

        threading.Thread(target=job, daemon=True).start()


if __name__ == "__main__":
    if "--login" in sys.argv:
        sys.exit(login_window())
    App().mainloop()