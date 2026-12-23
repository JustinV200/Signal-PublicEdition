"""The KeyForge Tk window: type text, Generate keystrokes, then Download CSV or TypeIt.

Ported from KeyForge's app.py. The user selector and the TypeIt/WPM controls live in
their own mixins (user_selector.py, typeit.py); this class builds the window, loads
the model in the background and runs Generate.
"""

import threading
import tkinter as tk
from tkinter import messagebox, ttk

from keyforge.config import WINDOW_SIZE, WINDOW_TITLE, Settings
from keyforge.synth import load_model, predict_keystrokes
from keyforge.ui.csv_download import save_keystrokes_csv
from keyforge.ui.typeit import TypeItMixin
from keyforge.ui.user_selector import UserSelectorMixin

# Progress bar step interval in ms while busy.
_PROGRESS_INTERVAL_MS = 10
# The status line's width before it wraps, a bit under the window's own.
_STATUS_WRAP_PX = 380


class KeyForgeApp(UserSelectorMixin, TypeItMixin, tk.Tk):
    """The main window. Call mainloop() to run it.

    Args:
        settings: Where the model files and user adapters are.
    """

    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.title(WINDOW_TITLE)
        self.geometry(WINDOW_SIZE)

        ttk.Label(self, text="Enter text to generate keystrokes:").pack(pady=10)
        self.input_entry = tk.Text(self, width=50, height=10)
        self.input_entry.pack(pady=5)

        self.generate_button = ttk.Button(
            self, text="Generate Keystrokes", command=self.generate_keystrokes
        )
        self.generate_button.pack(pady=10)
        # Download and TypeIt are disabled until keystrokes exist.
        self.download_button = ttk.Button(
            self, text="Download CSV", command=self.download_csv, state="disabled"
        )
        self.download_button.pack(pady=5)
        self.typeit_button = ttk.Button(self, text="TypeIt", command=self.typeit, state="disabled")
        self.typeit_button.pack(pady=5)

        self.build_user_selector()
        self.build_wpm_slider()

        self.status_var = tk.StringVar(value="")
        # Wraps: a refusal to type can be a couple of lines long.
        ttk.Label(self, textvariable=self.status_var, wraplength=_STATUS_WRAP_PX).pack(pady=(8, 2))
        self.progress = ttk.Progressbar(self, mode="indeterminate", length=200)
        self.progress.pack(pady=2)

        self.keystrokes = None
        # Loaded once in the background so the UI stays responsive and later Generate
        # clicks don't re-pay the DeBERTa load (about 10-30 s on CPU).
        self.model_bundle = None
        self.generate_button.config(state="disabled")
        self._set_busy(True, "Loading model...")
        threading.Thread(target=self._load_model_worker, daemon=True).start()

    def _load_model_worker(self) -> None:
        try:
            bundle = load_model(self.settings)
        except Exception as error:  # shown to the user in _load_model_done
            self.after(0, self._load_model_done, None, error)
            return
        self.after(0, self._load_model_done, bundle, None)

    def _load_model_done(self, bundle, error) -> None:
        self._set_busy(False, "")
        if error is not None:
            messagebox.showerror("Error", f"Failed to load model:\n{error}")
            self.status_var.set("Model failed to load.")
            return
        self.model_bundle = bundle
        self.generate_button.config(state="normal")
        self.status_var.set("Model ready.")

    def generate_keystrokes(self) -> None:
        """Predict keystrokes for the entered text on a background thread."""
        input_text = self.input_entry.get("1.0", "end-1c").strip()
        if not input_text:
            self.status_var.set("No text entered.")
            return
        self._set_busy(True, "Synthesizing keystrokes...")
        threading.Thread(target=self._generate_worker, args=(input_text,), daemon=True).start()

    def _generate_worker(self, input_text: str) -> None:
        try:
            df = predict_keystrokes(input_text, self.model_bundle)
        except Exception as error:  # surfaced on the UI thread
            self.after(0, self._generate_done, None, error)
            return
        self.after(0, self._generate_done, df, None)

    def _generate_done(self, df, error) -> None:
        self._set_busy(False, "")
        if error is not None:
            messagebox.showerror("Error", f"Failed to generate keystrokes:\n{error}")
            return
        self.keystrokes = df
        self.download_button.config(state="normal")
        self.typeit_button.config(state="normal")
        self.status_var.set(f"Ready — {len(df)} keystrokes generated.")

    def download_csv(self) -> None:
        """Ask where to save the keystrokes and write the CSV there."""
        if self.keystrokes is None:
            messagebox.showwarning("No data", "Generate keystrokes first.")
            return
        save_keystrokes_csv(self.keystrokes)

    def _set_busy(self, busy: bool, message: str = "") -> None:
        """Show message; while busy, spin the progress bar and disable the buttons."""
        self.status_var.set(message)
        if busy:
            self.progress.start(_PROGRESS_INTERVAL_MS)
            self.generate_button.config(state="disabled")
            self.download_button.config(state="disabled")
            self.typeit_button.config(state="disabled")
            return
        self.progress.stop()
        # Generate only works once the model bundle has loaded.
        if self.model_bundle is not None:
            self.generate_button.config(state="normal")
