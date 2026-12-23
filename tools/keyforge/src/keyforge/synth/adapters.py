"""Per-user personalization adapters: <users dir>/<name>/adapter.pt, made by fine-tuning.

An adapter replaces the model's char_embed and adds an affine calibration that
predict_keystrokes applies in standardized space.
"""

from pathlib import Path

import torch

ADAPTER_FILE = "adapter.pt"


def list_users(users_dir: Path) -> list[str]:
    """Sorted names of the users in users_dir that have an adapter.pt; [] if it's missing."""
    if not users_dir.is_dir():
        return []
    return sorted(p.name for p in users_dir.iterdir() if (p / ADAPTER_FILE).is_file())


def apply_user_adapter(bundle: dict, adapter_path: Path) -> dict:
    """Load a user's adapter into the bundle, in place.

    Args:
        bundle: The output of load_model.
        adapter_path: The user's adapter.pt.

    Returns:
        The same bundle.

    Raises:
        OSError, KeyError, RuntimeError: The adapter can't be read or doesn't fit the model.
    """
    device = bundle["device"]
    adapter = torch.load(adapter_path, map_location=device, weights_only=True)
    bundle["model"].char_embed.load_state_dict(adapter["char_embed"])
    bundle["a_mean"] = adapter["a_mean"].to(device)
    bundle["b_mean"] = adapter["b_mean"].to(device)
    bundle["user_name"] = adapter.get("user_name")
    return bundle


def clear_user_adapter(bundle: dict) -> dict:
    """Revert the bundle to the base (non-personalized) model, in place; returns it."""
    bundle["model"].char_embed.load_state_dict(bundle["base_char_embed"])
    bundle["a_mean"] = None
    bundle["b_mean"] = None
    bundle["user_name"] = None
    return bundle
