"""Join code parsing and generation."""

import pytest

from signal_rooms.pairing import PairingError, new_code, parse_code

GOOD = ("ABCDE", "FGH2K3")


@pytest.mark.parametrize(
    "typed",
    ["ABCDE-FGH2K3", "abcde-fgh2k3", "ABCDEFGH2K3", " abcde  fgh2k3 ", "ABCDE-FGH2K3\n"],
)
def test_parse_code_accepts_typing_variants(typed: str) -> None:
    code = parse_code(typed)
    assert (code.public, code.secret) == GOOD
    assert code.text == "ABCDE-FGH2K3"


def test_parse_code_maps_lookalikes() -> None:
    # O is 0, I and L are 1.
    assert parse_code("OILOI-LOILOI").text == "01101-101101"


@pytest.mark.parametrize(
    "typed", ["ABCDE-FGH2KU", "ABCDE-FGH2K", "ABCDE-FGH2K33", "ABCDE-FGH!K3", "", "ABCDE_FGH2K3"]
)
def test_parse_code_refuses_bad_codes(typed: str) -> None:
    with pytest.raises(PairingError) as refused:
        parse_code(typed)
    assert refused.value.reason == "format"


def test_new_code_round_trips_and_is_random() -> None:
    codes = [new_code() for _ in range(50)]
    assert all(parse_code(code.text) == code for code in codes)
    assert len({code.text for code in codes}) == 50
