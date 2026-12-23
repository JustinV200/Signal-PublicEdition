"""The Linux unlocker's edges: a copied Windows vault, and a passphrase child that misbehaves."""

import asyncio
import io
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from vault.cli.main import EXIT_USER_ERROR, main
from vault.crypto import ScryptParams
from vault.unlock import PROVIDER_HELLO, UnlockError, factory, passphrase_child, unlocker_for
from vault.unlock.login_passphrase import LoginPassphraseUnlocker
from vault.unlock.passphrase_child import EXIT_CANCELLED, ask_in_child
from vault.unlock.passphrase_dialog import PassphraseRequest

CHALLENGE = b"c" * 32
WINDOWS_PARAMS = {"scrypt": {"n": 2**14, "r": 8, "p": 1}, "dpapi_blob": "AAAA"}


class _NoCache:
    """A cache that must not be consulted."""

    def get(self, challenge):
        raise AssertionError("no lookup expected")


def _python(code: str) -> tuple[str, ...]:
    return (sys.executable, "-c", code)


@pytest.mark.asyncio
async def test_a_windows_made_vault_is_refused_without_a_prompt(monkeypatch):
    async def prompt(_request):
        raise AssertionError("no prompt expected")

    with pytest.raises(UnlockError, match="made on Windows"):
        await LoginPassphraseUnlocker(prompt, cache=_NoCache()).derive_kek(
            CHALLENGE, WINDOWS_PARAMS
        )
    monkeypatch.setattr(factory, "sys", SimpleNamespace(platform="linux"))
    with pytest.raises(UnlockError, match="needs Windows"):
        unlocker_for(PROVIDER_HELLO)


@pytest.mark.parametrize(
    "command",
    [
        _python("import time; time.sleep(60)"),  # a stuck display
        _python("raise RuntimeError('no display')"),  # exits 1, which is not "cancelled"
        ("/no/such/program",),
    ],
    ids=["hangs", "crashes", "missing"],
)
@pytest.mark.asyncio
async def test_a_child_that_hangs_or_fails_is_an_unlock_error(command):
    request = PassphraseRequest("m", timeout_s=0)

    with pytest.raises(UnlockError, match="could not show"):
        await ask_in_child(request, command=command, grace_s=3)


@pytest.mark.asyncio
async def test_child_answers_and_cancel_are_told_apart():
    request = PassphraseRequest("m")
    echo = "import sys,json; sys.stdout.write(json.loads(sys.stdin.read())['message'])"

    assert await ask_in_child(request, command=_python(echo)) == bytearray(b"m")
    cancelled = _python(f"raise SystemExit({EXIT_CANCELLED})")
    assert await ask_in_child(request, command=cancelled) is None


@pytest.mark.asyncio
async def test_a_cancelled_fill_leaves_no_child(monkeypatch):
    started = []
    spawn = asyncio.create_subprocess_exec

    async def recording(*args, **kwargs):
        started.append(await spawn(*args, **kwargs))
        return started[-1]

    monkeypatch.setattr(asyncio, "create_subprocess_exec", recording)
    task = asyncio.create_task(
        ask_in_child(PassphraseRequest("m"), command=_python("import time; time.sleep(60)"))
    )
    while not started:
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert started[0].returncode is not None


@pytest.mark.parametrize(
    ("answer", "code", "written"), [(bytearray(b"pw"), 0, b"pw"), (None, EXIT_CANCELLED, b"")]
)
def test_the_child_speaks_the_exit_protocol(monkeypatch, answer, code, written):
    out = io.BytesIO()
    request = b'{"message": "m", "confirm": false, "timeout_s": 5, "parent_pid": 1}'
    streams = SimpleNamespace(
        stdin=SimpleNamespace(buffer=io.BytesIO(request)), stdout=SimpleNamespace(buffer=out)
    )
    monkeypatch.setattr(passphrase_child, "sys", streams)
    monkeypatch.setattr(passphrase_child, "_end_with_parent", lambda _pid: True)
    monkeypatch.setattr(passphrase_child, "ask_passphrase", lambda _request: answer)

    assert passphrase_child.main() == code
    assert out.getvalue() == written


class _EmptyCache:
    """A cache with nothing in it."""

    def get(self, challenge):
        return None


@pytest.mark.asyncio
async def test_retries_stay_inside_one_time_limit():
    now, shown = [0.0], []

    async def slow_prompt(request):
        shown.append(request.timeout_s)
        now[0] += 130
        return bytearray(b"wrong passphrase here")

    unlocker = LoginPassphraseUnlocker(slow_prompt, cache=_EmptyCache(), clock=lambda: now[0])
    params = {"scrypt": ScryptParams(n=2**14).to_json()}

    assert await unlocker.derive_kek(CHALLENGE, params)
    assert await unlocker.derive_again(CHALLENGE, params)
    assert await unlocker.derive_again(CHALLENGE, params) is None
    assert shown == [120, 110]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX core limit")
def test_both_vault_programs_turn_core_dumps_off(monkeypatch):
    import resource

    limits = []
    monkeypatch.setattr(resource, "setrlimit", lambda *args: limits.append(args))
    request = b'{"message": "m", "parent_pid": 1}'
    streams = SimpleNamespace(stdin=SimpleNamespace(buffer=io.BytesIO(request)))
    monkeypatch.setattr(passphrase_child, "sys", streams)
    monkeypatch.setattr(passphrase_child, "_end_with_parent", lambda _pid: True)
    monkeypatch.setattr(passphrase_child, "ask_passphrase", lambda _request: None)

    assert passphrase_child.main() == EXIT_CANCELLED
    assert main(["--password"]) == EXIT_USER_ERROR

    assert limits == [(resource.RLIMIT_CORE, (0, 0))] * 2


@pytest.mark.skipif(sys.platform != "linux", reason="the kernel's parent-death signal")
def test_a_killed_vault_takes_its_passphrase_window_with_it(tmp_path):
    pid_file = tmp_path / "child.pid"
    # The real child, its window replaced by a wait that reports the pid.
    child = (
        "import os, pathlib, sys, time\n"
        "from vault.unlock import passphrase_child\n"
        "def window(_request):\n"
        f"    pathlib.Path({str(pid_file)!r}).write_text(str(os.getpid()))\n"
        "    time.sleep(60)\n"
        "passphrase_child.ask_passphrase = window\n"
        "sys.exit(passphrase_child.main())\n"
    )
    parent = (
        "import asyncio, sys\n"
        "from vault.unlock.passphrase_child import ask_in_child\n"
        "from vault.unlock.passphrase_dialog import PassphraseRequest\n"
        f"command = (sys.executable, '-c', {child!r})\n"
        "asyncio.run(ask_in_child(PassphraseRequest('m'), command=command))\n"
    )
    vault = subprocess.Popen([sys.executable, "-c", parent])
    try:
        assert _wait_for(lambda: pid_file.exists() and pid_file.read_text())
    finally:
        vault.kill()
        vault.wait()
    child_pid = int(pid_file.read_text())

    assert _wait_for(lambda: not _is_running(child_pid))


def _wait_for(condition, seconds: float = 10) -> bool:
    """Poll `condition` until it holds or the time is up."""
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.05)
    return True


def _is_running(pid: int) -> bool:
    """True unless the process is gone or only waiting to be reaped."""
    try:
        status = Path(f"/proc/{pid}/stat").read_text()
    except FileNotFoundError:
        return False
    return status.rsplit(")", 1)[1].split()[0] != "Z"
