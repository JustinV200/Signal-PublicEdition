"""Tests for state_lock: a second writer waits for the first, or fails if it waits too long."""

import threading
import time

import pytest

from signal_jsonstate import StateFileError, read_json_object, state_lock, write_json_atomic


def test_a_writer_fails_with_state_file_error_while_another_holds_the_lock(
    tmp_path, monkeypatch
) -> None:
    lock_path = tmp_path / "state" / "x.lock"
    monkeypatch.setattr("signal_jsonstate.lock.LOCK_WAIT_S", 0.05)  # not the real 2 s
    with state_lock(lock_path), pytest.raises(StateFileError), state_lock(lock_path):
        pass
    with state_lock(lock_path):
        write_json_atomic(tmp_path / "state" / "x.json", {"a": 1})
    assert read_json_object(tmp_path / "state" / "x.json") == {"a": 1}


def test_a_second_writer_waits_for_the_holder_then_gets_the_lock(tmp_path) -> None:
    lock_path = tmp_path / "x.lock"
    held = threading.Event()

    def hold_briefly() -> None:
        with state_lock(lock_path):
            held.set()
            time.sleep(0.3)

    holder = threading.Thread(target=hold_briefly)
    holder.start()
    held.wait(5)
    started = time.monotonic()
    with state_lock(lock_path):  # blocks until the holder lets go, under LOCK_WAIT_S
        waited = time.monotonic() - started
    holder.join()
    assert waited >= 0.1
