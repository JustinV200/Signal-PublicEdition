"""The vault's own add / change-password window (tkinter), shown by the `vault dialog` process.

The owner types the username and password here, in the vault process; nothing
secret ever goes through the console or an agent. Built like
unlock/passphrase_dialog.py (same Tk cleanup). Return does NOT save: Save is a
deliberate click. Only `ask_login` is public.
"""

import gc
import sys
import tkinter as tk

from signal_confirm import sanitize_text

from vault.dialogs.entries import entries_error, generate_password
from vault.dialogs.requests import (
    MODE_ADD,
    OUTCOME_CANCELLED,
    OUTCOME_SAVED,
    OUTCOME_TIMED_OUT,
    VIA_AGENT,
    VIA_PAGE,
    LoginDialogRequest,
    LoginDialogResult,
)
from vault.secret import Secret

MASK_CHARACTER = "•"
MAX_SHOWN_CHARS = 120
ENTRY_WIDTH_CHARS = 44
PADDING_PX = 10
TITLE_ADD = "Signal vault: add a login"
TITLE_PASSWORD = "Signal vault: change a password"
VIA_WORDS = {
    VIA_PAGE: "You asked from the Vault page.",
    VIA_AGENT: "Claude asked to add this login. Only save it if you asked Claude to.",
    "": "From a terminal.",
}
FILLS_ASK = "asks you each time"
FILLS_NEVER = "without asking (Windows Hello only)" if sys.platform == "win32" else "without asking"
GENERATED_NOTE = (
    "Generated. Type it into the site's change-password form yourself; "
    "the vault never copies it to the clipboard."
)


