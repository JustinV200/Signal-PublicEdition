"""The window's User row: pick a per-user adapter from the users dir, or the base model.

A mixin for KeyForgeApp; it expects self.settings, self.model_bundle and self.status_var.
"""

import tkinter as tk
from tkinter import messagebox, ttk

from keyforge.synth import ADAPTER_FILE, apply_user_adapter, clear_user_adapter, list_users

DEFAULT_USER_LABEL = "Default (base model)"


class UserSelectorMixin:
    """Builds and runs the User combobox and its Refresh button."""

    def build_user_selector(self) -> None:
        """Add the User row to the window and fill it from the users dir."""
        frame = ttk.Frame(self)
        frame.pack(pady=(8, 2), fill="x", padx=20)
        ttk.Label(frame, text="User:").pack(side="left")
        self.user_var = tk.StringVar(value=DEFAULT_USER_LABEL)
        self.user_combo = ttk.Combobox(
            frame, textvariable=self.user_var, state="readonly", width=22
        )
        self.user_combo.pack(side="left", padx=(6, 6))
        self.user_combo.bind("<<ComboboxSelected>>", self._on_user_change)
        ttk.Button(frame, text="Refresh", command=self._refresh_users, width=8).pack(side="left")
        self._refresh_users()

    def _refresh_users(self) -> None:
        """Rescan the users dir and update the choices."""
        # The original creates the users folder so there's somewhere to drop adapters.
        self.settings.users_dir.mkdir(parents=True, exist_ok=True)
        values = [DEFAULT_USER_LABEL] + list_users(self.settings.users_dir)
        self.user_combo["values"] = values
        if self.user_var.get() not in values:
            self.user_var.set(DEFAULT_USER_LABEL)

    def _on_user_change(self, _event=None) -> None:
        if self.model_bundle is None:
            # Model still loading: revert silently.
            self.user_var.set(DEFAULT_USER_LABEL)
            return
        name = self.user_var.get()
        try:
            if name == DEFAULT_USER_LABEL:
                clear_user_adapter(self.model_bundle)
                self.status_var.set("Using base model.")
            else:
                apply_user_adapter(self.model_bundle, self.settings.users_dir / name / ADAPTER_FILE)
                self.status_var.set(f"Loaded adapter for {name}.")
        except Exception as error:  # a bad adapter file: tell the user, fall back to base
            messagebox.showerror("User load failed", f"Could not load adapter:\n{error}")
            self.user_var.set(DEFAULT_USER_LABEL)
            self._revert_to_base_model()

    def _revert_to_base_model(self) -> None:
        """Clear a half-applied adapter; a failure here is shown, not raised."""
        try:
            clear_user_adapter(self.model_bundle)
        except Exception as error:
            self.status_var.set(f"Could not revert to the base model: {error}")
