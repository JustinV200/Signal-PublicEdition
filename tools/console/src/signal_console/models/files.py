"""`ModelFiles`: every file the model strip reads or writes, passed in so tests use tmp copies."""

from dataclasses import dataclass
from pathlib import Path

from signal_console.paths import (
    CEILING_FILE_NAME,
    LOCAL_SETTINGS_PATH,
    MODEL_RANKING_PATH,
    MODEL_SETTINGS_FILE,
    MODELS_LOCK_FILE,
    SETTINGS_BACKUP_FILE,
)


@dataclass(frozen=True)
class ModelFiles:
    """Where the model picks live.

    Attributes:
        settings: .claude/settings.local.json (the orchestrator's next-session pick).
        backup: Its copy from before the console's last write.
        lock: Held while a pick is written, so two clicks can't interleave.
        ceiling: model-ceiling.json, the highest model agents may use. The tools' readers
            resolve the main checkout's tools/console/.state/, which is `state_dir` when the
            console runs from main.
        choices: model-settings.json, what Settings > Models picks; beside the ceiling.
        ranking: refdocs/model-ranking.md, the reviewer tiers.
    """

    settings: Path
    backup: Path
    lock: Path
    ceiling: Path
    choices: Path
    ranking: Path

    @classmethod
    def for_repo(cls, state_dir: Path) -> "ModelFiles":
        """The real files: the repo's settings, the rest in `state_dir`."""
        return cls(
            settings=LOCAL_SETTINGS_PATH,
            backup=state_dir / SETTINGS_BACKUP_FILE,
            lock=state_dir / MODELS_LOCK_FILE,
            ceiling=state_dir / CEILING_FILE_NAME,
            choices=state_dir / MODEL_SETTINGS_FILE,
            ranking=MODEL_RANKING_PATH,
        )
