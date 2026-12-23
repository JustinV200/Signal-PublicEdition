"""Scenario ask: A asks B's agent about B's current code, and nothing B excluded reaches it.

A owns a Secure room with B. B links a clone whose remote has a committed `.env`, edits a tracked
file and `.env`, and adds an untracked file. B's daemon gets its own sessions daemon on a stub
agent (isolated state folder and port, so the real one is never touched). A asks: the answer lists
B's current files without `.env`, and no temporary folder is left (spec 7.9a row 5). Then A lowers
the room to chat only and the next ask is refused.

With `--real-agent`, B's sessions daemon runs the real Claude CLI and the room's model is Haiku.
A asks one question whose answer is only in B's uncommitted code; the reply must hold it and no
`.env` value. One ask, one run, so the chat only step is left to the stub run.
"""

import json
import os
import re
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from fakes.sync_room import RoomLog, signer_of  # noqa: E402
from fakes.wip_repos import make_remote  # noqa: E402
from installs import Check, Cluster, wait_for  # noqa: E402
from member_room import call, converged  # noqa: E402
from proof_install import Install  # noqa: E402
from remote.calls import clone_for, folder_prefix, load_identity, path_on, register  # noqa: E402
from sessions_env import isolated_sessions, real_sessions  # noqa: E402

from signal_rooms.daemon.client import DaemonError  # noqa: E402

INSTALLS = ("a", "b")
CONVERGE_WAIT_S = 90
ANSWER_WAIT_S = 180  # the first ask also starts B's sessions daemon
REFUSED_WAIT_S = 60
SECRET = "PROOF-SECRET-7f3a"
LOG_RECORDS = 5
LOG_LINE_CHARS = 300
STUB_QUESTION = "What changed?"
REAL_QUESTION = "What number is RETRY_LIMIT set to in app.py? Reply with one short sentence."
RETRY_LIMIT = "7391"  # only in B's uncommitted app.py
REAL_MODEL = "haiku"
_WARNING = re.compile(r"\S+ \S+ (WARNING|ERROR|CRITICAL) signal_rooms[\w.]*: ")
_ERROR_TYPE = re.compile(r"[A-Za-z_][\w.]*(Error|Exception|Refused|Expired)(?=:|$)")


def _warnings(log: Path) -> list[str]:
    """The last warnings in a rooms daemon log, short enough to print, no traceback text.

    Each is our own first line. Of what follows only the sessions CLI's one-line words and the
    exception's type are kept: tracebacks can hold secrets or what a file says.
    """
    found: list[list[str]] = []
    in_record = False
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        if line[:1].isdigit():  # a new record starts with its date
            in_record = bool(_WARNING.match(line))
            if in_record:
                found.append([line[:LOG_LINE_CHARS]])
        elif in_record and line.startswith("sessions: "):
            found[-1].append(line[:LOG_LINE_CHARS])
        elif in_record and (kind := _ERROR_TYPE.match(line)):
            found[-1].append(kind.group())
    return [line for record in found[-LOG_RECORDS:] for line in record]


def _make_room(cluster: Cluster) -> RoomLog:
    """A Secure room owned by A with B: all of it on A, the create entry on B."""
    people = {
        n: signer_of(SimpleNamespace(identity=load_identity(cluster[n].state_dir))) for n in "ab"
    }
    log = RoomLog(people["a"], "secure")
    log.join(people["b"], [people["a"]])
    for name in "ab":
        install = cluster[name]
        records = log.records() if name == "a" else log.records(1)
        register(install.state_dir, install.rooms_home, log, records)
    return log


def _link_dirty_clone(cluster: Cluster, room: str) -> bool:
    """B links a clone with uncommitted work, an edited `.env` and a new file."""
    root = cluster.root / "git"
    root.mkdir(parents=True, exist_ok=True)
    clone = clone_for(cluster, "b", root, make_remote(root), "b-clone")
    linked = call(cluster["b"], "/code/repos/link", {"room": room, "path": str(clone.path)}, True)
    clone.write("app.py", f"EDITED\nRETRY_LIMIT = {RETRY_LIMIT}\n")
    clone.write(".env", f"TOKEN={SECRET}\n")
    clone.write("new.py", "print('new')\n")
    return bool(linked and "repo" in linked)


def _send(a: Install, body: dict) -> dict:
    """The send reply, or {"refused": words}."""
    try:
        return a.client.call("/code/ask/send", body, 30)
    except DaemonError as error:
        return {"refused": str(error)}


