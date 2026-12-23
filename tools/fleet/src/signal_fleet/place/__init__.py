"""Putting what arrived in its place on the new PC.

Public API of signal_fleet.place.
"""

from signal_fleet.place.configs import config_stays_behind
from signal_fleet.place.envfile import MergedEnv, merge_env
from signal_fleet.place.everything import place_all
from signal_fleet.place.files import place_files
from signal_fleet.place.prepare import prepare
from signal_fleet.place.prepared import Prepared, RepoPlan, Step, load_prepared
from signal_fleet.place.repos import place_repo, prepare_repo
from signal_fleet.place.translate import (
    Translated,
    map_path,
    path_pairs,
    project_folder,
    translate_json,
)

__all__ = [
    "MergedEnv",
    "Prepared",
    "RepoPlan",
    "Step",
    "Translated",
    "config_stays_behind",
    "load_prepared",
    "map_path",
    "merge_env",
    "path_pairs",
    "place_all",
    "place_files",
    "place_repo",
    "prepare",
    "prepare_repo",
    "project_folder",
    "translate_json",
]
