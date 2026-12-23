"""deliver sends an answer to the agent that logged the wait, or to nobody: never to Main."""

from types import SimpleNamespace

import pytest

from signal_console.agents import DaemonError, DaemonRefused
from signal_console.needs_you.deliver import deliver

_LOGGER = "s-1a2b3c4d"


class _Daemon:
    """Main is live and would take the answer; only the logger's send fails."""

    def __init__(self, failure):
        self.failure = failure
        self.calls = []

    async def call(self, op, args=None, *, start_if_down=True):
        self.calls.append((op, args))
        if self.failure and args["id"] == _LOGGER:
            raise self.failure
        return {"queued": False}


@pytest.mark.parametrize(
    ("failure", "outcome"),
    [
        (None, "sent"),
        (DaemonRefused("no agent s-1a2b3c4d"), "agent_gone"),  # gone or stopped look the same
        (ConnectionResetError(), "agent_gone"),
        (DaemonError("bad reply"), "agent_gone"),
    ],
    ids=["live", "refused", "broken-connection", "daemon-error"],
)
async def test_an_answer_goes_to_its_logger_or_nobody(failure, outcome):
    daemon = _Daemon(failure)
    entry = SimpleNamespace(content=SimpleNamespace(logger=_LOGGER))

    result = await deliver(daemon, entry, "the answer")

    assert result.outcome == outcome
    assert daemon.calls == [("send", {"id": _LOGGER, "prompt": "the answer"})]
