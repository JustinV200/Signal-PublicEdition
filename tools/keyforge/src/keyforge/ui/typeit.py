"""The window's WPM slider and TypeIt button: count down, then replay into the focused window.

A mixin for KeyForgeApp; it expects self.settings, self.keystrokes, self.status_var and
the generate/typeit buttons. The slider only scales replay; the CSV is always the raw
model prediction.
"""

import threading
import tkinter as tk
from tkinter import messagebox, ttk

from keyforge.config import BASELINE_WPM, COUNTDOWN_SECONDS, WPM_MAX, WPM_MIN
from keyforge.replay import type_keystrokes

_COUNTDOWN_TICK_MS = 1000


class TypeItMixin:
    """Builds the Typing speed slider and runs TypeIt."""

    def build_wpm_slider(self) -> None:
        """Add the Typing speed slider (default 40 WPM, the average typist)."""
        self.wpm_var = tk.IntVar(value=int(BASELINE_WPM))
        frame = ttk.Frame(self)
        frame.pack(pady=(10, 2), fill="x", padx=20)
        self.wpm_label = ttk.Label(frame, text=f"Typing speed: {self.wpm_var.get()} WPM")
        self.wpm_label.pack(anchor="w")
        ttk.Scale(
            frame,
            from_=WPM_MIN,
            to=WPM_MAX,
            orient="horizontal",
            variable=self.wpm_var,
            command=self._on_wpm_change,
        ).pack(fill="x")

    def _on_wpm_change(self, _value) -> None:
        # The Scale sends floats; the IntVar keeps the label a whole number.
        self.wpm_label.config(text=f"Typing speed: {self.wpm_var.get()} WPM")

    def typeit(self) -> None:
        """Count down so the user can click the target window, then type the keystrokes."""
        if self.keystrokes is None:
            messagebox.showwarning("No data", "Generate keystrokes first.")
            return
        self.typeit_button.config(state="disabled")
        self.generate_button.config(state="disabled")
        self._countdown(COUNTDOWN_SECONDS)

    def _countdown(self, seconds_left: int) -> None:
        if seconds_left > 0:
            self.status_var.set(f"Typing in {seconds_left}... (click target window now)")
            self.after(_COUNTDOWN_TICK_MS, self._countdown, seconds_left - 1)
            return
        self.status_var.set("Typing...")
        threading.Thread(target=self._replay_worker, daemon=True).start()

    def _replay_worker(self) -> None:
        message = "Done typing."
        try:
            type_keystrokes(self.keystrokes, self.wpm_var.get(), self.settings.passive_layers)
        except Exception as error:
            # This thread has no caller to report to, so the status line says it.
            message = str(error) or type(error).__name__
        self.after(0, self._replay_done, message)

    def _replay_done(self, message: str) -> None:
        self.status_var.set(message)
        self.typeit_button.config(state="normal")
        self.generate_button.config(state="normal")
