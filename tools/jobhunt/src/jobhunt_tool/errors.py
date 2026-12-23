"""Errors shared by the CLI and the contract actions."""


class Refused(ValueError):
    """A command was refused; the CLI prints the words and exits 1."""
