"""An agent can't run Claude Code's commands on a named manager by messaging it."""

import pytest
from support.marked import start_main, start_manager

from claude_sessions.ipc import DaemonRequestError

pytestmark = pytest.mark.asyncio

# Space, line ends, tab, no-break space, line separator, BOM, zero-width space, joiner and word
# joiner. By number, since most can't be seen.
BLANKS = [
    "", " ", "\r\n", "\t",
    *(chr(code) for code in (0xA0, 0x2028, 0xFEFF, 0x200B, 0x200D, 0x2060)),
    " " + chr(0x200B) + "\n",
]  # fmt: skip


@pytest.mark.parametrize("op", ["send", "stop_and_send", "resume"])
async def test_only_the_owner_sends_a_named_manager_commands(rig, repo, op: str) -> None:
    main = await start_main(rig.daemon, repo)
    ordinary = await start_manager(rig.daemon, repo)
    await rig.open()
    await rig.talk("one")
    key = "session" if op == "resume" else "id"

    async def ask(agent: str, prompt: str, **args) -> None:
        if op == "resume":
            await rig.daemon.call("stop", id=agent)
        await rig.daemon.call(op, prompt=prompt, **{key: agent}, **args)
        await rig.daemon.wait_for_state(agent, "idle")

    before = rig.prompts
    refs = [rig.agent, rig.record.claude_session_id] if op == "resume" else [rig.agent]
    for ref in refs:
        for blank in BLANKS:
            with pytest.raises(DaemonRequestError, match="so only they can send it"):
                await rig.daemon.call(op, prompt=f"{blank}/model haiku", sender=main, **{key: ref})
    assert rig.prompts == before

    # An agent's plain words, the owner's commands and other managers are as they were.
    await ask(rig.agent, "read a/b", sender=main)
    await ask(rig.agent, "/context")
    await ask(ordinary, "/context", sender=main)
    assert sorted(rig.prompts) == sorted([*before, "read a/b", "/context", "/context"])
