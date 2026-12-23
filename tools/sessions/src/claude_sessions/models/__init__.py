"""Public API of claude_sessions.models: model references, settings, ranking, rules and roles.

parse_ref(text) reads a model string; load_choices() the owner's settings; read_ranking(path)
the tier table. check_launch(launch, read_inputs()) is the one gate every model passes.
launch_model(asked, is_manager) and cap_for_launch(model) return a Capped (the model to
start with, and the words when the ceiling changed it); cap_claude(model) is the ceiling
alone. load_role_models() reads models.toml into RoleModels; ceiling_words() names the
ceiling for prompts; cap_model_command(prompt) caps a "/model <name>" prompt at the ceiling.
pick(job, size, prefer, inputs) chooses a job's model (the picks subpackage);
label(ref) is a model's name in words.
"""

from claude_sessions.models.choices import ModelChoices, has_other_sources, load_choices
from claude_sessions.models.model_ceiling import Capped
from claude_sessions.models.model_command import cap_model_command
from claude_sessions.models.picks import NothingAllowed, Pick, PickInputs, label, pick
from claude_sessions.models.ranking import Ranking, read_ranking
from claude_sessions.models.ref import (
    MAX_MODEL_CHARS,
    ModelRef,
    ModelRefused,
    Source,
    parse_ref,
    source_of,
)
from claude_sessions.models.role_models import (
    Launched,
    RoleModels,
    cap_claude,
    cap_for_launch,
    ceiling_words,
    is_ceiling_readable,
    launch_model,
    load_role_models,
)
from claude_sessions.models.rules import (
    REVIEW_WAITS_WORDS,
    Launch,
    RuleInputs,
    builder_strength,
    check_launch,
    check_review,
    read_inputs,
    review_tier,
)

__all__ = [
    "MAX_MODEL_CHARS",
    "REVIEW_WAITS_WORDS",
    "builder_strength",
    "check_review",
    "has_other_sources",
    "review_tier",
    "Capped",
    "Launch",
    "ModelChoices",
    "ModelRef",
    "ModelRefused",
    "NothingAllowed",
    "Pick",
    "PickInputs",
    "Ranking",
    "RoleModels",
    "RuleInputs",
    "Source",
    "cap_claude",
    "cap_for_launch",
    "cap_model_command",
    "ceiling_words",
    "check_launch",
    "is_ceiling_readable",
    "label",
    "Launched",
    "launch_model",
    "load_choices",
    "load_role_models",
    "parse_ref",
    "pick",
    "read_inputs",
    "read_ranking",
    "source_of",
]