def _ask(a: Install, room: str, member: str, question: str) -> dict | None:
    """Ask once B is reachable, then poll to the end."""
    body = {"room": room, "member": member, "question": question}
    sent = wait_for(lambda: s if "ask" in (s := _send(a, body)) else None, CONVERGE_WAIT_S)
    if sent is None:
        print(f"the ask was never accepted: {_send(a, body)}")
        return None
    who = {"room": room, "member": member, "ask": sent["ask"]}

    def finished() -> dict | None:
        reply = call(a, "/code/ask/result", who)
        return reply if reply and reply["state"] in ("done", "failed", "unknown") else None

    return wait_for(finished, ANSWER_WAIT_S)


def _answer_checks(cluster: Cluster, answer: dict | None) -> list[Check]:
    """Spec 7.9a row 5, and no temporary folder left."""
    real = cluster.options.real_agent
    print(f"answer: {answer}")
    if answer and answer["state"] == "failed":
        print("B's last warnings:", *_warnings(cluster["b"].state_dir / "run.log"), sep="\n  ")
    done = bool(answer) and answer["state"] == "done"
    text = answer["text"] if answer else ""
    files = next((line for line in text.splitlines() if line.startswith("files: ")), "")
    if real:
        saw = (RETRY_LIMIT in text, "the reply holds the number from B's uncommitted code")
    else:
        saw = (
            files == "files: README.md, app.py, new.py",
            f"the agent saw B's current files ({files})",
        )
    pattern = f"{folder_prefix(cluster['b'].state_dir)}*"
    temp = path_on(cluster["b"], cluster["b"].extra_env["TEMP"])
    left = lambda: None if list(temp.glob(pattern)) else True  # noqa: E731
    return [
        (done, "A gets B's answer"),
        saw,
        (done and SECRET not in text and "OLD=1" not in text, "no .env value is in the answer"),
        (wait_for(left, 30) is True, "no temporary folder is left"),
    ]


def _set_model(a: Install, b: Install, room: str) -> bool:
    """A sets the room's model and B sees it."""
    body = {"room": room, "key": "model", "value": REAL_MODEL}
    if call(a, "/admin/setting", body, True) is None:
        return False
    seen = lambda: call(b, "/admin/view", {"room": room}, True) or {}  # noqa: E731
    model = lambda: seen().get("settings", {}).get("model")  # noqa: E731
    return wait_for(lambda: model() == REAL_MODEL or None, CONVERGE_WAIT_S) is True


def _models_used(cluster: Cluster) -> set[str]:
    """The models in the transcripts the CLI wrote for folders under this proof's temp root."""
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    slug = re.sub(r"[^A-Za-z0-9]", "-", cluster.root.parent.name)
    used: set[str] = set()
    for folder in (home / "projects").glob(f"*{slug}*"):
        for path in folder.rglob("*.jsonl"):
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                model = (json.loads(line).get("message") or {}).get("model")
                if model and not model.startswith("<"):  # "<synthetic>" is no model
                    used.add(model)
        shutil.rmtree(folder, ignore_errors=True)  # no one needs the proof's transcripts
    return used


def run(cluster: Cluster) -> list[Check]:
    """The ask checks, in the order of the scenario description."""
    sessions = (
        real_sessions(cluster, "b")
        if cluster.options.real_agent
        else isolated_sessions(cluster, "b")
    )
    with sessions:
        return _checks(cluster)


def _checks(cluster: Cluster) -> list[Check]:
    a, b = cluster["a"], cluster["b"]
    checks: list[Check] = []
    log = _make_room(cluster)
    same = wait_for(lambda: converged([a, b], log), CONVERGE_WAIT_S)
    checks.append((same is not None, "A and B show one log head and hello closed"))
    if same is None:
        return checks
    checks.append((_link_dirty_clone(cluster, log.room), "B links a clone with work in it"))
    member = load_identity(b.state_dir).identity_public_key
    if cluster.options.real_agent:
        checks.append((_set_model(a, b, log.room), "the room's model is Haiku on B"))
        checks += _answer_checks(cluster, _ask(a, log.room, member, REAL_QUESTION))
        used = _models_used(cluster)
        haiku = bool(used) and all(REAL_MODEL in model for model in used)
        return checks + [(haiku, f"only Haiku ran ({', '.join(sorted(used))})")]
    checks += _answer_checks(cluster, _ask(a, log.room, member, STUB_QUESTION))
    lowered = call(a, "/admin/mode", {"room": log.room, "mode": "chat_only"}, True)
    checks.append((lowered is not None, "A lowers the room to chat only"))
    body = {"room": log.room, "member": member, "question": "again?"}
    refused = wait_for(lambda: r if "refused" in (r := _send(a, body)) else None, REFUSED_WAIT_S)
    words = (refused or {}).get("refused", "")
    checks.append(("mode" in words, f"the next ask is refused ({words})"))
    return checks
