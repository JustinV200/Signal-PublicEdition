"""The jobs contract: wait for a run, never end one, and who applies afterwards."""

import json

import pytest
from support.fake_machine import FakePc, Task, make_paths

from signal_fleet.errors import FleetError, StillRunning
from signal_fleet.machine import (
    OLD_PC_LIMIT_S,
    Machine,
    clear_job_claim,
    jobs_let_go,
    let_go_of_jobs,
)
from signal_fleet.machine.windows_tasks import WindowsSwitches


@pytest.mark.parametrize(
    "going, limit_s, set_up, refused, polls",
    [
        ([True, True, False], OLD_PC_LIMIT_S, True, None, 2),
        ([True, False], 0, True, "a job run is going on", 0),
        ([False], 0, True, None, 0),
        ([True], OLD_PC_LIMIT_S, False, None, 0),
        ([True], OLD_PC_LIMIT_S, True, "still going", OLD_PC_LIMIT_S // 10),
        (["no json here"], OLD_PC_LIMIT_S, True, "can't tell", 0),
        (['{"going": "false"}'], OLD_PC_LIMIT_S, True, "can't tell", 0),
        (['{"words": "idle"}'], 0, True, "can't tell", 0),
    ],
)
def test_waits_for_a_job_run(tmp_path, going, limit_s, set_up, refused, polls):
    pc = FakePc(make_paths(tmp_path, *(["jobhunt"] if set_up else [])))
    pc.tasks["Signal rooms daemon"] = Task("rooms")
    pc.going = list(going)
    slept = []
    machine = Machine(
        pc.paths,
        job_limit_s=limit_s,
        switches=WindowsSwitches(pc.paths, pc.run),
        run=pc.run,
        ports=(),
        sleep=slept.append,
    )

    if refused:
        with pytest.raises(StillRunning, match=refused):
            machine.turn_off()
        assert pc.calls == []  # nothing was switched off
    else:
        machine.turn_off()
        assert pc.on() == set()
        machine.release_locks()
    assert len(slept) == polls


@pytest.mark.parametrize("before", ['{"v":1,"machine":"this-pc"}', None, "no .state", "garbage"])
def test_jobs_let_go(tmp_path, before):
    paths = make_paths(tmp_path)
    runner = paths.repo_root / "tools" / "jobhunt" / ".state" / "runner.json"
    if before != "no .state":
        runner.parent.mkdir(parents=True)
    if before and before != "no .state":
        runner.write_text(before)
    assert not jobs_let_go(paths)

    let_go_of_jobs(paths)

    assert json.loads(runner.read_bytes()) == {"v": 1, "machine": None}
    assert jobs_let_go(paths)
    clear_job_claim(paths)
    clear_job_claim(paths)
    assert not runner.exists()


def test_a_job_claim_that_cant_be_written_or_deleted_stops(tmp_path):
    paths = make_paths(tmp_path)
    (paths.repo_root / "tools" / "jobhunt" / ".state" / "runner.json" / "x").mkdir(parents=True)

    with pytest.raises(FleetError):
        let_go_of_jobs(paths)
    with pytest.raises(FleetError):
        clear_job_claim(paths)
