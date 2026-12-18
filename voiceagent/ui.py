"""A small window for the assistant: status, conversation, text box, settings."""
from __future__ import annotations

import os
import queue
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import messagebox, scrolledtext, ttk

from .config import APP_NAME, DATA_DIR, load_config, save_settings
from .controller import Controller, SetupError
from .omniroute import PROVIDERS, install_node_with_winget

STATUS = {
    "starting": ("#e0a000", "Starting..."),
    "idle": ("#888888", "Idle"),
    "listening": ("#2e9e4f", "Listening"),
    "thinking": ("#3b7dd8", "Thinking..."),
    "speaking": ("#8a4fd8", "Speaking"),
    "setup": ("#d83b3b", "Setup needed"),
}
KOKORO_VOICES = [
    "af_heart", "af_bella", "af_nicole", "af_sarah", "af_sky",
    "am_adam", "am_michael", "bf_emma", "bf_isabella", "bm_george", "bm_lewis",
]
WHISPER_MODELS = ["tiny.en", "base.en", "small.en"]


class App:
    def __init__(self) -> None:
        if sys.platform == "win32":
            try:
                import ctypes

                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                pass
        self.cfg = load_config()
        self.events: queue.Queue = queue.Queue()
        self.ctl = Controller(
            self.cfg, self._emit, voice=True, speak=True, show_confirm=self._show_confirm
        )
        self._assistant_open = False
        self._closing = False

        self.root = tk.Tk()
        self.root.title(APP_NAME)
        self.root.geometry("640x560")
        self.root.minsize(480, 380)
        self._build()
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        self.root.after(80, self._pump)
        threading.Thread(target=self._boot, daemon=True).start()

    # ---- layout ----

    def _build(self) -> None:
        top = ttk.Frame(self.root, padding=(10, 8))
        top.pack(fill="x")
        self.dot = tk.Canvas(top, width=16, height=16, highlightthickness=0)
        self.dot_item = self.dot.create_oval(2, 2, 14, 14, fill=STATUS["starting"][0], outline="")
        self.dot.pack(side="left")
        self.status_label = ttk.Label(top, text=STATUS["starting"][1], font=("Segoe UI", 11, "bold"))
        self.status_label.pack(side="left", padx=6)

        ttk.Button(top, text="Settings", command=self._open_settings).pack(side="right")
        ttk.Button(top, text="Stop", command=self.ctl.stop_speaking).pack(side="right", padx=6)
        self.mic_on = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            top, text="Microphone", variable=self.mic_on,
            command=lambda: self.ctl.set_mic(self.mic_on.get()),
        ).pack(side="right", padx=6)

        self.log = scrolledtext.ScrolledText(
            self.root, wrap="word", state="disabled", font=("Segoe UI", 10), padx=8, pady=6
        )
        self.log.pack(fill="both", expand=True, padx=10)
        self.log.tag_config("user", foreground="#1b4f9c", font=("Segoe UI", 10, "bold"))
        self.log.tag_config("assistant", foreground="#222222")
        self.log.tag_config("system", foreground="#888888", font=("Segoe UI", 9))
        self.log.tag_config("error", foreground="#c0392b")

        bottom = ttk.Frame(self.root, padding=10)
        bottom.pack(fill="x")
        self.entry = ttk.Entry(bottom)
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda _e: self._send())
        ttk.Button(bottom, text="Send", command=self._send).pack(side="left", padx=(6, 0))
        self.entry.focus_set()

    def _send(self) -> None:
        text = self.entry.get().strip()
        if text:
            self.entry.delete(0, "end")
            self.ctl.submit_text(text)

    # ---- events from background threads ----

    def _emit(self, kind: str, text: str = "") -> None:
        self.events.put((kind, text))

    def _boot(self) -> None:
        try:
            self.ctl.start()
        except SetupError as exc:
            self.events.put(("setup_error", exc))
        except Exception as exc:
            self.events.put(("fatal", f"Couldn't start: {type(exc).__name__}: {exc}"))

    def _pump(self) -> None:
        try:
            while True:
                kind, payload = self.events.get_nowait()
                self._handle(kind, payload)
        except queue.Empty:
            pass
        if not self._closing:
            self.root.after(80, self._pump)

    def _handle(self, kind: str, payload) -> None:
        if kind == "call":
            payload()
        elif kind == "status":
            self._set_status(payload)
        elif kind == "assistant_delta":
            if not self._assistant_open:
                self._append("Assistant: ", "user")
                self._assistant_open = True
            self._append(payload, "assistant", newline=False)
        elif kind == "assistant_end":
            self._end_line()
        elif kind == "user":
            self._end_line()
            self._append(f"You: {payload}", "user")
        elif kind == "tool":
            self._end_line()
            self._append(f"Using tool: {payload}", "system")
        elif kind == "system":
            self._end_line()
            self._append(payload, "system")
        elif kind == "error":
            self._end_line()
            self._append(payload, "error")
        elif kind == "provider_needed":
            self._end_line()
            self._append("To get started, connect a free AI provider. It takes a minute.", "system")
            self._open_provider_dialog()
        elif kind == "setup_error":
            self._on_setup_error(payload)
        elif kind == "fatal":
            self._set_status("setup")
            self._append(payload, "error")

    def _end_line(self) -> None:
        if self._assistant_open:
            self._append("", "assistant")
            self._assistant_open = False

    def _append(self, text: str, tag: str, newline: bool = True) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text + ("\n" if newline else ""), tag)
        self.log.see("end")
        self.log.configure(state="disabled")

    def _set_status(self, state: str) -> None:
        color, label = STATUS.get(state, STATUS["idle"])
        self.dot.itemconfig(self.dot_item, fill=color)
        self.status_label.configure(text=label)

    # ---- setup problems ----

    def _on_setup_error(self, exc: SetupError) -> None:
        self._set_status("setup")
        self._append(str(exc), "error")
        if exc.needs_node:
            if messagebox.askyesno(
                "Node.js needed",
                "The AI router (OmniRoute) needs Node.js, which isn't installed.\n\n"
                "Install it now with Windows' built-in installer (winget)?",
            ):
                self._append("Installing Node.js. This can take a few minutes...", "system")

                def work() -> None:
                    ok, msg = install_node_with_winget()
                    self.events.put(("call", lambda: (self._append(msg, "system" if ok else "error"),
                                                      messagebox.showinfo(APP_NAME, msg))))

                threading.Thread(target=work, daemon=True).start()
        else:
            messagebox.showerror(APP_NAME, str(exc))

    # ---- confirmation dialog (called from the worker thread) ----

    def _show_confirm(self, question: str, answer):
        box: dict = {}
        ready = threading.Event()

        def make() -> None:
            win = tk.Toplevel(self.root)
            win.title("Please confirm")
            win.transient(self.root)
            win.attributes("-topmost", True)
            ttk.Label(win, text=question, wraplength=420, justify="left", padding=14).pack()
            row = ttk.Frame(win, padding=(14, 0, 14, 14))
            row.pack(anchor="e")
            ttk.Button(row, text="No", command=lambda: answer("no")).pack(side="right", padx=4)
            ttk.Button(row, text="Yes", command=lambda: answer("yes")).pack(side="right")
            win.protocol("WM_DELETE_WINDOW", lambda: answer("no"))
            box["win"] = win
            ready.set()

        self.events.put(("call", make))
        ready.wait(5)

        def close() -> None:
            def destroy() -> None:
                win = box.get("win")
                if win is not None and win.winfo_exists():
                    win.destroy()

            self.events.put(("call", destroy))

        return close

    # ---- provider dialog ----

    def _open_provider_dialog(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("Connect an AI provider")
        win.transient(self.root)
        frame = ttk.Frame(win, padding=14)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame, wraplength=380, justify="left",
            text="Pick a provider with a free tier, create an API key on its website, then paste the key here.",
        ).pack(anchor="w", pady=(0, 10))

        choice = tk.StringVar(value=PROVIDERS[0][0])
        ttk.Combobox(frame, textvariable=choice, values=[p[0] for p in PROVIDERS], state="readonly").pack(fill="x")

        def selected():
            return next(p for p in PROVIDERS if p[0] == choice.get())

        ttk.Button(frame, text="Open the page to get a free key",
                   command=lambda: webbrowser.open(selected()[3])).pack(anchor="w", pady=6)
        ttk.Label(frame, text="API key").pack(anchor="w")
        key = ttk.Entry(frame, show="*")
        key.pack(fill="x")
        result = ttk.Label(frame, text="", wraplength=380, justify="left")
        result.pack(anchor="w", pady=8)
        connect = ttk.Button(frame, text="Connect")
        connect.pack(anchor="e")

        def do_connect() -> None:
            api_key = key.get().strip()
            if not api_key:
                result.configure(text="Paste your API key first.")
                return
            _label, pid, name, _url = selected()
            connect.configure(state="disabled")
            result.configure(text="Connecting...")

            def work() -> None:
                ok, msg = self.ctl.omni.add_provider(pid, name, api_key)

                def done() -> None:
                    if not win.winfo_exists():
                        return
                    result.configure(text=msg)
                    connect.configure(state="normal")
                    if ok:
                        self._append(f"{msg} You can start talking now.", "system")
                        win.destroy()

                self.events.put(("call", done))

            threading.Thread(target=work, daemon=True).start()

        connect.configure(command=do_connect)

    # ---- settings ----

    def _open_settings(self) -> None:
        cfg = self.cfg
        win = tk.Toplevel(self.root)
        win.title("Settings")
        win.transient(self.root)
        f = ttk.Frame(win, padding=14)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)

        voice = tk.StringVar(value=cfg.kokoro_voice)
        whisper = tk.StringVar(value=cfg.whisper_model)
        barge = tk.BooleanVar(value=cfg.barge_in)
        simple = tk.StringVar(value=cfg.model_simple)
        complex_ = tk.StringVar(value=cfg.model_complex)
        coding = tk.StringVar(value=cfg.model_coding)

        rows = [
            ("Voice", ttk.Combobox(f, textvariable=voice, values=KOKORO_VOICES)),
            ("Speech recognition", ttk.Combobox(f, textvariable=whisper, values=WHISPER_MODELS)),
            ("Model for simple requests", ttk.Entry(f, textvariable=simple)),
            ("Model for complex requests", ttk.Entry(f, textvariable=complex_)),
            ("Model for coding", ttk.Entry(f, textvariable=coding)),
        ]
        for i, (label, widget) in enumerate(rows):
            ttk.Label(f, text=label).grid(row=i, column=0, sticky="w", pady=3, padx=(0, 10))
            widget.grid(row=i, column=1, sticky="ew", pady=3)
        ttk.Checkbutton(f, text="Let me interrupt by speaking (use headphones)", variable=barge).grid(
            row=len(rows), column=0, columnspan=2, sticky="w", pady=6
        )

        note = ttk.Label(f, text="", foreground="#888888")
        note.grid(row=len(rows) + 1, column=0, columnspan=2, sticky="w")

        def save() -> None:
            save_settings({
                "KOKORO_VOICE": voice.get().strip(),
                "WHISPER_MODEL": whisper.get().strip(),
                "BARGE_IN": "1" if barge.get() else "0",
                "MODEL_SIMPLE": simple.get().strip(),
                "MODEL_COMPLEX": complex_.get().strip(),
                "MODEL_CODING": coding.get().strip(),
            })
            note.configure(text="Saved. Restart the app to apply.")

        buttons = ttk.Frame(f)
        buttons.grid(row=len(rows) + 2, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        ttk.Button(buttons, text="Connect a provider...", command=self._open_provider_dialog).pack(side="left")
        ttk.Button(buttons, text="OmniRoute dashboard",
                   command=lambda: webbrowser.open(self.ctl.omni.dashboard_url)).pack(side="left", padx=6)
        ttk.Button(buttons, text="Data folder", command=self._open_data_folder).pack(side="left")
        ttk.Button(buttons, text="Save", command=save).pack(side="right")

    def _open_data_folder(self) -> None:
        if sys.platform == "win32":
            os.startfile(DATA_DIR)  # type: ignore[attr-defined]
        else:
            webbrowser.open(DATA_DIR.as_uri())

    # ---- shutdown ----

    def _close(self) -> None:
        if self._closing:
            return
        self._closing = True
        self.root.title(f"{APP_NAME} - closing...")
        worker = threading.Thread(target=self.ctl.shutdown, daemon=True)
        worker.start()

        def wait() -> None:
            if worker.is_alive():
                self.root.after(150, wait)
            else:
                self.root.destroy()

        wait()


def run_ui() -> int:
    App().root.mainloop()
    return 0
