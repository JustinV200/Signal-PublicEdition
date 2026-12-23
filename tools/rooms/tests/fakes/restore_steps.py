"""Steps the restore hold tests share: marking, copying and restoring an install's room."""

import shutil
from pathlib import Path

MARKER = "restore-hold.json"


def mark(node) -> None:
    (node.install.state_dir / MARKER).write_text('{"v": 1}', encoding="utf-8")


def restart(cluster, name: str) -> None:
    """The next daemon start: the rooms are read from disk again, nothing is remembered."""
    node = cluster[name]
    node.engine.rooms._rooms.clear()
    node.engine.rooms.reload()


def snapshot(cluster, name: str, into: Path) -> None:
    node = cluster[name]
    shutil.copytree(node.install.state_dir, into / "state")
    shutil.copytree(node.room.folder, into / "folder")


def restore(cluster, name: str, copy: Path) -> None:
    """Put a copy back the way backup does: the marker first, then the files."""
    node = cluster[name]
    folder = Path(node.room.folder)
    cluster.offline(name)
    shutil.rmtree(node.install.state_dir)
    shutil.rmtree(folder)
    node.install.state_dir.mkdir()
    mark(node)
    shutil.copytree(copy / "state", node.install.state_dir, dirs_exist_ok=True)
    shutil.copytree(copy / "folder", folder)
    restart(cluster, name)
    cluster.online(name)


def pull(cluster, name: str, peer: str):
    return cluster[name].engine.pull(cluster.room_id, cluster[peer].signer.node)


def is_held(cluster, name: str = "a") -> bool:
    return cluster[name].engine.is_held(cluster.room_id)


def number(cluster, name: str, item: str) -> int:
    return cluster[name].room.items.store.get(item).body["aseq"]


def code_fields(cluster, tag: str) -> dict:
    return {"code": tag * 32, "expires": cluster.log.now + 3600, "pass_key": "1" * 64}
