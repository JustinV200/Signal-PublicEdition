"""Usage-out mode (spec 7.11): no new trades while the Claude allowance is out.

Every model call goes through `agent_call`. UsageExhausted from any of them enters the
mode (one text) and runs the stored usage-out actions at once; the maintenance tick runs
them again every minute while the mode lasts (execution.run_usage_out is safe to repeat:
each action fires once). The first model call that answers again ends the mode (one
text); a triage fallback (the call failed some other way) doesn't. There is no probe
call: the next triage batch or decision cycle is the test.
"""

import logging
from collections.abc import Awaitable, Callable

from trading_desk.agents.decider import USAGE_OUT_SELL
from trading_desk.agents.execution import run_usage_out
from trading_desk.agents.runtime import UsageExhausted
from trading_desk.daemon.cycles.desk import Desk
from trading_desk.notify import usage_out_text

logger = logging.getLogger(__name__)

ENTER_TEXT = "Usage out: Claude allowance hit. No new trades; running stored usage-out plans."
RESUME_TEXT = "Usage back: model calls work again. Trading resumed."


async def agent_call[T](
    desk: Desk, call: Awaitable[T], is_answer: Callable[[T], bool] = lambda _: True
) -> T | None:
    """Await one model call, switching usage-out mode on or off by its result.

    Args:
        desk: The desk.
        call: The model call.
        is_answer: False for a result code made up after the call failed (triage's
            fallback): only a real model answer ends usage-out mode.

    Returns:
        The call's result, or None when usage ran out (the mode is on and its actions ran).

    Raises:
        AgentError: Any other model failure (the mode is left as it was).
    """
    try:
        result = await call
    except UsageExhausted as error:
        logger.warning("%s", error)
        if not desk.state.is_usage_out:
            desk.state.is_usage_out = True
            await desk.text(ENTER_TEXT)
        await run_usage_out_actions(desk)
        return None
    if desk.state.is_usage_out and is_answer(result):
        desk.state.is_usage_out = False
        await desk.text(RESUME_TEXT)
    return result


async def run_usage_out_actions(desk: Desk) -> None:
    """Run every book's usage-out closes once; text each close that finished, once.

    An error on one book is logged and kept on its status; the others still run (the next
    tick retries).
    """
    for book, broker in desk.brokers.items():
        ledger_for = desk.ledger_for(book)
        try:
            actions = await desk.offload(lambda b=broker, f=ledger_for: run_usage_out(b, f))
        except Exception as error:  # noqa: BLE001 - one bad book must not stop the others
            logger.exception("usage-out on %s failed", book)
            desk.record_error(book, f"usage-out: {type(error).__name__}: {error}")
            continue
        for action in actions:
            if action.error:
                logger.error("usage-out %s trade %s: %s", book, action.trade_id, action.error)
            if action.is_done and action.qty is not None:
                text = usage_out_text(book, action.symbol, USAGE_OUT_SELL)
                await desk.text_once(("usage-out", book, action.trade_id), text)
