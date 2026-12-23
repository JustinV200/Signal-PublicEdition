"""Loads the tokenizer, the trained checkpoint and its standardization stats, once.

Separate from predict so the slow DeBERTa load can happen once at startup and be
reused for every prediction.
"""

import json
from collections import OrderedDict

import torch
from transformers import AutoTokenizer

from keyforge.config import BASE_MODEL, NUM_CONTINUOUS, Settings
from keyforge.synth.model import TextToKeystrokeModelMultiHead

# nn.DataParallel checkpoints prefix every key with this.
_DATAPARALLEL_PREFIX = "module."


def _strip_dataparallel_prefix(state_dict):
    """Remove the module. prefix nn.DataParallel adds to checkpoint keys."""
    if not any(k.startswith(_DATAPARALLEL_PREFIX) for k in state_dict):
        return state_dict
    cleaned = OrderedDict()
    for key, value in state_dict.items():
        cleaned[key.removeprefix(_DATAPARALLEL_PREFIX)] = value
    return cleaned


def load_model(settings: Settings, device: torch.device | None = None) -> dict:
    """Load the tokenizer, model and standardization stats.

    Pass the returned bundle to predict_keystrokes so DeBERTa isn't reloaded per call.

    Args:
        settings: Where the model files are.
        device: Torch device; None picks CUDA when available, else CPU.

    Returns:
        The bundle: tokenizer, model, cont_mean, cont_std, device, base_char_embed
        (to revert a user adapter), and a_mean/b_mean/user_name (None = base model).

    Raises:
        ModelFilesMissing: best_model.pt or cont_stats.json isn't there.
    """
    settings.require_model_files()
    if device is None:
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL)
    model = TextToKeystrokeModelMultiHead(BASE_MODEL, NUM_CONTINUOUS).to(device)

    checkpoint = torch.load(settings.checkpoint_path, map_location=device, weights_only=True)
    # strict=False as in the original: the checkpoint may carry or lack extra keys.
    model.load_state_dict(_strip_dataparallel_prefix(checkpoint), strict=False)
    model.eval()

    stats = json.loads(settings.stats_path.read_text(encoding="utf-8"))

    return {
        "tokenizer": tokenizer,
        "model": model,
        "cont_mean": torch.tensor(stats["mean"], device=device),
        "cont_std": torch.tensor(stats["std"], device=device),
        "device": device,
        # Snapshot of the base char_embed, to revert after a user adapter.
        "base_char_embed": {
            k: v.detach().clone() for k, v in model.char_embed.state_dict().items()
        },
        # Active per-user calibration, applied in standardized space. None = base model.
        "a_mean": None,
        "b_mean": None,
        "user_name": None,
    }
