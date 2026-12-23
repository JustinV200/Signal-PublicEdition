"""POST /api/tools/analysis-chamber/cancel checks the run id, runs the CLI and records it."""

import pytest
from fakes.chamber_cli_kit import ChamberCli

PATH = "/api/tools/analysis-chamber/cancel"


@pytest.mark.parametrize(
    ("run", "exit_code", "status"),
    [("../x", 0, 400), ("-x", 0, 400), ("budget-3", 0, 200), ("budget-3", 1, 502)],
)
async def test_cancel_checks_the_run_id_and_records_it(pages, monkeypatch, run, exit_code, status):
    chamber = ChamberCli(monkeypatch, pages.folder / "chamber")
    (pages.folder / "chamber").mkdir()
    chamber.canned("cancel", exit_code=exit_code, stderr="analysis-chamber: no such run")

    response = await pages.post(PATH, {"run": run})

    assert response.status == status
    if status == 200:
        assert chamber.calls("cancel") == [["cancel", "budget-3"]]
        assert pages.activity("analysis-chamber")[0]["text"] == (
            "run budget-3 cancelled from this page"
        )
    else:
        assert not pages.activity("analysis-chamber")
    if status == 502:
        assert (await response.json())["error"] == "no such run"
