"""Tests for mail_digest.steps.brief_log: the brief CLI call."""

from mail_digest.steps import log_heads_up


def test_a_heads_up_is_one_capped_brief_cli_call_and_a_failure_is_false():
    calls = []

    def run(name, argv, timeout_s):
        calls.append(argv)
        return False

    assert log_heads_up("T" * 200, "-line one\nline two " + "x" * 700, run=run) is False

    [argv] = calls
    title, detail, source = argv[-3:]
    assert argv[argv.index("brief", argv.index("--no-sync")) :][:3] == ["brief", "log", "heads_up"]
    assert len(title) == 140
    # --detail=... so text starting with "-" isn't read as a flag.
    assert detail.startswith("--detail=-line one line two ") and len(detail) == 609
    assert source == "--source=mail-digest"


def test_text_from_the_mail_is_marked_untrusted():
    calls = []
    log_heads_up("Due soon", "", run=lambda name, argv, s: calls.append(argv), untrusted=True)
    assert calls[0][-1] == "--untrusted"
