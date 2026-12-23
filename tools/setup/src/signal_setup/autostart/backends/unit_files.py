"""Renders and writes systemd user unit files (.service, .timer, signal.target).

A UnitSpec says what to run and when; render_* turn it into unit text and write_units
puts the files under ~/.config/systemd/user/. Every unit is `PartOf=signal.target` and
`WantedBy=signal.target`, so stopping the target stops all of Signal, and the target is
itself wanted by default.target (starts at login, or at boot with lingering).
"""

import posixpath
from dataclasses import dataclass
from pathlib import Path

TARGET = "signal.target"
DEFAULT_UNIT_DIR = Path.home() / ".config" / "systemd" / "user"
INSTANCE_WORD = "%i"  # a template unit's instance (the console's port)
RESTART_DELAY_S = 60  # as the Windows logon tasks: retry once a minute
# The folders a user unit can count on having on its PATH.
STANDARD_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
# Where Claude Code's installer (and uv's) puts programs; systemd expands %h to the home.
USER_BIN_UNDER_HOME = ".local/bin"
USER_BIN = "%h/" + USER_BIN_UNDER_HOME
# A daemon stopped with SIGTERM under `uv run` exits 128 + 15; that is a normal stop.
SIGTERM_EXIT = 143


@dataclass(frozen=True)
class UnitSpec:
    """One Signal job: `name` (no suffix) running `argv`, with a trigger.

    A daemon (no interval or calendar) is a service that restarts on failure. With
    `interval` (OnUnitActiveSec, e.g. "10min") or `calendar` (OnCalendar, e.g.
    "*-*-* 09,14,20:00") it is a oneshot service run by a timer.

    `argv[0]` must be an absolute path: a user unit's PATH lacks ~/.local/bin, where uv
    lives. Text fields may not hold control characters (a newline would inject directives).
    """

    name: str
    description: str
    argv: tuple[str, ...]
    working_dir: str = ""
    interval: str = ""
    calendar: str = ""

    def __post_init__(self) -> None:
        """Raise ValueError for a control character, a trailing backslash (a systemd line
        continuation), a name that isn't one file name, or a relative argv[0]."""
        texts = (self.name, self.description, self.working_dir, self.interval, self.calendar)
        _reject_control(*texts, *self.argv)
        if any(t.endswith("\\") for t in texts):
            raise ValueError("a setting may not end in a backslash")
        if not self.name or "/" in self.name:
            raise ValueError(f"bad unit name {self.name!r}")
        # "/" also rules out the @ - + ! : prefixes systemd reads as ExecStart modifiers.
        if not self.argv or not self.argv[0].startswith("/"):
            raise ValueError("argv[0] must be an absolute path")

    @property
    def has_timer(self) -> bool:
        """True when a .timer starts the service."""
        return bool(self.interval or self.calendar)


def _reject_control(*texts: str) -> None:
    """Raise ValueError if any text holds a control character (\\n, \\r, NUL...)."""
    for text in texts:
        if any(ord(c) < 32 or ord(c) == 127 for c in text):
            raise ValueError(f"control character in {text!r}")


def _exec_arg(arg: str) -> str:
    """One ExecStart word: `%` and `$` doubled (systemd expands them), quoted if needed.

    The word `%i` alone is kept: it is a template unit's instance name (signal-console@.service).
    """
    if arg == INSTANCE_WORD:
        return arg
    arg = arg.replace("%", "%%").replace("$", "$$")
    # A bare ";" would end the command, so it is quoted too.
    if not arg or arg == ";" or any(c in arg for c in " \t\"'\\"):
        return '"' + arg.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return arg


def _percent(text: str) -> str:
    """`text` with `%` doubled: systemd expands specifiers in these settings too."""
    return text.replace("%", "%%")


def _install(wants: str = TARGET) -> str:
    """The [Install] section: wanted by `wants`."""
    return f"\n[Install]\nWantedBy={wants}\n"


