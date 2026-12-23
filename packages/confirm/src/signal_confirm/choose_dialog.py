"""The choose window (tkinter) and its child entry: `python -I -m signal_confirm.choose_dialog`.

Started by choose_launcher.py. Reads one ChooseRequest as JSON on stdin, shows
the question with one button per option (the recommended one labelled
"(Recommended)" in text) and, when allowed, an Other field, then prints the
answer as JSON (see protocol.py). Any error prints a traceback to stderr and
exits non-zero, which the parent treats as skipped.

Hardened like the Allow/Deny dialog (dialog.py):
- Skip has the focus and is the default button, so Return or Space only skips.
- Every answer button starts disabled, works only once the window has been shown
  for the arm delay (the clock is checked too), has no shortcut and is out of the
  Tab order. Only a deliberate click answers.
- Every shown text is sanitized; Escape, closing the window, the timeout and any
  error inside a Tk callback all skip.
"""

import json
import sys
import time
import tkinter as tk
import traceback
from tkinter import ttk

from signal_confirm.arming import is_armed
from signal_confirm.dialog import (
    MAX_MESSAGE_CHARS,
    MAX_TEXT_LINES,
    MAX_TITLE_CHARS,
    MS_PER_SECOND,
    PADDING_PX,
    TEXT_WIDTH_CHARS,
    estimate_lines,
)
from signal_confirm.protocol import MAX_OTHER_CHARS, OPTION_KEY, OTHER_KEY, ChooseRequest
from signal_confirm.sanitize import sanitize_message, sanitize_text

ERROR_EXIT_CODE = 2
MAX_OPTION_CHARS = 120
RECOMMENDED_LABEL = " (Recommended)"

# What the window answers: {} (skipped), {"option": index} or {"other": text}.
Answer = dict[str, int | str]


def main() -> int:
    """Run one choose dialog.

    Returns:
        0 with the answer on stdout, or ERROR_EXIT_CODE on any error.
    """
    try:
        request = ChooseRequest.from_json(sys.stdin.buffer.read())
        answer = ChooseDialog(request).run()
    except Exception:
        traceback.print_exc()
        return ERROR_EXIT_CODE
    print(json.dumps(answer))
    return 0


class ChooseDialog:
    """One topmost, centred question window."""

    def __init__(self, request: ChooseRequest) -> None:
        """Build the window (not shown until run()).

        Raises:
            tk.TclError: If Tk can't start (e.g. no desktop session).
        """
        self._request = request
        self._answer: Answer | None = None
        self._shown_at_s: float | None = None
        self._armed_buttons: list[ttk.Button] = []
        self._other = tk.StringVar()
        self._root = tk.Tk()
        self._root.report_callback_exception = self._fail_closed
        self._build_window()

    def run(self) -> Answer:
        """Show the window and wait for an answer or the timeout; {} means skipped."""
        self._root.after(int(self._request.timeout_s * MS_PER_SECOND), self._finish, {})
        self._root.mainloop()
        self._root.destroy()
        return self._answer or {}

    def _build_window(self) -> None:
        """Lay out the question, the options, the Other field and Skip, and wire the keys."""
        root = self._root
        root.title(sanitize_text(self._request.title, MAX_TITLE_CHARS))
        root.attributes("-topmost", True)
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", lambda: self._finish({}))
        frame = ttk.Frame(root, padding=PADDING_PX)
        frame.pack(fill="both", expand=True)
        self._build_question(frame)
        for index, option in enumerate(self._request.options):
            self._add_answer_button(frame, self._option_text(option), {OPTION_KEY: index})
        if self._request.allow_other:
            self._build_other(frame)
        self._skip = ttk.Button(
            frame, text="Skip", default="active", command=lambda: self._finish({})
        )
        self._skip.pack(anchor="e", pady=(PADDING_PX, 0))
        root.bind("<Escape>", lambda _event: self._finish({}))
        root.bind("<Return>", self._press_focused_button)
        root.bind("<Map>", self._on_map)
        root.eval("tk::PlaceWindow . center")

    def _build_question(self, parent: ttk.Frame) -> None:
        """Add the sanitized question as read-only text."""
        question = sanitize_message(self._request.question, MAX_MESSAGE_CHARS)
        text = tk.Text(
            parent,
            width=TEXT_WIDTH_CHARS,
            height=min(MAX_TEXT_LINES, estimate_lines(question)),
            wrap="word",
            relief="flat",
            font="TkDefaultFont",
            takefocus=False,
        )
        text.insert("1.0", question)
        text.configure(state="disabled")
        text.pack(fill="both", expand=True, pady=(0, PADDING_PX))

    def _build_other(self, parent: ttk.Frame) -> None:
        """Add the Other field and its click-only send button."""
        row = ttk.Frame(parent, padding=(0, PADDING_PX, 0, 0))
        row.pack(fill="x")
        ttk.Label(row, text="Other:").pack(side="left")
        ttk.Entry(row, textvariable=self._other).pack(
            side="left", fill="x", expand=True, padx=PADDING_PX
        )
        self._add_answer_button(row, "Send my answer", None, side="right")

    def _add_answer_button(
        self, parent: ttk.Frame, text: str, answer: Answer | None, side: str = "top"
    ) -> None:
        """Add a disabled, click-only answer button (answer None: send the Other text)."""
        button = ttk.Button(
            parent, text=text, state="disabled", takefocus=False,
            command=lambda: self._on_answer(answer),
        )  # fmt: skip
        button.pack(side=side, fill="x" if side == "top" else "none", pady=2)
        self._armed_buttons.append(button)

    def _option_text(self, option: str) -> str:
        """An option's sanitized label, with the recommended one marked in text."""
        label = sanitize_text(option, MAX_OPTION_CHARS)
        return label + RECOMMENDED_LABEL if option == self._request.recommended else label

    def _on_map(self, event: tk.Event) -> None:
        """When the window itself first appears: focus Skip and start the arm delay."""
        if event.widget is not self._root or self._shown_at_s is not None:
            return
        self._shown_at_s = time.monotonic()
        self._skip.focus_set()
        self._root.after(int(self._request.arm_delay_s * MS_PER_SECOND), self._arm)

    def _arm(self) -> None:
        """Let the answer buttons be clicked once the arm delay has passed."""
        for button in self._armed_buttons:
            button.state(["!disabled"])

    def _on_answer(self, answer: Answer | None) -> None:
        """Answer, but only if armed; a blank Other text does nothing."""
        if not is_armed(self._shown_at_s, time.monotonic(), self._request.arm_delay_s):
            return
        if answer is None:
            typed = sanitize_text(self._other.get(), MAX_OTHER_CHARS)
            if not typed:
                return
            answer = {OTHER_KEY: typed}
        self._finish(answer)

    def _press_focused_button(self, event: tk.Event) -> None:
        """Return key: press the focused button (only Skip can have the focus)."""
        if isinstance(event.widget, ttk.Button):
            event.widget.invoke()

    def _finish(self, answer: Answer) -> None:
        """Record the first answer and leave the event loop."""
        if self._answer is None:
            self._answer = answer
        self._root.quit()

    def _fail_closed(self, *exc_info: object) -> None:
        """Tk callback error: print it for the parent's log and skip."""
        traceback.print_exception(*exc_info)
        self._answer = {}
        self._root.quit()


if __name__ == "__main__":
    sys.exit(main())
