"""Pairing over the phone door: a one-time key, a device token that logs in, revoke that ends it."""

import asyncio

import aiohttp
import pytest

from signal_console.paths import PHONE_DEVICES_FILE
from signal_console.phone import PAIR_KEY_TTL_S, DevicesFileError
from signal_console.server.remote import DEVICE_TOKEN_HEADER, PHONE_SESSION_MAX_AGE_S

from .conftest import drain_notes


async def _pair(phone, key: str):
    return await phone.client.post(
        "/api/remote/pair", json={"key": key}, headers=phone.headers(is_post=True)
    )


async def _read_to_end(stream) -> bool:
    """True once the server ends the stream (within 2 s)."""
    try:
        while await asyncio.wait_for(stream.content.readline(), 2):
            pass
    except aiohttp.ClientPayloadError:
        pass  # a cut stream can end mid-chunk
    return True


async def _page_token(phone, device_token: str) -> str | None:
    """The app's sign-in: device token -> login key -> page session token (None if refused)."""
    headers = phone.headers(is_post=True) | {DEVICE_TOKEN_HEADER: device_token}
    reply = await phone.client.post("/api/remote/login-key", headers=headers)
    if reply.status != 200:
        return None
    key = (await reply.json())["key"]
    login = await phone.client.post(
        "/api/login", json={"key": key}, headers=phone.headers(is_post=True)
    )
    return (await login.json())["token"]


async def test_pairing_key_is_single_use_and_its_token_signs_in(phone):
    key = phone.access.devices.issue_pair_key("Pixel")
    expired = phone.access.devices.issue_pair_key("Tablet")
    phone.now[0] += PAIR_KEY_TTL_S - 1
    paired = await _pair(phone, key)
    assert paired.status == 200
    device_token = (await paired.json())["token"]
    assert (await _pair(phone, key)).status == 401  # used up
    phone.now[0] += 2
    assert (await _pair(phone, expired)).status == 401  # past 10 minutes

    phone.now[0] += 24 * 3600  # the next day: the sign-in shows as a note
    queue = phone.console.services.events.subscribe()
    page_token = await _page_token(phone, device_token)
    notes = drain_notes(queue)
    state = await phone.client.get("/api/state", headers=phone.headers(token=page_token))

    assert state.status == 200
    assert notes == ['A phone signed in: "Pixel", paired yesterday.']
    saved = (phone.console.state_dir / "phone" / PHONE_DEVICES_FILE).read_text(encoding="utf-8")
    assert "Pixel" in saved and device_token not in saved


async def test_revoke_ends_the_device_and_every_phone_page(phone):
    key = phone.access.devices.issue_pair_key("Pixel")
    device_token = (await (await _pair(phone, key)).json())["token"]
    page_token = await _page_token(phone, device_token)
    async with phone.client.get("/api/events", headers=phone.headers(token=page_token)) as stream:
        await asyncio.wait_for(stream.content.readline(), 2)  # the stream is open

        assert phone.access.revoke("pixel") == ["Pixel"]  # labels match case-insensitively
        # Regression: the open stream ends at once, so nothing after the revoke reaches it.
        assert await _read_to_end(stream) is True

    state = await phone.client.get("/api/state", headers=phone.headers(token=page_token))
    assert state.status == 401
    assert await _page_token(phone, device_token) is None


async def test_pending_pairing_keys_die_with_a_revoke_or_sign_out(phone):
    # Regression: unused pairing keys survived `revoke <label>` and `disable`.
    revoked = phone.access.devices.issue_pair_key("Pixel")
    phone.access.devices.revoke("pixel")
    signed_out = phone.access.devices.issue_pair_key("Tablet")
    phone.access.sign_out_pages()  # what `disable` (the door shutting) runs
    assert (await _pair(phone, revoked)).status == 401
    assert (await _pair(phone, signed_out)).status == 401


async def test_event_stream_ends_when_its_session_ages_out(phone):
    # Regression: a stream opened just before the 12 h max age kept running past it.
    page_token = await phone.sign_in()
    phone.now[0] += PHONE_SESSION_MAX_AGE_S - 0.3
    async with phone.client.get("/api/events", headers=phone.headers(token=page_token)) as stream:
        assert stream.status == 200
        assert await _read_to_end(stream) is True
    assert not phone.access.streams


async def test_unreadable_devices_file_is_a_503_never_unpaired(phone):
    # A 401 here would make the app forget its device token for good.
    key = phone.access.devices.issue_pair_key("Pixel")
    device_token = (await (await _pair(phone, key)).json())["token"]
    page_token = await _page_token(phone, device_token)
    second_key = phone.access.devices.issue_pair_key("Tablet")
    path = phone.console.state_dir / "phone" / PHONE_DEVICES_FILE
    saved = path.read_bytes()
    path.write_text('{"devices": [', encoding="utf-8")  # cut off mid-write

    headers = phone.headers(is_post=True) | {DEVICE_TOKEN_HEADER: device_token}
    reply = await phone.client.post("/api/remote/login-key", headers=headers)
    assert reply.status == 503
    assert reply.headers["X-Console-Problem"] == "devices-unreadable"
    assert (await _pair(phone, second_key)).status == 503
    assert path.read_text(encoding="utf-8") == '{"devices": ['  # left for the owner to see

    path.write_bytes(saved)
    # Regression: the failed pairing spent its key, so the retry got a 401.
    assert (await _pair(phone, second_key)).status == 200
    assert await _page_token(phone, device_token) is not None

    # Regression: a revoke that can't read the file still signs every phone page out.
    path.write_text('{"devices": [', encoding="utf-8")
    with pytest.raises(DevicesFileError):
        phone.access.revoke(None)
    state = await phone.client.get("/api/state", headers=phone.headers(token=page_token))
    assert state.status == 401
