"""KeyForge's model step: a skippable run step that calls `keyforge model download`."""

from signal_setup import registry


def test_model_step_downloads_and_can_be_skipped() -> None:
    step = registry.by_id("keyforge").step("model")
    assert step.kind == "run" and step.optional  # "I have my own" skips it
    assert step.argv[-4:-1] == ("keyforge", "model", "download")


def test_folder_is_chosen_before_the_download_and_own_model_counts_as_done() -> None:
    tool = registry.by_id("keyforge")
    ids = [step.id for step in tool.steps]
    assert ids.index("config") < ids.index("model")
    assert "--keep-existing" in tool.step("model").argv  # an own model there is done, not failed
