"""send_text: post one text into an existing conversation (gmcli `send text`).

The only writable gmcli call rcs makes (`--read-only=false` on this command
line alone). gmcli's `send` takes an existing conversation id only; there is
no create-conversation call (P2-T0, 2026-11-16). It waits for Google Messages
to echo the message and prints {conversation_id, message_id, send_mode, sent,
tmp_id}; the message_id is stable and later shows up in the store as an
is_from_me row, which is what the sent-ids ledger matches.

Since 2026-12-07 the echo gmcli waits for can carry an empty message_id
(gmcli v1.2.0 takes the first echo with the send's tmp_id, and its own sync
skips id-less echoes). gmcli still exits 0 with sent=true: the phone accepted
the send. That's a delivered send with no id, not bad output. The ledger can't
match its row by id then; the [agent] marker on every owner-channel post is
what keeps the router from reading it as the owner's command.
"""

from dataclasses import dataclass

from rcs_tool.engine.errors import EngineError, EngineErrorKind
from rcs_tool.engine.ids import check_conversation_id
from rcs_tool.engine.runner import Engine


@dataclass(frozen=True)
class SendReceipt:
    """What gmcli reports for a delivered send.

    Attributes:
        message_id: The echoed message's id, as the store will hold it, or ""
            when the echo came without one (see the module docstring).
        tmp_id: gmcli's client-side id for the send.
    """

    message_id: str
    tmp_id: str


def send_text(engine: Engine, conversation_id: str, text: str) -> SendReceipt:
    """Send `text` to `conversation_id` and wait for its echo.

    Args:
        engine: Runs gmcli.
        conversation_id: An existing conversation (checked against the id pattern).
        text: The message body, passed as one `--message=` argv item.

    Returns:
        The receipt.

    Raises:
        ValueError: A bad conversation id or an empty text.
        EngineError: gmcli failed, or didn't report the message as sent (FAILED),
            or printed an unexpected shape (BAD_OUTPUT).
    """
    check_conversation_id(conversation_id)
    if not text.strip():
        raise ValueError("text must not be empty")
    # `--flag=value` items, so a text starting with "-" can't be read as a flag.
    args = ["send", "text", f"--to={conversation_id}", f"--message={text}"]
    result = engine.run_json(args, writable=True)
    if not isinstance(result, dict):
        raise EngineError(EngineErrorKind.BAD_OUTPUT)
    message_id, tmp_id = result.get("message_id", ""), result.get("tmp_id", "")
    if result.get("sent") is not True:
        raise EngineError(EngineErrorKind.FAILED)
    # An empty message_id is a delivered send whose echo had no id (docstring).
    if not isinstance(message_id, str) or not isinstance(tmp_id, str):
        raise EngineError(EngineErrorKind.BAD_OUTPUT)
    return SendReceipt(message_id=message_id, tmp_id=tmp_id)
