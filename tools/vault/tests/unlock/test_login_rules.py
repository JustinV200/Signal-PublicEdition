"""Randomized rule test of the Linux unlock: unlock, log out, break the keyring, crash, repeat.

A fake `run` stands in for secret-tool and loginctl, scrypt is replaced by a
fast hash, and after every step the plan's rules are checked against a small
model:

1. A login opens only with the right passphrase, typed now or earlier in this login.
2. A KEK is cached only after it opened the data key.
3. The passphrase, KEK and DEK are never written to disk, argv or logs.
4. After logout or a keyring restart the passphrase is asked again.
5. A broken keyring or no session id only means "ask", never another error.
6. A crashed save leaves the old store whole.
"""

import asyncio
import base64
import hashlib
import logging
import os
import random
import subprocess

import pytest

from vault.crypto import DecryptionError, ScryptParams, hkdf_sha256, open_sealed
from vault.store import (
    DEFAULT_POLICY,
    CredentialMeta,
    create_vault_data,
    load_vault,
    open_credential,
    rotate_records,
    save_vault,
    seal_credential,
    unlocked_dek,
    vault_exists,
)
from vault.unlock import UnlockError, login_passphrase
from vault.unlock.login_cache import LoginKeyCache
from vault.unlock.login_passphrase import LOGIN_KEK_INFO, LoginPassphraseUnlocker
from vault.unlock.passphrase_dialog import MIN_PASSPHRASE_LENGTH

RIGHT = b"right horse battery staple"
WRONG = b"wrong horse battery staple"
SEEDS = range(100)
STEPS = 15
SSH_SESSION = "ssh-1"


def _fast_scrypt(passphrase, *, salt, params):
    """Stands in for scrypt so hundreds of unlocks take no time."""
    return bytearray(hashlib.sha256(salt + bytes(passphrase)).digest())


class FakeSystem:
    """secret-tool, a session collection in memory, and loginctl."""

    def __init__(self) -> None:
        self.items: dict[tuple[str, ...], bytes] = {}
        self.keyring = "ok"
        self.logins = 1
        self.session = "1"
        self.argvs: list[list[str]] = []
        # Every value ever stored, also one removed again a moment later.
        self.stored: list[bytes] = []

    def run(self, command, *, input=None, **_options):
        self.argvs.append(list(command))
        done = subprocess.CompletedProcess(command, 0, b"", b"")
        if command[0] == "loginctl":
            # Only the seat's active session changes at logout; an SSH login stays open.
            seat = command[1:4] == ["show-seat", "seat0", "-p"]
            done.stdout = f"{self.session if seat else SSH_SESSION}\n".encode()
            return done
        if self.keyring == "hung":
            raise subprocess.TimeoutExpired(command, 5)
        if self.keyring == "missing":
            raise FileNotFoundError(command[0])
        if self.keyring == "error":
            done.returncode = 1
            return done
        action = command[1]
        pairs = [part for part in command[2:] if not part.startswith("--")]
        if action == "store":
            assert "--collection=/org/freedesktop/secrets/collection/session" in command
            self.items[tuple(pairs)] = input
            self.stored.append(input)
        elif action == "clear":
            for key in [key for key in self.items if key[: len(pairs)] == tuple(pairs)]:
                del self.items[key]
        elif tuple(pairs) in self.items:
            done.stdout = self.items[tuple(pairs)]
        else:
            done.returncode = 1
        return done


