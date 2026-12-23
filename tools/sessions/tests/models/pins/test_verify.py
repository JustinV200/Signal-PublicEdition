"""Finding and checking a model's file, against a fake `lms` and small made-up files."""

import asyncio
import json
import os
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from support.fake_lms import FakeStudio
from support.local_kinds import LmStudio, Ollama
from support.openai_server import StandIn
from support.pinning import HERETIC, pin, require, use

from claude_sessions.models import ModelRefused, load_choices, parse_ref
from claude_sessions.models.pins import CantCheck, build_pin, hashing, lm_studio, locate, verify

pytestmark = pytest.mark.asyncio

MAIN, PROJECTOR = "m.gguf", "mmproj-m.gguf"
DATA = Path(__file__).parents[2] / "data" / "lms-ls.json"


@pytest.fixture
def studio(tmp_path: Path, monkeypatch) -> FakeStudio:
    verify._verified.clear()
    return FakeStudio(tmp_path, monkeypatch)


@pytest.fixture
def server(studio: FakeStudio) -> Iterator[StandIn]:
    with StandIn([HERETIC, "example"], kind=LmStudio(studio.fields)) as stand_in:
        yield stand_in


async def test_pin_then_run_then_refuse_a_changed_file(model_settings, studio, server) -> None:
    folder = studio.add(HERETIC, {MAIN: 40, PROJECTOR: 8})

    entry = await pin(model_settings, server.url)

    assert [file["path"] for file in entry["files"]] == [
        f"someone/r/{MAIN}",
        f"someone/r/{PROJECTOR}",
    ]
    assert (entry["server"], entry["uploader"], entry["normal"]) == (
        "lm_studio",
        "someone",
        "local/example",
    )
    await require(model_settings, server.url, entry)
    # Only touched: hashed again, same hash, runs.
    os.utime(folder / MAIN, ns=(1, 1))
    await require(model_settings, server.url, entry)
    (folder / MAIN).write_bytes(b"GGUF" + b"y" * 36)
    with pytest.raises(CantCheck, match="changed since you approved it"):
        await require(model_settings, server.url, entry)


async def test_an_unchanged_file_is_not_hashed(model_settings, studio, server, monkeypatch) -> None:
    studio.add(HERETIC, {MAIN: 40})
    entry = await pin(model_settings, server.url)

    async def never(file):
        raise AssertionError("hashed")

    monkeypatch.setattr(verify, "sha256_of", never)
    await require(model_settings, server.url, entry)


async def test_unpaired_model_can_be_pinned(model_settings, studio, server) -> None:
    studio.add(HERETIC, {MAIN: 40})

    entry = await pin(model_settings, server.url, listed=())

    assert entry["normal"] is None
    await require(model_settings, server.url, entry)


async def test_sizes_must_add_up(model_settings, studio, server) -> None:
    folder = studio.add(HERETIC, {MAIN: 40, PROJECTOR: 8})
    (folder / "mmproj-other.gguf").write_bytes(b"GGUFmore")

    with pytest.raises(CantCheck, match="Keep one projector file"):
        await pin(model_settings, server.url)
    (folder / "mmproj-other.gguf").unlink()
    (folder / PROJECTOR).unlink()
    with pytest.raises(CantCheck):
        await pin(model_settings, server.url)


async def test_every_part_of_a_split_model_is_pinned(model_settings, studio, server) -> None:
    parts = {"m-00001-of-00002.gguf": 20, "m-00002-of-00002.gguf": 12}
    folder = studio.add(HERETIC, parts)

    entry = await pin(model_settings, server.url)

    assert len(entry["files"]) == 2
    (folder / "m-00002-of-00002.gguf").unlink()
    with pytest.raises(CantCheck):
        await require(model_settings, server.url, entry)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("publisher", "other"),
        ("architecture", "other"),
        ("maxContextLength", 1),
        ("deviceIdentifier", "another-pc"),
        ("path", "someone/../../x.gguf"),
        ("modelKey", "nothing"),
        ("quantization", None),
    ],
)
async def test_a_row_that_differs_refuses(model_settings, studio, server, key, value) -> None:
    studio.add(HERETIC, {MAIN: 40})
    studio.rows[0][key] = value
    studio.write()

    with pytest.raises(CantCheck):
        await pin(model_settings, server.url)


async def test_a_file_that_is_not_gguf_refuses(model_settings, studio, server) -> None:
    folder = studio.add(HERETIC, {MAIN: 40})
    (folder / MAIN).write_bytes(b"x" * 40)

    with pytest.raises(CantCheck):
        await pin(model_settings, server.url)


async def test_another_file_loaded_under_this_id_refuses(model_settings, studio) -> None:
    studio.add(HERETIC, {MAIN: 40})
    studio.loaded([{"identifier": HERETIC, "path": "someone/else/x.gguf"}])
    kind = LmStudio({HERETIC: studio.fields[HERETIC] | {"state": "loaded"}})

    with StandIn([HERETIC], kind=kind) as server, pytest.raises(CantCheck):
        await pin(model_settings, server.url)


