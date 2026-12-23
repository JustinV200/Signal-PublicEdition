"""Folders a marker says a program made: virtualenvs and tagged caches.

Used by `excludes.Excludes.left_in`, which keeps the answers.
"""

import os
from pathlib import Path

from signal_backup import proc

# A folder holding one of these is rebuilt too. The walk makes patterns of what `left_in` gives
# (restic's own flags for them would also empty a folder we were asked for by itself).
_VENV_MARKER = "pyvenv.cfg"
_CACHE_MARKER = "CACHEDIR.TAG"
_CACHE_SIGNATURE = b"Signature: 8a477f597d28d172789f06886806bc55"
# What a virtualenv makes. Anything else beside its marker is somebody's own.
_VENV_FOLDERS = frozenset(
    map(
        os.path.normcase,
        ("bin", "Scripts", "Lib", "lib", "lib64", "Include", "include", "share"),
    )
)
_VENV_FILES = frozenset(map(os.path.normcase, (_VENV_MARKER, ".gitignore", _CACHE_MARKER, ".lock")))
# Where among those pip installs.
_VENV_LIBRARIES = frozenset(map(os.path.normcase, ("Lib", "lib", "lib64")))
_GIT_TIMEOUT_S = 600.0


def rebuilt_in(folder: Path) -> tuple[Path, ...]:
    """What a marker in `folder` leaves out; `Excludes.left_in` keeps the answers.

    Raises:
        OSError: The folder can't be looked into.
    """
    is_venv = (folder / _VENV_MARKER).is_file()
    if not is_venv and not _is_tagged(folder):
        return ()
    names = {os.path.normcase(name): name for name in os.listdir(folder)}
    tracked = _tracked_in(folder)
    if tracked is None:
        return ()
    if not is_venv:
        return () if ".git" in names or tracked else (folder,)
    if not tracked and names.keys() <= _VENV_FOLDERS | _VENV_FILES:
        return (folder,)
    libraries = (names.keys() & _VENV_LIBRARIES) - tracked
    return tuple(path for key in sorted(libraries) for path in _site_packages(folder / names[key]))


def _site_packages(library: Path) -> list[Path]:
    """What pip installed in a virtualenv's lib folder: all that's surely the virtualenv's."""
    if library.is_symlink():
        return []  # lib64 on Linux; the link itself is saved as a link
    found = [library / "site-packages", *sorted(library.glob("python*/site-packages"))]
    return [path for path in found if path.is_dir()]


def _tracked_in(folder: Path) -> set[str] | None:
    """The entries of `folder` (normcased) holding files git tracks; none outside a repo, and
    None if git can't say (another owner's repo, a broken one).
    """
    command = ["git", "-C", str(folder), "ls-files", "-z"]
    env = {"GIT_OPTIONAL_LOCKS": "0", "LC_ALL": "C"}  # the message below is matched
    done = proc.run_program(command, env=env, timeout_s=_GIT_TIMEOUT_S)
    if done.code != 0:
        # git passes over an empty .git and says there's no repo, so that one is looked for.
        outside = "not a git repository (or any" in done.err
        return set() if outside and not os.path.lexists(folder / ".git") else None
    return {os.path.normcase(name.split("/", 1)[0]) for name in done.out.split("\0") if name}


def _is_tagged(folder: Path) -> bool:
    try:
        with (folder / _CACHE_MARKER).open("rb") as file:
            return file.read(len(_CACHE_SIGNATURE)) == _CACHE_SIGNATURE
    except OSError:
        return False  # no tag, or one restic can't read either
