"""call_cli: run a `scheduler` command in this process the way a trusted caller does.

The MCP server is one of D14's trusted callers: for a write it reads `.state/token` right
then (the daemon rewrites it at every start, so it is never cached) and passes it in the
environment, so the CLI's own gate, validator and store do every write. Nothing is
duplicated here.
"""

import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from signal_scheduler.cli import CliEnv, main
from signal_scheduler.cli.main import WRITE_COMMANDS
from signal_scheduler.store import TOKEN_ENV, read_token

CREATOR = "main"


@dataclass(frozen=True)
class CliAnswer:
    """What one command said: `ok`, and its JSON (`item`, `items`, `errors`, `error`...)."""

    ok: bool
    body: dict[str, Any]


def call_cli(
    state_dir: Path, argv: list[str], stdin: object = None, **env_overrides: Any
) -> CliAnswer:
    """Run `scheduler <argv> --json` (a write also gets `--creator main` and the token).

    Args:
        state_dir: The .state folder.
        argv: The command and its arguments, without --json or --creator.
        stdin: JSON sent on stdin, if the command reads any.
        env_overrides: Extra CliEnv fields (tests set the clock, zone and settings).

    Returns:
        The command's answer. A refusal comes back with ok False; nothing is raised for one.
    """
    is_write = argv[0] in WRITE_COMMANDS
    environ: dict[str, str] = {}
    token = read_token(state_dir) if is_write else None
    if token:
        environ[TOKEN_ENV] = token
    out = io.StringIO()
    env = CliEnv(
        state_dir=state_dir,
        environ=environ,
        stdin=io.StringIO(json.dumps(stdin) if stdin is not None else ""),
        stdout=out,
        **env_overrides,
    )
    creator = ["--creator", CREATOR] if is_write else []
    main([*argv, "--json", *creator], env)
    return _parse(out.getvalue())


def _parse(text: str) -> CliAnswer:
    try:
        body = json.loads(text)
    except json.JSONDecodeError:
        # The CLI prints JSON for every --json answer; this is only a safety net.
        return CliAnswer(False, {"error": text.strip() or "The scheduler gave no answer."})
    return CliAnswer(bool(body.get("ok")), body)
