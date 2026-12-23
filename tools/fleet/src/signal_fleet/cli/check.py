"""`fleet migrate --check`: what a move from this PC would do. Read only, no other PC needed.

Nothing is stopped or written, not even fleet's own state, and no sealed file is opened.
"""

from pathlib import Path, PurePosixPath, PureWindowsPath

from signal_fleet import payload, place, tools
from signal_fleet.cli.context import Context
from signal_fleet.cli.old_side import print_going
from signal_fleet.errors import FleetError, Refused

# machine/ and payload/ don't export these; a move proves the same things with them.
from signal_fleet.machine import OLD_PC_LIMIT_S, on_demand, proof
from signal_fleet.move import Roots
from signal_fleet.payload.walk import Rules, path_key, walk

_WINDOWS = "win32"


def parse_as_if(ctx: Context, text: str | None) -> Roots:
    """The pretend new PC of "linux:/home/<name>/Signal" or "windows:C:\\...\\Signal".

    Raises:
        Refused: it's neither.
    """
    text = text or f"linux:/home/{ctx.paths.home.name}/Signal"
    system, _, root = text.partition(":")
    if system not in ("linux", "windows") or not root:
        raise Refused("--as-if takes linux:/home/<name>/Signal or windows:C:\\<folder>\\Signal")
    if system == "linux":
        home = str(PurePosixPath(root).parent)
        return Roots("linux", root, home, {})
    name = ctx.paths.home.name
    return Roots(_WINDOWS, str(PureWindowsPath(root)), f"C:\\Users\\{name}", {})


def check_move(ctx: Context, as_if: str | None) -> None:
    """Print what a move would turn off, carry and leave."""
    new = parse_as_if(ctx, as_if)
    ctx.say("A check of a move from this PC. Nothing is stopped, changed or written.")
    _section(ctx, "This terminal", lambda: _terminal(ctx))
    _section(ctx, "Would be turned off", lambda: _switches(ctx))
    _section(ctx, "Daemons and ports", lambda: _daemons(ctx))
    _section(ctx, "What goes", lambda: _going(ctx, new))
    _section(ctx, "Tailscale", lambda: _tailscale(ctx))


def _section(ctx: Context, title: str, show) -> None:
    """One part of the report; a failure is said and the rest still runs."""
    ctx.say(f"\n== {title}")
    try:
        show()
    except (FleetError, OSError) as error:
        ctx.say(f"  Couldn't check this: {error}")


def _terminal(ctx: Context) -> None:
    switches = ctx.machine(OLD_PC_LIMIT_S).switches
    found = switches.ancestors_it_would_stop()
    if found:
        ctx.say(f"  A move would REFUSE this terminal: it runs under {', '.join(found)}.")
        ctx.say("  Open a terminal from the Start menu (or your desktop) instead.")
    else:
        ctx.say("  A move can run from this terminal.")


def _switches(ctx: Context) -> None:
    machine = ctx.machine(OLD_PC_LIMIT_S)
    was_on = machine.what_is_on()
    names = sorted({*was_on.enabled, *was_on.running})
    for name in names:
        state = [word for word, group in (("on", was_on.enabled), ("running", was_on.running))
                 if name in group]  # fmt: skip
        ctx.say(f"  {name}: {', '.join(state)}")
    if not names:
        ctx.say("  no task or unit of Signal's is on")


def _daemons(ctx: Context) -> None:
    paths = ctx.paths
    ports = ctx.ports
    if ports is None:
        ports = (*sorted(proof.sessions_ports(paths)), proof.console_port(paths))
    for port in ports:
        state = "something listens" if proof.is_listening(port) else "nothing listens"
        ctx.say(f"  port {port}: {state}")
    for words in on_demand.running(paths):
        ctx.say(f"  running, would be stopped: {words}")
    for tool in proof.LOCKED_TOOLS:
        ctx.say(f"  {tool} lock: {_lock_state(proof.lock_path(paths, tool))}")


def _lock_state(path: Path) -> str:
    if not path.is_file():
        return "free (that daemon never ran here)"
    if not proof.hold(path):
        return "held (its daemon is running)"
    proof.release(path)
    return "free"


def _going(ctx: Context, new: Roots) -> None:
    root, run = ctx.paths.repo_root, ctx.run
    sources = tools.backup_sources(root, run)
    keyforge = tools.keyforge_dirs(root, run)
    print_going(ctx, payload.going(ctx.paths, sources, keyforge))
    old = payload.roots_of(ctx.paths, sources, keyforge)
    pairs = place.path_pairs(old, new)
    ctx.say(f"\n== A trial of the move to {new.platform}:{new.repo_root}")
    for part in sources.parts:
        if part.exists and part.kind == "tree" and part.id not in ("vault", "signal-keys"):
            _walk_part(ctx, part, old, new, pairs)


def _walk_part(ctx: Context, part, old: Roots, new: Roots, pairs) -> None:
    """Count one part's files, and try in memory what placing would translate."""
    root = Path(part.path)
    rules = Rules(part.exclude, {path_key(root / ".git")})
    count = size = 0
    for found in walk(root, rules):
        if found.kind != "file":
            ctx.say(f"  {found.kind}, would be named and left: {found.path}")
            continue
        action = payload.action_for(part.id, found.rel)
        if action is payload.Action.SKIP:
            continue
        count, size = count + 1, size + found.status.st_size
        _trial(ctx, part.id, found, action, (old, new, pairs))
    ctx.say(f"  {part.id}: {count} files, {size / 1024**2:.1f} MB")


def _trial(ctx: Context, part: str, found, action, move) -> None:
    """Names of files and keys only, never a value."""
    old, new, pairs = move
    problem = payload.windows_problem(found.rel) if new.platform == _WINDOWS else None
    if problem:
        ctx.say(f"  Windows can't hold {part}/{found.rel}: {problem}")
    platforms = (old.platform, new.platform)
    if action is payload.Action.TRANSLATE:
        done = place.translate_json(Path(found.path).read_bytes(), pairs, *platforms)
        for key in done.leftover:
            ctx.say(f"  {found.rel}: {key} would still name a folder of this PC")
    elif action is payload.Action.MERGE_ENV:
        merged = place.merge_env(None, Path(found.path).read_bytes(), pairs, *platforms)
        for key in merged.leftover:
            ctx.say(f"  .env: {key} would still name a folder of this PC")
    elif action is payload.Action.CONFIG:
        kind = "toml" if found.rel.endswith(".toml") else "json"
        data = Path(found.path).read_bytes()
        if place.config_stays_behind(data, kind, None, *platforms):
            ctx.say(
                f"  {found.rel}: names folders of this PC, so it would be kept aside and its "
                "tool stay off until you fix it"
            )


def _tailscale(ctx: Context) -> None:
    me = ctx.net.me()
    others = [pc.name for pc in ctx.net.my_other_pcs()]
    ctx.say(f"  ready; this PC is {me.name}")
    ctx.say(f"  other PCs of yours: {', '.join(others) or 'none yet'}")
