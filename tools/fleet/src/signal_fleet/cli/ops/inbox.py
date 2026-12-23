"""Where the new PC puts what the old one sends: files into staging, secrets into their tools."""

from typing import BinaryIO

from signal_fleet import tools
from signal_fleet.cli.ops.new import Receiving
from signal_fleet.move import Entry


class NewInbox:
    """`signal_fleet.link.Inbox` over this PC."""

    def __init__(self, ops: Receiving) -> None:
        self.ops = ops

    def store(self, entry: Entry, body: BinaryIO) -> bool:
        return self.ops.staging().store(entry, body)

    def store_bundle(self, n: int, body: BinaryIO, size: int) -> bool:
        return self.ops.staging().store_bundle(n, body, size)

    def receive_rooms(self, payload: bytes) -> None:
        ctx = self.ops.ctx
        ctx.say("Receiving the rooms identity (not used until the old PC lets go)...")
        tools.receive_rooms(ctx.paths.repo_root, ctx.run, payload)

    def receive_accounts(self, payload: bytes) -> None:
        ctx = self.ops.ctx
        sites = tools.import_logins(ctx.paths.repo_root, ctx.run, payload, ctx.ask, ctx.say)
        self.ops.keep_sites(sites)
