"""Two PCs for the command tests: real git checkouts and files, the real link over a stand-in
net, and every other program (tasks, rooms, vault, backup, setup) answered by a fake.
"""

import json
import sys
import threading
from dataclasses import asdict
from pathlib import Path

from support.disk_pcs import Pc, put, two_pcs
from support.fake_machine import FakePc, Task
from support.stand_in_net import BETA, LOGIN, StandInNet

from signal_fleet.cli.context import Context
from signal_fleet.link import Me, PeerPc
from signal_fleet.proc import Done

WINDOWS = sys.platform == "win32"
# Made-up secrets: none of them may turn up in a log, an argument, a message or a state file.
SEED = "made-up-seed-1f9a"
RECOVERY = "made-up-recovery-code-77"
PASSWORD = "made-up-password-Zx!"
ENV_SECRET = "made-up-env-value-31337"
TOKEN = "made-up-oauth-token-abc"
SECRETS = (SEED, RECOVERY, PASSWORD, ENV_SECRET, TOKEN)
TOOLS = ("setup", "sessions", "rooms", "backup", "vault", "jobhunt")
OLD_ME = Me(name="alpha", dns_name="alpha.tail.test", login=LOGIN, user_id=1)
ALPHA = PeerPc("alpha", OLD_ME.dns_name, "127.0.0.1", "alpha-id", "windows", True, "")


def task(tool: str) -> str:
    """The tool's task or unit name on this platform."""
    return f"Signal {tool}" if WINDOWS else f"signal-{tool}.service"


class OldNet(StandInNet):
    def me(self) -> Me:
        return OLD_ME

    def connect(self, pc, timeout_s):
        self.port = self.new.port  # where the other side's door listens now
        return super().connect(pc, timeout_s)

    def __init__(self, new: StandInNet) -> None:
        super().__init__()
        self.new = new

    def my_other_pcs(self) -> list[PeerPc]:
        return [BETA]


class Programs(FakePc):
    """What the fake PC's programs do, beside machine/'s own."""

    def __init__(self, pc: Pc) -> None:
        super().__init__(pc.paths)
        self.pc = pc
        self.going = [False]
        self.argvs: list[list[str]] = []
        self.fails: set[str] = set()  # "rooms send", "vault import", ...
        self.vault: list[str] = []
        self.sources_text: str | None = None

    def run(self, argv, *, stdin=None, cwd=None, timeout_s=0) -> Done:
        self.argvs.append(list(argv))
        if argv[0] == "powershell" and "-File" in argv:
            logins = [{"site": "jobs.example.com", "username": "me@x", "password": PASSWORD}]
            body = {"v": 1, "logins": logins, "pending": ["half.example.com"], "unopened": []}
            return _ok(json.dumps(body))
        if argv[0] == "uv":
            args = list(argv[argv.index("--frozen") + 1 :])
            args = [a for a in args if a != "--no-sync"]
            name = " ".join(args[:3])
            if any(name.startswith(failing) for failing in self.fails):
                return Done(1, b"", "it said no")
            handler = getattr(self, f"_{args[0]}", None)
            if handler:
                return handler(args[1:], stdin)
        return super().run(argv, stdin=stdin, cwd=cwd, timeout_s=timeout_s)

    def _backup(self, args, stdin) -> Done:
        if args[0] == "run":
            return _ok("done")
        return _ok(self.sources_text or self.sources_json())

    def sources_json(self) -> str:
        sources = self.pc.sources()
        parts = [{**asdict(p), "exclude": list(p.exclude)} for p in sources.parts]
        reenter = [{"tool": "mail", "what": "sign in to each account again"},
                   {"tool": "rooms", "what": "recovery code"}]  # fmt: skip
        document = {"v": 1, "platform": sys.platform, "pc_id": "p", "parts": parts,
                    "reenter": reenter}  # fmt: skip
        return json.dumps(document)

    def _rooms(self, args, stdin) -> Done:
        state = self.paths.rooms_state
        command = args[1]
        if command == "send":
            return _ok(json.dumps({"v": 1, "secret": SEED, "codes": [RECOVERY]}))
        if command == "receive":
            put(state / "identity.arriving.json", stdin)
        if command == "activate" and (state / "identity.arriving.json").is_file():
            (state / "identity.arriving.json").replace(state / "identity.json")
        if command == "activate" and (state / "identity.json").is_file():
            (state / "identity.moved.json").unlink(missing_ok=True)  # as rooms tidies it
        if command == "drop":
            (state / "identity.arriving.json").unlink()
        return _ok("{}")

    def _vault(self, args, stdin) -> Done:
        if args[0] == "list":
            return _ok("github\tGitHub\thttps://github.com\tme\n" if self.vault else "")
        logins = json.loads(stdin)["logins"]
        self.vault += [login["site"] for login in logins]
        return _ok(json.dumps({"added": len(logins), "skipped": 0}))


