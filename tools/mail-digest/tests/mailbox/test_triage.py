"""Tests for mail_digest.mailbox.triage: reading [triage] and applying it to gathered mail."""

import pytest

from mail_digest.mailbox import GatheredMail, Triage, apply_triage, load_triage
from mail_digest.mailbox.triage import sender_address

GOOD = (
    'skip_senders = ["News@Shop.example.net", "@promo.example.net", "not an address", 5]\n'
    'always_senders = ["@school.example.edu", "@promo.example.net"]\n'
)


@pytest.mark.parametrize(
    ("text", "skip", "always"),
    [
        (
            "[triage]\n" + GOOD,
            {"news@shop.example.net"},
            {"@school.example.edu", "@promo.example.net"},
        ),
        (None, set(), set()),
        ("[triage\n", set(), set()),
        ('[triage]\nskip_senders = "x@y.example.net"\n', set(), set()),
    ],
)
def test_load_triage_keeps_only_addresses_and_domains(tmp_path, text, skip, always) -> None:
    path = tmp_path / "mail-digest.toml"
    if text is not None:
        path.write_text(text, encoding="utf-8")
    triage = load_triage(path)
    assert (set(triage.skip), set(triage.always)) == (skip, always)


@pytest.mark.parametrize(
    ("from_field", "expected"),
    [
        ("Shop, Inc <d@p.example.net>", "d@p.example.net"),
        ("a@b.example.com <d@p.example.net>", "d@p.example.net"),
        ('"x@evil.example.com" <d@p.example.net>', "d@p.example.net"),
        # Two angle addresses are ambiguous: fail safe.
        ("Bob <d@p.example.net> <e@evil.example.com>", ""),
        (
            "<untrusted_email_content>Shop, Inc <D@P.example.net></untrusted_email_content>",
            "d@p.example.net",
        ),
        (None, ""),
    ],
)
def test_sender_address(from_field, expected) -> None:
    assert sender_address(from_field) == expected


def _message(sender: str | None, name: str) -> dict:
    wrapped = f"<untrusted_email_content>{sender}</untrusted_email_content>"
    return {"id": name} if sender is None else {"id": name, "from": wrapped}


def test_apply_triage_drops_skipped_and_marks_always() -> None:
    messages = [
        _message("Shop <deals@mail.promo.example.net>", "sub"),
        _message("x@notpromo.example.net", "lookalike"),
        _message('"prof@school.example.edu" <evil@spoof.example.net>', "spoof"),
        _message("Prof <PROF@school.example.edu>", "prof"),
        _message(None, "nofrom"),
    ]
    mail = GatheredMail(messages={"a": messages}, completed=("a",), problems=())
    triage = Triage(
        skip=frozenset({"@promo.example.net"}), always=frozenset({"prof@school.example.edu"})
    )
    result, removed = apply_triage(mail, triage)
    kept = {m["id"]: m for m in result.messages["a"]}
    assert removed == 1
    assert set(kept) == {"lookalike", "spoof", "prof", "nofrom"}
    assert kept["prof"]["owner_rule"] == "always"
    assert all("owner_rule" not in kept[k] for k in ("lookalike", "spoof", "nofrom"))
    assert result.completed == ("a",)
    assert len(mail.messages["a"]) == 5 and "owner_rule" not in messages[3]