@pytest.mark.parametrize("copies", [0, 2])
async def test_loaded_needs_exactly_one_ps_row(model_settings, studio, copies) -> None:
    studio.add(HERETIC, {MAIN: 40})
    studio.loaded([{"identifier": HERETIC, "path": f"someone/r/{MAIN}"}] * copies)
    kind = LmStudio({HERETIC: studio.fields[HERETIC] | {"state": "loaded"}})
    refused = pytest.raises(CantCheck, match="Unload it in LM Studio")

    with StandIn([HERETIC], kind=kind) as server, refused:
        await pin(model_settings, server.url)


async def test_abliterated_path_under_normal_name_refused(model_settings, studio, server) -> None:
    studio.add("example", {MAIN: 40}, repo="Qwen-Abliterated-GGUF")
    use(model_settings, server.url)
    ref = parse_ref("local/example")

    with pytest.raises(CantCheck, match="abliterated file under a normal name"):
        await verify.require_pinned(ref, load_choices())
    with pytest.raises(CantCheck, match="abliterated file under a normal name"):
        await build_pin(ref, load_choices(), ["example"])


async def test_a_normal_model_is_never_hashed_or_blocked(model_settings, studio, server) -> None:
    use(model_settings, server.url)  # `lms` lists nothing, so its file can't be found.

    await verify.require_pinned(parse_ref("local/example"), load_choices())


async def test_unverifiable_server_refused(model_settings) -> None:
    refused = pytest.raises(CantCheck, match="can't check this model's file")
    with StandIn([HERETIC]) as server, refused:  # Plain OpenAI, as vLLM is: no digest or path.
        await pin(model_settings, server.url)
    with pytest.raises(CantCheck):
        await pin(model_settings, "http://127.0.0.1:1")
    with pytest.raises(ModelRefused):
        locate("http://example.com:80", HERETIC)


async def test_no_pin_is_refused_before_anything_is_asked(model_settings) -> None:
    with StandIn([HERETIC]) as server:
        use(model_settings, server.url)
        with pytest.raises(CantCheck, match="isn't pinned"):
            await verify.require_pinned(parse_ref(f"local/{HERETIC}"), load_choices())
        assert server.requests == []


async def test_ollama_is_checked_by_its_digest(model_settings) -> None:
    name = "hf.co/maker/example-heretic:q4"
    with StandIn([name], kind=Ollama()) as server:
        entry = await pin(model_settings, server.url, name, listed=())
        assert (entry["uploader"], entry["digest"], entry["files"]) == (
            "maker",
            f"digest-{name}",
            [],
        )
        await require(model_settings, server.url, entry, name)
        with pytest.raises(CantCheck, match="changed since"):
            await require(model_settings, server.url, entry | {"digest": "other"}, name)


async def test_llama_cpp_pins_the_file_props_names(model_settings, tmp_path: Path) -> None:
    file = tmp_path / "gguf" / "q.gguf"
    file.parent.mkdir()
    file.write_bytes(b"GGUF1234")
    with StandIn([HERETIC]) as server:
        server.replies["/props"] = (200, {}, json.dumps({"model_path": str(file)}).encode())
        entry = await pin(model_settings, server.url)

        assert (entry["server"], entry["uploader"]) == ("llama_cpp", "")
        await require(model_settings, server.url, entry | {"uploader": "typed"})
        vision = {"model_path": str(file), "modalities": {"vision": True}}
        server.replies["/props"] = (200, {}, json.dumps(vision).encode())
        with pytest.raises(CantCheck):
            await pin(model_settings, server.url)


async def test_hashing_is_stopped_with_its_caller(tmp_path: Path, monkeypatch) -> None:
    started, stopped = threading.Event(), threading.Event()

    def slow(file, stop):
        started.set()
        stop.wait(5)
        stopped.set()
        return ""

    monkeypatch.setattr(hashing, "_hash", slow)
    task = asyncio.create_task(hashing.sha256_of(tmp_path / "x"))
    await asyncio.to_thread(started.wait, 5)

    task.cancel()  # The event loop is free while the thread works.

    assert await asyncio.to_thread(stopped.wait, 5)


async def test_lms_output_has_the_fields_read() -> None:
    """tests/data/lms-ls.json has the shape of `lms ls --json`, with invented models."""
    rows = json.loads(DATA.read_text(encoding="utf-8"))
    for row in rows:
        entry = {
            "id": row["modelKey"],
            "publisher": row["publisher"],
            "arch": row["architecture"],
            "quantization": row["quantization"]["name"],
            "max_context_length": row["maxContextLength"],
            "compatibility_type": row["format"],
        }
        assert lm_studio._only_row(rows, entry) is row
        assert row["path"].split("/")[0] == row["publisher"] and row["sizeBytes"] > 0
