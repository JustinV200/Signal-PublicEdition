"""`fleet checklist`: go through the open lines, saving each answer at once."""

from collections.abc import Callable
from dataclasses import replace

from signal_fleet.checklist import items as store
from signal_fleet.paths import FleetPaths

ANSWERS = ("done", "later", "quit")


def open_items(paths: FleetPaths) -> list[store.Item]:
    """The lines not ticked yet."""
    return [item for item in store.load(paths) if not item.done]


def walk(
    paths: FleetPaths,
    ask: Callable[[str], str],
    say: Callable[[str], None],
    turn_on: Callable[[str], list[str]],
) -> None:
    """Ask about each open line. Ticking a tool's last line calls `turn_on(tool)`.

    Raises:
        FleetError: turning a tool on failed; its line stays open.
    """
    items = store.load(paths)
    total = sum(not item.done for item in items)
    if not total:
        say("Every line of the checklist is done." if items else "There is no checklist here.")
        return
    say(f"{total} lines are open. Answer each with `done`, `later` or `quit`.")
    number = 0
    for place, item in enumerate(items):
        if item.done:
            continue
        number += 1
        if item.id == store.SETUP_ID and any(i.holds and not i.done for i in items):
            say(f"\n[{number} of {total}] Not yet: running setup again waits until every "
                "settings line is ticked.")  # fmt: skip
            continue
        say(f"\n[{number} of {total}] {item.words}")
        if item.command:
            say(f"    command: {item.command}")
        answer = _answer(ask)
        if answer == "quit":
            break
        if answer == "later":
            continue
        others = (i for i in items if i.id != item.id and i.holds == item.holds)
        if item.holds and all(i.done for i in others):
            # Before the tick: a failure leaves the line open to try again.
            for words in turn_on(item.holds):
                say(f"    {words}")
            say(f"    {item.holds} is allowed on again, and what was on of it has been started.")
        items[place] = replace(item, done=True)
        store.save(paths, items)
    left = sum(not item.done for item in items)
    say(f"\n{left} lines are still open." if left else "\nEvery line is done.")


def _answer(ask: Callable[[str], str]) -> str:
    while True:
        answer = ask("done / later / quit: ").strip().lower()
        if answer in ANSWERS:
            return answer
