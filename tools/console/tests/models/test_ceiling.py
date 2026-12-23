"""The model ceiling pick: an index writes model-ceiling.json; bad picks and bad files are handled.

Every path is under tmp_path, never the real tools/console/.state/.
"""

import pytest
from conftest import tmp_model_files

from signal_console.models import PickError, apply_pick
from signal_console.models.snapshot import models_state


@pytest.mark.parametrize(("index", "highest"), [(0, None), (2, "sonnet"), (4, "fable")])
def test_ceiling_pick_writes_the_file(tmp_path, index, highest):
    files = tmp_model_files(tmp_path)

    apply_pick(files, "agents", "ceiling", index)

    assert files.ceiling.exists()
    assert models_state(files)["agents"] == {"ceiling": highest, "unreadable": False}


@pytest.mark.parametrize(
    ("target", "field", "index"),
    [("agents", "model", 1), ("agents", "ceiling", 5), ("orchestrator", "ceiling", 1)],
)
def test_bad_ceiling_picks_are_refused(tmp_path, target, field, index):
    files = tmp_model_files(tmp_path)

    with pytest.raises(PickError):
        apply_pick(files, target, field, index)

    assert not files.ceiling.exists()


def test_unreadable_ceiling_file_reads_as_sonnet(tmp_path):
    files = tmp_model_files(tmp_path)
    files.ceiling.write_text("not json")

    assert models_state(files)["agents"] == {"ceiling": "sonnet", "unreadable": True}
