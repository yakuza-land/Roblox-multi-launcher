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
