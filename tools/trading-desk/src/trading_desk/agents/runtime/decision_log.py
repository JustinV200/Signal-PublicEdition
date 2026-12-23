"""DecisionLog: the append-only JSONL record of every model call (spec 7.14), kept forever.

One file per UTC month, `decisions-YYYY-MM.jsonl` under .state/logs. Records are only ever
appended, so orders placed after a call go in a later "orders" record with the same call_id;
each on-demand research round of a decision goes in a "research" record under its packet_id.
Every configured secret is masked before a line is written (spec 13): keys must never reach
a log, even if a model or an error message echoes one.
"""

import json
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

MASK = "***"
KIND_CALL = "call"
KIND_ORDERS = "orders"
KIND_RESEARCH = "research"


class DecisionLog:
    """Appends decision records to monthly JSONL files.

    Args:
        logs_dir: Where the files go (config LOGS_DIR); created on first write.
        secrets: Real values to mask (Settings.secret_values()).
    """

    def __init__(self, logs_dir: Path, secrets: Iterable[str]) -> None:
        self._logs_dir = logs_dir
        # Longest first, so a secret containing a shorter one is masked whole.
        self._secrets = sorted({s for s in secrets if s}, key=len, reverse=True)

    def log_call(self, record: dict[str, Any]) -> None:
        """Append one model call's record (built by run_agent). Raises OSError if unwritable."""
        self._append({"kind": KIND_CALL, "orders_placed": None} | record)

    def log_orders(self, call_id: str, packet_id: str, orders: list[dict[str, Any]]) -> None:
        """Append the orders a call led to (the caller logs these after sending them).

        Args:
            call_id: AgentResult.call_id of the decision.
            packet_id: The decision's packet id.
            orders: The orders actually placed, e.g. client_order_id, symbol, side, qty.
        """
        self._append(
            {"kind": KIND_ORDERS, "call_id": call_id, "packet_id": packet_id, "orders": orders}
        )

    def log_research(self, packet_id: str, round_record: dict[str, Any]) -> None:
        """Append one on-demand research round of a decision (agents.review.research_rounds).

        Args:
            packet_id: The decision's packet id.
            round_record: The round's number, book, questions and their answers.
        """
        self._append({"kind": KIND_RESEARCH, "packet_id": packet_id} | round_record)

    def _append(self, record: dict[str, Any]) -> None:
        """Stamp, redact and append one line."""
        now = datetime.now(UTC)
        line = json.dumps({"ts": now.isoformat()} | record, default=str)
        self._logs_dir.mkdir(parents=True, exist_ok=True)
        path = self._logs_dir / f"decisions-{now:%Y-%m}.jsonl"
        with path.open("a", encoding="utf-8") as handle:
            handle.write(self._redact(line) + "\n")

    def _redact(self, line: str) -> str:
        """Mask each secret as written raw and as JSON escapes it (quotes, \\, non-ASCII)."""
        for secret in self._secrets:
            escaped = json.dumps(secret)[1:-1]
            line = line.replace(escaped, MASK).replace(secret, MASK)
        return line
