"""Which wanted files the disks have room for, the 5 GB reserve counted over all of them.

Part of files/transfer. Every file offered will take up what it still lacks, and placing one takes a
copy of it beside its part. So the running total of bytes still to fetch plus the largest copy must
stay free. Files already started go first.
"""

from pathlib import Path

from signal_rooms.files.transfer.disk import has_space
from signal_rooms.files.transfer.fetch import Want
from signal_rooms.files.transfer.place import NO_SPACE


def within_space(
    needed: list[tuple[Want, Path]], state_dir: Path
) -> tuple[list[Want], list[tuple[Want, str]]]:
    """(the wants to fetch, those that must wait with why). `needed` pairs each want with its
    room folder. A want whose part is already whole is in neither: only its copy is counted."""
    started, fresh, refused = [], [], []
    largest = 0
    for want, folder in needed:
        try:
            held = want.parts.have(want.sha256, want.size)
        except OSError as error:
            refused.append((want, f"disk problem: {error.strerror}"))
            continue
        if held == want.size:
            largest = max(largest, want.size)
        else:
            (started if held else fresh).append((want.size - held, want, folder))
    wants, total = [], 0
    for group in (started, fresh):
        for lacking, want, folder in sorted(group, key=lambda entry: entry[0]):
            need = total + lacking + max(largest, want.size)
            try:
                fits = all(has_space(place, need) for place in (state_dir, folder))
            except OSError as error:
                refused.append((want, f"disk problem: {error.strerror}"))
                continue
            if not fits:
                refused.append((want, NO_SPACE))
                continue
            wants.append(want)
            total, largest = total + lacking, max(largest, want.size)
    return wants, refused
