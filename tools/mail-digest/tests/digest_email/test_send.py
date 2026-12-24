"""Tests for how the digest email is handed to `mail send-self`: files written, argv built.

run_hidden is faked, so no mail is ever sent.
"""

import pytest

from mail_digest.digest_email import DigestEmail, send
from mail_digest.digest_email.send import send_digest_email


@pytest.fixture
def sent(tmp_path, monkeypatch):
    """Fake run_hidden and the state files; the list of argvs the runner tried to send."""
    monkeypatch.setattr(send, "DIGEST_EMAIL_PATH", tmp_path / "digest-email.txt")
    monkeypatch.setattr(send, "DIGEST_EMAIL_HTML_PATH", tmp_path / "digest-email.html")
    argvs = []
    monkeypatch.setattr(send, "run_hidden", lambda name, argv, timeout: argvs.append(argv) or True)
    return argvs


def test_both_files_are_written_and_the_html_file_is_passed(sent, tmp_path):
    assert send_digest_email(DigestEmail("Signal digest 2026-12-23", "text\n", "<p>page</p>\n"))
    [argv] = sent
    assert argv[argv.index("--html-file") + 1] == str(tmp_path / "digest-email.html")
    assert argv[argv.index("--body-file") + 1] == str(tmp_path / "digest-email.txt")
    assert (tmp_path / "digest-email.html").read_text(encoding="utf-8") == "<p>page</p>\n"
    assert "send-self" in argv and not any(arg.startswith("--to") for arg in argv)


def test_without_html_only_the_plain_text_goes_and_an_old_page_is_never_sent(sent, tmp_path):
    (tmp_path / "digest-email.html").write_text("<p>yesterday</p>", encoding="utf-8")
    assert send_digest_email(DigestEmail("Signal digest 2026-12-23", "text\n"))
    [argv] = sent
    assert "--html-file" not in argv
