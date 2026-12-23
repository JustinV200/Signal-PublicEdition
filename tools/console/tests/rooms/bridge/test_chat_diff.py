"""Which lines of a thread's newest page are new, and when it must be read again."""

import pytest

from signal_console.rooms.bridge.chat_diff import compare


def _id(number: int) -> str:
    return f"{number:064x}"


def _page(numbers: list[int], older: bool = False) -> dict:
    cursor = "cursor" if older else None
    return {"messages": [{"hash": _id(n)} for n in numbers], "next": cursor}


@pytest.mark.parametrize(
    ("known", "page", "new", "reload"),
    [
        pytest.param([], _page([1]), [1], False, id="first-message"),
        pytest.param([1], _page([1, 2, 3]), [2, 3], False, id="two-new"),
        pytest.param(
            list(range(50)),
            _page(list(range(1, 51)), older=True),
            [50],
            False,
            id="one-scrolled-off",
        ),
        pytest.param([2, 3], _page([2, 1, 3]), [1], False, id="late-line-sorts-earlier"),
        pytest.param(
            list(range(50)), _page(list(range(50, 100)), older=True), [], True, id="all-replaced"
        ),
        pytest.param([1, 2, 3, 4], _page([3, 4]), [], True, id="a-clear-with-few-left"),
        pytest.param([1, 2, 3], _page([1, 3], older=True), [], True, id="one-in-the-middle-gone"),
        pytest.param([1, 2], _page([]), [], True, id="all-cleared"),
        pytest.param([1, 2], _page([1, 2]), [], False, id="unchanged"),
    ],
)
def test_compare(known, page, new, reload) -> None:
    change = compare([_id(n) for n in known], page)

    assert [row["hash"] for row in change.new] == [_id(n) for n in new]
    assert change.reload is reload