class _LoginWindow:
    """One window; `run()` blocks until Save, Cancel, close or timeout."""

    def __init__(self, request: LoginDialogRequest) -> None:
        self._request = request
        self._result = LoginDialogResult(OUTCOME_CANCELLED)
        self._root = tk.Tk()
        self._root.title(TITLE_ADD if request.mode == MODE_ADD else TITLE_PASSWORD)
        self._root.attributes("-topmost", True)
        self._root.resizable(False, False)
        self._root.protocol("WM_DELETE_WINDOW", self._cancel)
        self._root.bind("<Escape>", lambda _event: self._cancel())
        self._show = tk.BooleanVar(self._root, value=False)
        self._ack = tk.BooleanVar(self._root, value=False)
        self._build_facts()
        self._build_fields()
        self._build_buttons()
        self._center()
        self._root.after(request.timeout_s * 1000, self._time_out)

    def _label(self, text: str, **options: object) -> tk.Label:
        label = tk.Label(self._root, text=text, justify="left", wraplength=460, **options)
        label.pack(padx=PADDING_PX, pady=2, anchor="w")
        return label

    def _build_facts(self) -> None:
        """The read-only facts: who asked, name, id, sites, fill policy and any warning."""
        request = self._request
        self._label(VIA_WORDS.get(request.via, VIA_WORDS[""]))
        shown = sanitize_text
        self._label(f"Name: {shown(request.name, MAX_SHOWN_CHARS)}")
        self._label(f"Id: {shown(request.credential_id, MAX_SHOWN_CHARS)}")
        sites = "\n".join(shown(origin, MAX_SHOWN_CHARS) for origin in request.origins)
        self._label(f"Sites:\n{sites}")
        self._label("The vault fills this login only on these exact sites. Check them.")
        self._label(f"Fills: {FILLS_NEVER if request.is_never_confirm else FILLS_ASK}")
        if request.warning:
            self._label(
                f"WARNING: this looks like an excluded kind of account ({request.warning}). "
                "Those can reset or drain other accounts."
            )
            tk.Checkbutton(
                self._root, text="Store it anyway", variable=self._ack, command=self._sync_save
            ).pack(padx=PADDING_PX, anchor="w")

    def _entry(self, label: str, masked: bool) -> tk.Entry:
        self._label(label)
        entry = tk.Entry(self._root, show=MASK_CHARACTER if masked else "", width=ENTRY_WIDTH_CHARS)
        entry.pack(padx=PADDING_PX, pady=2)
        return entry

    def _build_fields(self) -> None:
        request = self._request
        if request.mode == MODE_ADD:
            username_label = "Username"
        else:
            now = sanitize_text(request.username_hint, MAX_SHOWN_CHARS)
            username_label = f"Username (leave blank to keep: {now})"
        self._username = self._entry(username_label, masked=False)
        self._password = self._entry("Password", masked=True)
        self._again = self._entry("Password again", masked=True)
        row = tk.Frame(self._root)
        row.pack(padx=PADDING_PX, anchor="w")
        tk.Checkbutton(
            row, text="Show password", variable=self._show, command=self._apply_show
        ).pack(side="left")
        tk.Button(row, text="Generate", command=self._generate).pack(side="left", padx=PADDING_PX)
        # Errors are plain words, so they never rely on a colour alone.
        self._note = self._label("")
        self._label(f"Closes itself after {request.timeout_s // 60} minutes.")

    def _build_buttons(self) -> None:
        row = tk.Frame(self._root)
        row.pack(pady=PADDING_PX)
        self._save = tk.Button(row, text="Save", width=10, command=self._submit)
        self._save.pack(side="left", padx=4)
        tk.Button(row, text="Cancel", width=10, command=self._cancel).pack(side="left", padx=4)
        self._sync_save()

    def _sync_save(self) -> None:
        """Save stays disabled until the excluded-account warning is acknowledged."""
        needs_ack = bool(self._request.warning) and not self._ack.get()
        self._save.config(state="disabled" if needs_ack else "normal")

    def _apply_show(self) -> None:
        mask = "" if self._show.get() else MASK_CHARACTER
        self._password.config(show=mask)
        self._again.config(show=mask)

    def _generate(self) -> None:
        password = generate_password()
        for entry in (self._password, self._again):
            entry.delete(0, tk.END)
            entry.insert(0, password)
        self._show.set(True)
        self._apply_show()
        self._note.config(text=GENERATED_NOTE)

    def _submit(self) -> None:
        error = entries_error(self._password.get(), self._again.get())
        if error is not None:
            self._note.config(text=error)
            self._password.delete(0, tk.END)
            self._again.delete(0, tk.END)
            self._password.focus_set()
            return
        username = self._username.get()
        # Password mode: a blank username means "keep the stored one".
        kept = self._request.mode != MODE_ADD and username == ""
        self._result = LoginDialogResult(
            OUTCOME_SAVED, None if kept else Secret(username), Secret(self._password.get())
        )
        self._root.destroy()

    def _cancel(self) -> None:
        self._root.destroy()

    def _time_out(self) -> None:
        self._result = LoginDialogResult(OUTCOME_TIMED_OUT)
        self._root.destroy()

    def _center(self) -> None:
        """Centre on the primary screen."""
        self._root.update_idletasks()
        left = (self._root.winfo_screenwidth() - self._root.winfo_reqwidth()) // 2
        top = (self._root.winfo_screenheight() - self._root.winfo_reqheight()) // 2
        self._root.geometry(f"+{max(left, 0)}+{max(top, 0)}")

    def run(self) -> LoginDialogResult:
        self._root.lift()
        self._root.focus_force()
        self._username.focus_set()
        self._root.mainloop()
        # Drop every Tk reference on the creating thread, or Tcl aborts the process
        # when one is freed later elsewhere ("async handler deleted by the wrong thread").
        self._root = self._username = self._password = self._again = None
        self._note = self._save = self._show = self._ack = None
        gc.collect()
        return self._result


def ask_login(request: LoginDialogRequest) -> LoginDialogResult:
    """Show the window and block until the owner answers.

    Args:
        request: The facts to show and the mode (add or change password).

    Returns:
        Saved (with `Secret` values), cancelled or timed out.
    """
    return _LoginWindow(request).run()
