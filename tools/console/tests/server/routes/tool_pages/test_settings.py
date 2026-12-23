"""POST /api/tools/<tool>/settings runs `setup config --set` once and passes its JSON through."""

import pytest

PATH = "/api/tools/analysis-chamber/settings"
SET_ARG = "--set=max_parallel_runs=4"


@pytest.mark.parametrize(
    ("answer", "exit_code", "saved"),
    [
        ({"set": ["max_parallel_runs"], "errors": {}, "reruns": {}}, 0, ["max_parallel_runs"]),
        ({"set": [], "errors": {"max_parallel_runs": "must be 1-10"}}, 1, []),
    ],
)
async def test_save_runs_config_set_and_passes_the_cli_json_through(
    pages, answer, exit_code, saved
):
    pages.canned("config", answer, exit_code=exit_code)

    response = await pages.post(PATH, {"values": {"max_parallel_runs": "4"}})

    assert response.status == 200 and await response.json() == answer
    assert pages.calls("config") == [["config", "analysis-chamber", SET_ARG]]
    assert [r["text"] for r in pages.activity("analysis-chamber")] == [
        f"Settings: {setting} → 4" for setting in saved
    ]


@pytest.mark.parametrize(
    ("body", "locked", "status"),
    [
        ({}, False, 400),
        ({"values": {"-x": "1"}}, False, 400),
        ({"values": {"max_parallel_runs": 4}}, False, 400),
        ({"values": {"max_parallel_runs": "4"}}, True, 409),
    ],
)
async def test_save_refuses_a_bad_body_and_reports_busy(pages, body, locked, status):
    runner = pages.console.services.setup
    if locked:
        await runner._lock.acquire()  # another exclusive setup command is running
    try:
        response = await pages.post(PATH, body)
    finally:
        if locked:
            runner._lock.release()

    assert response.status == status and pages.calls("config") == []