def _path_line(program: str) -> str:
    """The Environment= PATH line: `program`'s folder (when it isn't standard), ~/.local/bin,
    then the standard folders. A daemon runs `uv` and `claude` by name, and their installers
    put them in ~/.local/bin, which a user unit's PATH lacks. The installing shell's PATH
    isn't copied: `uv run` puts setup's own venv first in it."""
    folder = posixpath.dirname(program)
    listed = (*STANDARD_PATH.split(":"), (Path.home() / USER_BIN_UNDER_HOME).as_posix())
    own = [] if folder in listed else [_percent(folder)]
    value = "PATH=" + ":".join([*own, USER_BIN, STANDARD_PATH])
    return 'Environment="' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_service(spec: UnitSpec) -> str:
    """The .service text for `spec`."""
    lines = [
        "[Unit]",
        f"Description={_percent(spec.description)}",
        f"PartOf={TARGET}",
        "",
        "[Service]",
        f"Type={'oneshot' if spec.has_timer else 'simple'}",
        "ExecStart=" + " ".join(_exec_arg(a) for a in spec.argv),
    ]
    lines.append(_path_line(spec.argv[0]))
    if spec.working_dir:
        lines.append(f"WorkingDirectory={_percent(spec.working_dir)}")
    if not spec.has_timer:
        lines += ["Restart=on-failure", f"RestartSec={RESTART_DELAY_S}"]
        lines.append(f"SuccessExitStatus={SIGTERM_EXIT}")
    # A timer's service has no [Install]: the timer is what gets enabled.
    return "\n".join(lines) + "\n" + ("" if spec.has_timer else _install())


def render_timer(spec: UnitSpec) -> str:
    """The .timer text for `spec`. An interval timer first fires a minute after the
    user manager starts, then each interval after the last run; a calendar one is persistent
    so a run missed while the PC was off happens on the next start."""
    when = (
        [f"OnUnitActiveSec={spec.interval}", "OnStartupSec=1min"]
        if spec.interval
        else [f"OnCalendar={spec.calendar}", "Persistent=true"]
    )
    lines = ["[Unit]", f"Description={_percent(spec.description)} (timer)", f"PartOf={TARGET}", ""]
    return "\n".join([*lines, "[Timer]", *when]) + "\n" + _install()


def render_target() -> str:
    """The signal.target text."""
    return "[Unit]\nDescription=Signal\n" + _install("default.target")


def write_units(spec: UnitSpec, unit_dir: Path = DEFAULT_UNIT_DIR) -> list[Path]:
    """Write signal.target, `spec`'s .service and its .timer (if any) into `unit_dir`.

    Returns the paths written. Raises OSError when the folder can't be written.
    """
    unit_dir.mkdir(parents=True, exist_ok=True)
    files = {TARGET: render_target(), f"{spec.name}.service": render_service(spec)}
    if spec.has_timer:
        files[f"{spec.name}.timer"] = render_timer(spec)
    paths = []
    for file_name, text in files.items():
        path = unit_dir / file_name
        path.write_text(text, encoding="utf-8")
        paths.append(path)
    return paths


_DESKTOP_ESCAPES = {'"': '\\"', "`": "\\`", "$": "\\$", "\\": "\\" * 4}


def _desktop_exec_arg(arg: str) -> str:
    """One Exec= word per the Desktop Entry spec: quoted if it has a reserved character,
    with `"`, backtick and `$` backslash-escaped, a backslash written as four (the spec
    unescapes the string first, then the quoting), and `%` doubled (field codes)."""
    arg = arg.replace("%", "%%")
    if not arg or any(c in arg for c in " \t\n\"'\\><~|&;$*?#()`"):
        escaped = "".join(_DESKTOP_ESCAPES.get(c, c) for c in arg)
        return '"' + escaped + '"'
    return arg


def render_desktop(
    name: str, argv: tuple[str, ...], comment: str = "", working_dir: str = ""
) -> str:
    """A .desktop launcher text: app `name` running `argv` (argv[0] absolute), started in
    `working_dir` (Path=; a menu launches from $HOME, so a relative --project needs it).

    Raises:
        ValueError: a control character in any argument.
    """
    _reject_control(name, comment, working_dir, *argv)
    lines = ["[Desktop Entry]", "Type=Application", f"Name={name}"]
    if comment:
        lines.append(f"Comment={comment}")
    lines.append("Exec=" + " ".join(_desktop_exec_arg(a) for a in argv))
    if working_dir:
        lines.append(f"Path={working_dir}")
    lines.append("Terminal=false")
    return "\n".join(lines) + "\n"
