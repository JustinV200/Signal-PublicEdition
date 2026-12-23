"""The three helper commands: their flags, and the refusal on Windows."""

import argparse
import sys

import pytest

from jobhunt_tool.cli.helper_commands import add_helper_parsers
from jobhunt_tool.errors import Refused


def parse(*argv: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    add_helper_parsers(parser.add_subparsers())
    return parser.parse_args(list(argv))


@pytest.mark.parametrize(
    "argv",
    [
        ("account", "-Hosts"),
        ("scan-boards", "-Boards", "b.csv", "-Locations", "remote"),
        ("tailor-resume", "-List"),
    ],
)
def test_each_helper_refuses_on_windows(monkeypatch, argv):
    monkeypatch.setattr(sys, "platform", "win32")
    args = parse(*argv)
    with pytest.raises(Refused, match=r"use the \.ps1 script"):
        args.run(args)


def test_tailoring_without_a_spec_and_name_is_refused(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    args = parse("tailor-resume", "-Spec", "edits.json")
    with pytest.raises(Refused, match="-Name"):
        args.run(args)