def _ok(out: str) -> Done:
    return Done(0, out.encode(), "")


class Side:
    """One PC with its context: what it was told, and how it answers."""

    def __init__(self, pc: Pc, net) -> None:
        self.pc = pc
        self.programs = Programs(pc)
        self.said: list[str] = []
        self.asked: list[str] = []
        self.answers: dict[str, object] = {}  # part of a question -> answer, or a callable
        for tool in TOOLS:
            (pc.root / "tools" / tool / ".venv").mkdir(parents=True, exist_ok=True)
        self.ctx = Context(
            paths=pc.paths,
            net=net,
            run=self.programs.run,
            say=lambda *parts: self.said.append(" ".join(map(str, parts))),
            ask=self.ask,
            is_terminal=lambda: True,
            env={},
            sleep=lambda seconds: None,
            ports=(),  # nothing to ask: a refused connection takes Windows two seconds
        )

    def ask(self, question: str) -> str:
        self.asked.append(question)
        for part, answer in self.answers.items():
            if part in question:
                return answer() if callable(answer) else answer
        raise AssertionError(f"unexpected question: {question}")

    @property
    def text(self) -> str:
        return "\n".join(self.said)

    def add_task(self, tool: str | None, name: str | None = None, **options) -> str:
        name = name or task(tool)
        self.programs.tasks[name] = Task(tool, running=True, **options)
        return name


class Pair:
    """The old PC "alpha" and the new PC "beta"."""

    def __init__(self, base: Path) -> None:
        old, new = two_pcs(base)
        new_net = StandInNet()
        self.old = Side(old, OldNet(new_net))
        self.new = Side(new, new_net)
        self.new_failure: BaseException | None = None
        self.code = threading.Event()
        say = self.new.ctx.say

        def new_say(words: str) -> None:
            say(words)
            if "The code for this move:" in words:
                self.code_text = words.split(":", 1)[1].strip()
                self.code.set()

        self.new.ctx.say = new_say
        self.old.answers = {
            "Its number": "1",
            "The code on": self.typed_code,
            "Type the new PC's name": "beta",
            "Hand over now": "yes",
        }
        self.new.answers = {"Type `receive`": "receive"}
        self._fill_old()

    def typed_code(self) -> str:
        assert self.code.wait(20), f"no code shown: {self.new.said} {self.new_failure!r}"
        return self.code_text

    def _fill_old(self) -> None:
        root = self.old.pc.root
        put(root / ".env", f"API_KEY={ENV_SECRET}\n")
        put(root / "tools" / "rooms" / ".state" / "identity.json", json.dumps({"seed": SEED}))
        accounts = {"jobs.example.com": {"status": "created"}, "half.example.com": {}}
        put(root / "tools" / "jobhunt" / ".state" / "accounts.json", json.dumps(accounts))
        put(root / "tools" / "jobhunt" / "send-accounts.ps1", "# stand-in\n")
        put(root / "tools" / "trading-desk" / "config.toml", 'data = "C:\\\\code\\\\data"\n')
        put(self.old.pc.parent / "Unrelated" / "big.bin", b"x" * 1000)
        for side in (self.old, self.new):
            for tool in ("rooms", "trading-desk"):
                side.add_task(tool)
        self.old.add_task(None, task("Extra"), arguments="C:\\x\\extra.ps1 --key hidden")

    def start_new(self, command) -> threading.Thread:
        """Run `command(ctx)` on the new PC in the background."""

        def run() -> None:
            try:
                command(self.new.ctx)
            except BaseException as error:  # the test looks at it
                self.new_failure = error
                self.code.set()

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        return thread
