"""Startup reconcile against a fake Alpaca, and keys never leaking from the real transport."""

import logging
import traceback

import pytest
import requests

from trading_desk.broker import BrokerApiError, BrokerError, BrokerNetworkError, reconcile
from trading_desk.broker.transport.alpaca_api import AlpacaTradingApi


def test_reconcile_adopts_orphans_and_lists_unprotected_positions(make_broker, make_position):
    broker = make_broker("aggressive")
    book_id = broker.book_id()
    broker.db.execute(
        "INSERT INTO trades (book_id, symbol, instrument, side, qty, client_order_id) "
        "VALUES (?, 'GONE', 'equity', 'buy', '1', 'td-gone')",
        (book_id,),
    )
    broker.db.commit()
    broker.api.positions = [make_position("ORPH", "2"), make_position("SAFE", "1")]
    stop_leg = {"symbol": "SAFE", "type": "stop", "client_order_id": "leg-1"}
    broker.api.open_orders = [
        {"symbol": "SAFE", "type": "limit", "client_order_id": "manual-1", "side": "sell",
         "qty": "1", "status": "held", "legs": [stop_leg]},
    ]  # fmt: skip
    report = reconcile(broker)
    assert [w.symbol for w in report.watches] == ["ORPH"]  # SAFE has a broker-side stop
    assert report.watches[0].is_adopted and report.watches[0].stop is None
    assert report.adopted_positions == ("ORPH", "SAFE")
    assert report.adopted_orders == ("manual-1",)
    assert len(report.stale_trade_ids) == 1
    again = reconcile(broker)  # a second start adopts nothing new
    assert again.adopted_positions == () and again.adopted_orders == ()


@pytest.mark.parametrize("is_network_error", [False, True])
def test_keys_never_appear_in_errors_or_logs(
    settings, fake_keys, caplog, monkeypatch, is_network_error
):
    book = settings.books[0]
    api = AlpacaTradingApi(book)

    def refuse(method, url, **opts):
        # A 403, or a dropped connection; either way requests keeps the keyed request.
        keyed = requests.Request(method, url, headers=opts["headers"]).prepare()
        if is_network_error:
            raise requests.ConnectionError("connection reset", request=keyed)
        response = requests.Response()
        response.status_code, response.reason, response.url = 403, "Forbidden", url
        response._content = b'{"code": 40310000, "message": "forbidden"}'
        response.request = keyed
        return response

    monkeypatch.setattr(api._client._session, "request", refuse)
    caplog.set_level(logging.DEBUG)
    with pytest.raises(BrokerError) as caught:
        api.get_account()
    error = caught.value
    logging.getLogger("test").error("broker call failed", exc_info=error)
    shown = "".join(traceback.format_exception(error)) + repr(error) + repr(api)
    expected = BrokerNetworkError if is_network_error else BrokerApiError
    assert isinstance(error, expected)
    # Nothing links back to the SDK/requests error, whose request holds the key headers.
    assert error.__context__ is None and error.__cause__ is None
    for key in fake_keys:
        assert key not in shown and key not in caplog.text
