# signal_confirm (packages/confirm)

The owner's Allow/Deny dialog, shared by the vault, browser, sessions and whiteboard tools, and a choose dialog for an agent's question (the sessions tool). Each tool wraps them in its own `Confirmer`/`Approver` adapter.

## Public API (`from signal_confirm import ...`)

- `confirm(title, message, *, timeout_s=120, arm_delay_s=1.5) -> bool` blocks until the owner answers. It is safe to call from any thread.
- `async confirm_async(...)` takes the same arguments and awaits the child process (`asyncio.create_subprocess_exec`), so it never blocks the event loop. Cancelling it closes the dialog.
- Both return True only for a click on Allow. Deny, Escape, closing the window, the timeout, bad arguments, and a child that can't start, crashes or hangs all return False and log why. Neither ever raises.
- `async choose_async(title, question, options, *, recommended=None, allow_other=True, timeout_s=900, arm_delay_s=1.5) -> str | None` asks one question: one button per option (the recommended one labelled "(Recommended)" in text), an Other field when `allow_other`, and Skip. It returns the chosen option exactly as passed in, the typed Other text (sanitized to one line of at most 500 chars), or None when skipped. Skip, Escape, closing the window, the timeout, bad arguments (no options, more than 10, or a `recommended` that isn't listed) and any child failure all return None and log why. It never raises; cancelling it closes the dialog. Only the parent's check of the child's answer decides what comes back: an index outside the options, or Other text when it isn't allowed, is skipped. A multi-select question takes one pick or a typed list.
- `sanitize_text(text, max_chars)` flattens untrusted text to one safe line. `sanitize_message(message, max_chars)` does the same line by line, keeping line breaks, as the dialog shows its body. `elide(text, max_chars)` keeps the head and tail around " … ".

`message` lines are separated by `"\n"`, and the caller's line breaks are kept. Within each line, the dialog turns every Unicode C* character (controls, bidi overrides) and Z* character (U+2028 and other separators) into a space and collapses runs of spaces. Runs of blank lines collapse too, and over-long text keeps its head and tail. A `"\n"` inside untrusted text is still a line break, though, so callers that put untrusted text after a label (such as `Origin: ...`) pass it through `sanitize_text` first.

## How it works

The dialog runs in a short-lived child process: `sys.executable -I -m signal_confirm`. It gets the request as JSON on stdin and prints `allow` or `deny`. Only exit code 0 with exactly `allow` counts as yes. Running in a child keeps tkinter off the caller's threads and event loop. The choose dialog runs the same way (`-m signal_confirm.choose_dialog`), reads a `ChooseRequest` and prints `{"option": <index>}`, `{"other": <text>}` or `{}` (skipped). If the child hangs past `timeout_s` plus a 15 s start-up grace, the parent kills it and denies.

## Why it looks like this (security)

A topmost native MessageBox that pops up while the owner is typing can be approved by a stray keystroke: "Y", or Enter when Yes has focus. This dialog closes that gap.

- Deny has the focus and is the default button.
- Allow is disabled for `arm_delay_s` after the window appears, so a click aimed at another window can't land on it. The click handler checks the clock as well as the button state.
- Allow has no keyboard shortcut and is not in the Tab order. Return and Space press only the focused button, which is always Deny, so no key sequence (Tab then Space included) can approve. Approving takes a deliberate mouse click.
- Escape, the close button, the timeout and any error inside the dialog all deny.
- The choose dialog is hardened the same way: Skip has the focus and is the default button, every answer button (the options and "Send my answer") is disabled for the arm delay, works only on a click once armed (the clock is checked too), has no shortcut and is out of the Tab order. Every shown text is sanitized, and Escape, closing it, the timeout and any error skip.

**Same-user limit.** The dialog stops stray input, and no MCP tool can answer it. It does not stop a determined local process. Any process running as the owner's Windows user can find the window and click Allow (UI Automation, `SendInput`), or tamper with the calling tool's process directly. The model's shell runs as that user, so this is a human gate, not a sandbox. The threat model is in `refdocs/research/password-vault.md`.

## Files

- `launcher.py`: `confirm`, `confirm_async`, child start, deadline and answer parsing (`run_child_output_async` is shared with the choose dialog).
- `choose_launcher.py`: `choose_async` and `read_choice`, the parent side of the choose dialog.
- `choose_dialog.py`: the choose window and its child entry point. Only the child imports it.
- `protocol.py`: `DialogRequest` and `ChooseRequest` (validated JSON), the `allow`/`deny` tokens and the choose answer keys.
- `__main__.py`: the child entry point.
- `dialog.py`: the tkinter window. Only the child imports it.
- `arming.py`: the pure "is Allow armed yet?" check.
- `display.py`: the child's environment. On Linux, a daemon started before the desktop has no display, so it is read from the user's systemd.
- `sanitize.py`: `sanitize_text`, `sanitize_message`, `elide`.

## Depends on

The standard library only (tkinter, subprocess, asyncio). Tools add it with `uv add --editable ../../packages/confirm`.

## Tests

```
uv run pytest                # no window
uv run pytest -m desktop     # also shows real dialogs that deny or skip themselves after 1 s
```
