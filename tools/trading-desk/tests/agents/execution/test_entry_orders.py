"""settle_entry: a trade order the entry read didn't carry, already canceled, settles."""

import json
from decimal import Decimal
from types import SimpleNamespace

from trading_desk.agents.execution.entry_orders import settle_entry


class _Api:
    """Alpaca as paper behaved: DELETE on a canceled order answers 2xx."""

    def __init__(self) -> None:
        self.deleted: list[str] = []

    def get_order_by_client_id(self, cid):
        return {"id": "p", "status": "filled", "filled_qty": "1", "legs": None}

    def get_order(self, order_id):
        return {"id": order_id, "status": "canceled"}

    def cancel_order(self, order_id):
        self.deleted.append(order_id)

    def get_open_orders(self):
        return []


def test_already_canceled_db_only_order_settles_without_a_delete():
    api = _Api()
    broker = SimpleNamespace(api=api, call=lambda fn: fn())
    row = {"client_order_id": "td-x", "alpaca_order_ids": json.dumps(["p", "leg"])}
    state = settle_entry(broker, row)
    assert state.is_settled
    assert state.held_qty == Decimal(1)
    assert api.deleted == []
