"""The longer screens more than one command shows."""

from signal_fleet import checklist
from signal_fleet.cli.context import FLEET, Context

ON_DEMAND_SESSIONS = (
    "sessions is held too, but its MCP server or the console may still start it when asked."
)


def taken_over(ctx: Context, old: str, held: tuple[str, ...], stayed_off: list[str]) -> None:
    """The new PC's last screen."""
    say = ctx.say
    say(f"\nDone: this PC has taken over from {old}. Signal is on here.")
    words = [line for line in stayed_off if not line.endswith("its checklist line is ticked")]
    if held or words:
        say("\nStill off:")
    if held:
        say(f"  off until you tick its line in `fleet checklist`: {', '.join(held)}")
    if "sessions" in held:
        say(f"  {ON_DEMAND_SESSIONS}")
    for line in words:
        say(f"  {line}")
    lines = len(checklist.open_items(ctx.paths))
    say(f"\nNext, on this PC: `{FLEET} checklist` ({lines} lines to do by hand).")
    say(f"Nothing more is needed on {old}. Don't start Signal's daemons there by hand.")


def handed_over(ctx: Context, new: str) -> None:
    """The old PC's last screen."""
    say = ctx.say
    say(f"\nDone on this PC: {new} is your Signal now.")
    say("Your files are all still here, unchanged. Signal stays off on this PC.")
    say("Don't start its daemons here by hand (sessions, `scheduler daemon`, `trading-desk run`).")
    say("Close Claude Remote Control here if it is running, or log out of Claude on this PC.")
    say(f"\nNext, on {new}: wait for its screen to say done, then run `{FLEET} checklist` there.")


def nothing_handed_over(ctx: Context, new: str) -> None:
    """After a `no` at the handover question, or at the changing files."""
    ctx.say("\nNothing was handed over. Signal is still off on this PC.")
    ctx.say(f"To go on, run `{FLEET} migrate --old` here again.")
    ctx.say(f"To undo it, leave {new}'s command running and run `{FLEET} cancel` here.")


def last_seen(ctx: Context, name: str, peer_id: str) -> None:
    """Before an override: whether Tailscale still sees the other PC."""
    try:
        pcs = ctx.net.my_other_pcs()
    except Exception as error:  # an override must work when the network is the problem
        ctx.say(f"Tailscale couldn't say when {name} was last seen ({error}).")
        return
    found = [pc for pc in pcs if pc.id == peer_id or pc.name.casefold() == name.casefold()]
    if not found:
        ctx.say(f"Tailscale doesn't list {name} any more.")
    elif found[0].online:
        ctx.say(f"WARNING: {name} is online right now. It isn't gone. Stop unless you are sure.")
    else:
        ctx.say(f"{name} is offline; Tailscale last saw it: {found[0].last_seen or 'unknown'}.")
