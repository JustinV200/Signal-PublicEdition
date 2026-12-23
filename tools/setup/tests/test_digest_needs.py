"""The mail digest needs the mail tool only; Voice is an extra it reads aloud with."""

from signal_setup import registry


def test_mail_digest_does_not_need_voice():
    tool = next(t for t in registry.load() if t.id == "mail-digest")
    assert tool.needs == ("mail",)
