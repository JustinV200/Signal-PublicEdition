"""Which processes are ended on Windows: only those proven to be a task's, one by one."""

from support.fake_machine import FakePc, Task, make_paths

from signal_fleet.machine.windows_tasks import WindowsSwitches

CONHOST = "C:\\bin\\conhost.exe"


def pc_with_rooms(tmp_path) -> FakePc:
    pc = FakePc(make_paths(tmp_path))
    pc.tasks["Signal rooms daemon"] = Task("rooms", running=True)
    pc.add_chain("rooms", 100)
    return pc


def test_a_tasks_whole_chain_ends_and_nothing_else(tmp_path):
    pc = pc_with_rooms(tmp_path)
    repo = pc.paths.repo_root
    script = "-File C:\\rc\\run-rc.ps1"
    pc.tasks["Signal Claude Remote Control"] = Task(
        None, running=True, program=CONHOST, arguments=f"--headless powershell.exe {script}"
    )
    pc.add_process(200, 4, CONHOST, f'"conhost.exe" --headless powershell.exe {script}')
    pc.add_process(201, 200, "C:\\ps\\powershell.exe", f"powershell.exe {script}")
    # Not proven: a child with other arguments, another uvw, an MCP server, a reused pid.
    pc.add_process(202, 201, "C:\\bin\\claude.exe", "claude.exe remote-control --name x")
    pc.add_process(300, 4, "C:\\bin\\uvw.exe", "uvw.exe run --project C:\\other pythonw -m x")
    mcp = f"{repo}\\tools\\rooms\\.venv\\Scripts\\rooms.exe"
    pc.add_process(301, 4, mcp, f'"{mcp}" mcp')
    pc.add_process(50, 103, "C:\\py\\pythonw.exe", "pythonw.exe -m signal_rooms daemon")

    WindowsSwitches(pc.paths, pc.run).all_off()

    assert pc.pids() == {50, 202, 300, 301}


def test_a_chain_whose_launcher_died_is_still_found(tmp_path):
    pc = pc_with_rooms(tmp_path)
    pc.processes = [p for p in pc.processes if p["pid"] >= 102]  # uvw and uv are gone
    switches = WindowsSwitches(pc.paths, pc.run)
    pc.tasks["Signal rooms daemon"].enabled = pc.tasks["Signal rooms daemon"].running = False

    assert [left for left in switches.still_on() if "PID 102" in left]
    switches.all_off()

    assert pc.pids() == set()


def test_a_pid_taken_over_since_the_proof_is_left_alone(tmp_path):
    pc = pc_with_rooms(tmp_path)

    def run(argv, **options):
        if "Stop-Process" in argv[-1]:  # between the look and the kill, 100 becomes another
            pc.processes[0] = {**pc.processes[0], "created": 999}
        return pc.run(argv, **options)

    WindowsSwitches(pc.paths, run).all_off()

    assert pc.pids() == {100}