class Model:
    """A vault, the fake system and what the rules say should happen next."""

    def __init__(self, folder, rng: random.Random) -> None:
        self.folder, self.path, self.rng = folder, folder / "store.json", rng
        self.system = FakeSystem()
        # What the owner types, one window after another; None is a cancel.
        self.typed: list[bytes | None] = [RIGHT, RIGHT, RIGHT]
        self.prompts = 0
        # Desktop logins in which the right passphrase has been typed.
        self.typed_in: set[str] = set()
        # None, or (session, "good" | "junk32" | "junkbad"): what the keyring holds.
        self.entry: tuple[str, str] | None = None
        self.records: dict[str, str] = {}
        self.deks: set[bytes] = set()
        self.junk: set[bytes] = set()

    def unlocker(self) -> LoginPassphraseUnlocker:
        return LoginPassphraseUnlocker(self._prompt, ScryptParams(), LoginKeyCache(self.system.run))

    async def _prompt(self, request):
        self.prompts += 1
        # A too-short entry, a stray Enter included, must not count as a try.
        assert request.min_length == MIN_PASSPHRASE_LENGTH
        typed = self.typed.pop(0)
        return None if typed is None else bytearray(typed)

    def reachable(self) -> bool:
        return self.system.keyring == "ok"

    async def create(self) -> None:
        data = await create_vault_data(self.unlocker())
        save_vault(self.path, data)
        self.typed_in.add(self.system.session)
        self.entry = (self.system.session, "good")
        challenge = data.header.challenge
        stretched = _fast_scrypt(RIGHT, salt=challenge, params=None)
        self.kek = bytes(hkdf_sha256(stretched, salt=challenge, info=LOGIN_KEK_INFO))

    def expect(self, typed: list[bytes | None], kind: str | None) -> tuple[int, type | None]:
        """What one unlock should do: how many windows, and the error if it fails."""
        if kind == "good":
            return 0, None
        for windows, answer in enumerate(typed, start=1):
            if answer == RIGHT:
                return windows, None
            if answer is None:
                return windows, UnlockError
        return len(typed), DecryptionError

    async def operate(self, operation, typed: list[bytes | None]) -> None:
        """Run a vault operation that unlocks once, checking prompts, outcome and the model."""
        self.typed = list(typed)
        session = self.system.session
        hit = self.reachable() and session and self.entry and self.entry[0] == session
        kind = self.entry[1] if hit else None
        windows, expected = self.expect(typed, kind)
        before, stored = self.prompts, len(self.system.stored)
        try:
            await operation()
            raised = None
        except (UnlockError, DecryptionError) as error:
            raised = type(error)
        assert self.prompts - before == windows, "prompted when it shouldn't, or didn't"
        assert raised is expected
        # A key from the cache is never saved again.
        assert windows or len(self.system.stored) == stored
        if kind == "junk32":
            self.entry = None
            assert raised is None or not set(self.system.items.values()) & self.junk
        if raised is None:
            if windows:
                self.typed_in.add(session)
            assert session in self.typed_in  # rule 1
            if windows and self.reachable() and session:
                self.entry = (session, "good")

    async def unlock(self) -> None:
        data = load_vault(self.path)
        async with unlocked_dek(data.header, self.unlocker()):
            pass

    async def add(self) -> None:
        data = load_vault(self.path)
        credential_id = f"login{len(self.records)}"
        password = f"pw-{self.rng.randrange(10**9)}"
        meta = CredentialMeta(
            credential_id, "Name", ("https://a.example.test",), "", DEFAULT_POLICY
        )
        async with unlocked_dek(data.header, self.unlocker()) as dek:
            record = seal_credential(dek, data.header, meta, "user", password)
        save_vault(self.path, data.with_record(record))
        self.records[credential_id] = password

    async def rekey(self) -> None:
        data = load_vault(self.path)
        save_vault(self.path, await rotate_records(data, data.records, self.unlocker()))

    async def crashed_add(self) -> None:
        """A save that dies at fsync or at the rename."""
        name = self.rng.choice(["fsync", "replace"])
        real, records = getattr(os, name), dict(self.records)
        before = self.path.read_bytes()

        def boom(*_args, **_kwargs):
            raise OSError("crash")

        setattr(os, name, boom)
        try:
            await self.add()
        except OSError:
            pass
        finally:
            setattr(os, name, real)
            self.records = records
        assert self.path.read_bytes() == before  # rule 6

    def check(self, logged: str) -> None:
        """The rules that must hold after every step."""
        good = base64.b64encode(self.kek)
        assert all(stored == good for stored in self.system.stored)  # rule 2
        assert all(held == good or held in self.junk for held in self.system.items.values())
        data = load_vault(self.path)
        dek = bytearray(open_sealed(self.kek, data.header.wrapped_dek, data.header.aad()))
        self.deks.add(bytes(dek))
        assert [r.meta.id for r in data.records] == list(self.records)
        for record in data.records:
            opened = open_credential(dek, data.header, record)
            assert opened.password.reveal() == self.records[record.meta.id]
        self._check_no_secrets(logged)

    def _check_no_secrets(self, logged: str) -> None:
        """Rule 3: raw, hex or base64, in no file, argv or log."""
        secrets = [RIGHT, WRONG, self.kek, *self.deks]
        forms = [f for s in secrets for f in (s, s.hex().encode(), base64.b64encode(s))]
        texts = [p.read_bytes() for p in self.folder.iterdir()]
        texts += [" ".join(argv).encode() for argv in self.system.argvs]
        texts.append(logged.encode())
        assert not any(form in text for form in forms for text in texts)

    async def step(self) -> str:
        """Take one random step; returns its name."""
        system, rng = self.system, self.rng
        name = rng.choice(
            ["unlock"] * 6
            + ["add", "add", "rekey", "crash", "logout", "login", "restart", "keyring", "junk"]
        )
        typed = [rng.choice([RIGHT, RIGHT, WRONG, WRONG, None]) for _ in range(3)]
        if name == "unlock":
            await self.operate(self.unlock, typed)
        elif name in ("add", "rekey"):
            await self.operate(self.add if name == "add" else self.rekey, typed)
        elif name == "crash":
            await self.operate(self.crashed_add, [RIGHT])
        elif name == "logout":
            system.session = ""
        elif name == "login":
            system.logins += 1
            system.session = str(system.logins)
        elif name == "restart":
            system.items.clear()
            self.entry = None
        elif name == "keyring":
            system.keyring = rng.choice(["ok", "ok", "hung", "missing", "error"])
        else:
            self._corrupt()
        return name

    def _corrupt(self) -> None:
        """The keyring returns junk: 32 valid-looking bytes, or nonsense."""
        kind = self.rng.choice(["junk32", "junkbad"])
        junk = base64.b64encode(self.rng.randbytes(32)) if kind == "junk32" else b"not base64!"
        for key in self.system.items:
            self.junk.add(junk)
            self.system.items[key] = junk
        if self.system.items and self.entry:
            self.entry = (self.entry[0], kind)


@pytest.mark.parametrize("seed", SEEDS)
def test_random_sequences_keep_the_login_rules(seed, tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(login_passphrase, "scrypt_key", _fast_scrypt)
    caplog.set_level(logging.DEBUG)
    model = Model(tmp_path, random.Random(seed))
    taken: list[str] = []

    async def run() -> None:
        await model.create()
        assert vault_exists(model.path)
        for _ in range(STEPS):
            taken.append(await model.step())
            model.check(caplog.text)

    try:
        asyncio.run(run())
    except AssertionError:
        print(f"failing seed {seed}, steps: {taken}")
        raise
