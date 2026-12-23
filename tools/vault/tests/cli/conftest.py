"""CLI fixtures: a CliContext with a fake terminal, scripted prompts and captured output."""

import asyncio
import io
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from vault.audit import AuditLog
from vault.cli import terminal
from vault.cli.context import CliContext
from vault.dialogs.requests import LoginDialogRequest, LoginDialogResult
from vault.store import load_vault, open_credential, unlocked_dek
from vault.unlock.hello import HelloUnlocker


class FakeTty(io.StringIO):
    """A stdin that claims to be an interactive terminal."""

    def isatty(self) -> bool:
        return True


@dataclass
class CliHarness:
    """Builds a CliContext and records what the command printed and asked."""

    store_path: Path
    audit_path: Path
    signer: object
    secrets: list[str] = field(default_factory=list)
    answers: list[str] = field(default_factory=list)
    output: list[str] = field(default_factory=list)
    secret_prompts: list[str] = field(default_factory=list)
    # Fakes for `vault dialog`: nothing real is ever shown.
    login_results: list[LoginDialogResult] = field(default_factory=list)
    login_requests: list[LoginDialogRequest] = field(default_factory=list)
    before_login: Callable[[], None] | None = None
    # Runs while the Allow dialog is "open" (in a loop thread), to change the store meanwhile.
    before_ask: Callable[[], None] | None = None
    owner_answers: list[bool] = field(default_factory=list)
    owner_asks: list[tuple[str, str]] = field(default_factory=list)

    @property
    def lock_path(self) -> Path:
        return self.store_path.parent / "dialog.lock"

    def _ask_login(self, request: LoginDialogRequest) -> LoginDialogResult:
        if not self.login_results:
            raise AssertionError("no login window expected")
        self.login_requests.append(request)
        if self.before_login is not None:
            self.before_login()
        return self.login_results.pop(0)

    def open_login(self, credential_id: str) -> tuple[str, str]:
        """Decrypt one login with the fake Hello signer (test-only): (username, password)."""

        async def read() -> tuple[str, str]:
            data = load_vault(self.store_path)
            record = data.find(credential_id)
            async with unlocked_dek(data.header, HelloUnlocker(self.signer)) as dek:
                secrets = open_credential(dek, data.header, record)
            return secrets.username.reveal(), secrets.password.reveal()

        return asyncio.run(read())

    async def _ask_owner(self, title: str, message: str, *, timeout_s: float) -> bool:
        if not self.owner_answers:
            raise AssertionError("no Allow dialog expected")
        self.owner_asks.append((title, message))
        if self.before_ask is not None:
            self.before_ask()
        return self.owner_answers.pop(0)

    def context(self, stdin: io.StringIO | None = None) -> CliContext:
        def read_secret(prompt: str) -> str:
            self.secret_prompts.append(prompt)
            return self.secrets.pop(0)

        return CliContext(
            store_path=self.store_path,
            audit=AuditLog(self.audit_path),
            unlocker_for=lambda _provider: HelloUnlocker(self.signer),
            stdin=stdin if stdin is not None else FakeTty(),
            read_secret=read_secret,
            ask_line=lambda _prompt: self.answers.pop(0),
            out=self.output.append,
            lock_path=self.lock_path,
            ask_login=self._ask_login,
            ask_owner=self._ask_owner,
        )


@pytest.fixture
def cli(tmp_path: Path, make_store, monkeypatch) -> CliHarness:
    """A harness over a vault holding one credential, unlocked by a fake Hello signer.

    FakeTty has no OS handle, so the Windows console check is replaced by
    "is it a FakeTty"; tests/cli/test_terminal.py covers the real check.
    """
    monkeypatch.setattr(terminal, "has_console_mode", lambda stream: isinstance(stream, FakeTty))
    store_path = tmp_path / "store.json"
    signer = make_store(store_path)
    return CliHarness(store_path, tmp_path / "audit.jsonl", signer)
