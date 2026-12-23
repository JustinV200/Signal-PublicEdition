"""The samples' sent-mail cleanup, and the README's intro."""

from collections.abc import Callable
from pathlib import Path

from signal_setup.samples.sent_mail import own_text

RepoFile = Callable[[str], Path]  # the conftest `repo_file` fixture


def test_own_text_drops_quotes_and_wrapper() -> None:
    body = (
        "<untrusted_email_content>Sounds good, see you then.\n> earlier line\n\n"
        "On Mon, Jan 1, 2026 at 9:00 AM Someone <a@b.c> wrote:\n"
        "> quoted</untrusted_email_content>"
    )
    assert own_text(body) == "Sounds good, see you then."


def test_readme_starts_with_the_intro(repo_file: RepoFile) -> None:
    from signal_setup.intro import intro_text

    assert intro_text() in repo_file("README.md").read_text("utf-8")
