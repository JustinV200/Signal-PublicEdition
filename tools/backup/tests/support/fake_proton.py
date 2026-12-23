"""A stand-in for the Proton Drive CLI 0.9.0, over a folder. It never talks to Proton.

Built from the plan's notes on the real CLI, which has not been run. FAKE_PROTON_HOME holds
`drive/` (with `my-files/` and `trash/`), `calls.log` and `control.json`:

- "fail_call": n           the nth call fails
- "signed_out": true
- "fail_commands": [...]   these commands exit 1 and do nothing
- "land_then_fail": true   uploads arrive, and the CLI still says it failed
- "drop": true             uploads exit 0 and lose the first file
- "cut": true              uploads exit 0 and cut the first file short
- "unknown_listing": true  listings have another shape
- "short_listing": true    listings leave out every second entry
- "short_downloads": n      the first n downloads arrive cut in half, and the CLI says fine
- "hang": true             nothing answers
- "expired": true          a session error in words the backup doesn't know
- "unreadable_name": true  the first entry's name can't be decrypted
- "plain_names": true      names are plain strings

The trash keeps files of one name side by side (`config`, `config~2`), lists each by its name,
and `delete /trash/<name>` takes the oldest: the worst the real one could do. Every entry has a
`uid` made of its place; a trashed one has the `parentUid` it had, kept in trash-parents.json.
"""

import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

HOME = Path(os.environ.get("FAKE_PROTON_HOME", "."))


class Failed(Exception):
    """The command exits 1 with this as its last line."""


def local(remote: str) -> Path:
    return HOME / "drive" / remote.strip("/")


def summary(done: int, skipped: int, failures: list[dict]) -> None:
    print(
        json.dumps(
            {
                "transferredItems": done,
                "transferredBytes": 0,
                "skippedItems": skipped,
                "failedItems": len(failures),
                "failures": failures,
            }
        )
    )
    if failures:
        raise Failed("some items failed")


def calls_of(command: str) -> int:
    log = (HOME / "calls.log").read_text(encoding="utf-8").splitlines()
    return sum(json.loads(line)[1] == command for line in log)


def trashed(name: str) -> Path:
    """Where a newly trashed file goes: beside any others of its name."""
    path, number = local("/trash") / name, 2
    while path.exists():
        path, number = local("/trash") / f"{name}~{number}", number + 1
    return path


def uid_of(path: Path) -> str:
    return "uid:" + path.relative_to(HOME / "drive").as_posix()


def trash_parents() -> dict[str, str]:
    record = HOME / "trash-parents.json"
    return json.loads(record.read_text(encoding="utf-8")) if record.exists() else {}


def oldest(name: str) -> Path:
    same = [p for p in local("/trash").iterdir() if re.sub(r"~\d+$", "", p.name) == name]
    if not same:
        raise Failed("not found")
    return min(same, key=lambda path: (len(path.name), path.name))


def transfer(sources: list[Path], folder: Path, control: dict, is_upload: bool) -> None:
    if not folder.is_dir():
        raise Failed("Folder not found")
    done, skipped, failures = 0, 0, []
    for index, source in enumerate(sources):
        target = folder / source.name
        if not source.is_file():
            failures.append({"name": source.name, "error": "not found"})
        elif target.exists():
            skipped += 1
        elif is_upload and index == 0 and control.get("drop"):
            done += 1
        else:
            data = source.read_bytes()
            short = not is_upload and calls_of("download") <= control.get("short_downloads", 0)
            if short or (is_upload and index == 0 and control.get("cut")):
                data = data[: len(data) // 2]
            target.write_bytes(data)
            done += 1
    if is_upload and control.get("land_then_fail"):
        failures.append({"name": sources[0].name, "error": "the connection dropped"})
    summary(done, skipped, failures)


def listing(folder: Path, only: str, control: dict) -> None:
    if not folder.is_dir():
        raise Failed("Folder not found")
    entries = []
    for index, path in enumerate(sorted(folder.iterdir())):
        kind = "folder" if path.is_dir() else "file"
        if (only and kind != only) or (control.get("short_listing") and index % 2):
            continue
        name = path.name if control.get("plain_names") else {"ok": True, "value": path.name}
        if index == 0 and control.get("unreadable_name"):
            name = {"ok": False, "error": "could not decrypt"}
        entry: dict = {"type": kind, "name": name, "uid": uid_of(path)}
        if folder == local("/trash"):
            if isinstance(name, str):
                entry["name"] = re.sub(r"~\d+$", "", name)
            else:
                name["value"] = re.sub(r"~\d+$", "", path.name)
            if path.name in trash_parents():
                entry["parentUid"] = trash_parents()[path.name]
        if kind == "file":
            entry["activeRevision"] = {"claimedSize": path.stat().st_size}
        entries.append(entry)
    if control.get("unknown_listing"):
        entries = [{"title": "x", "bytes": 1}]
    print(json.dumps(entries))


def run(command: str, args: list[str], control: dict) -> None:
    if command == "list":
        options = args[1:]
        assert options[-1] == "--json", options
        only = options[1] if options[0] == "--type" else ""
        listing(local(args[0]), only, control)
    elif command == "upload":
        assert args[-4:] == ["-f", "skip", "-t", "--json"], args
        transfer([Path(p) for p in args[:-5]], local(args[-5]), control, is_upload=True)
    elif command == "download":
        assert args[-3:] == ["-f", "skip", "--json"], args
        transfer([local(p) for p in args[:-4]], Path(args[-4]), control, is_upload=False)
    elif command == "create-folder":
        parent, name = args
        if not local(parent).is_dir() or (local(parent) / name).exists():
            raise Failed("could not create the folder")
        (local(parent) / name).mkdir()
    elif command == "trash":
        for remote in args:
            if not local(remote).exists():
                raise Failed("not found")
            target = trashed(local(remote).name)
            record = {**trash_parents(), target.name: uid_of(local(remote).parent)}
            (HOME / "trash-parents.json").write_text(json.dumps(record), encoding="utf-8")
            shutil.move(local(remote), target)
    elif command == "delete":
        assert all(remote.startswith("/trash/") for remote in args), "delete only works there"
        found = [oldest(local(remote).name) for remote in args]
        for path in found:  # nothing goes unless every name was found
            record = trash_parents()
            record.pop(path.name, None)
            (HOME / "trash-parents.json").write_text(json.dumps(record), encoding="utf-8")
            path.unlink()
    else:
        raise AssertionError(f"the backup must not run {command}")


def main(argv: list[str]) -> int:
    control_file = HOME / "control.json"
    control = json.loads(control_file.read_text()) if control_file.exists() else {}
    with (HOME / "calls.log").open("a", encoding="utf-8") as log:
        log.write(json.dumps(argv) + "\n")
    calls = len((HOME / "calls.log").read_text(encoding="utf-8").splitlines())
    try:
        assert argv[0] == "filesystem", argv
        assert os.environ.get("PROTON_DRIVE_LOG_LEVEL") == "WARNING"
        if control.get("hang"):
            time.sleep(8)
        if control.get("expired"):
            raise Failed("Session expired, please authenticate again")
        if control.get("signed_out"):
            raise Failed("You need to login first")
        if control.get("fail_call") == calls or argv[1] in control.get("fail_commands", []):
            raise Failed("network error")
        run(argv[1], argv[2:], control)
    except Failed as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
