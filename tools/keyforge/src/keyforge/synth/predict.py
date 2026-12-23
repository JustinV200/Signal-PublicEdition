"""Predicts per-character keystroke timings for a text with a loaded model bundle.

Tokenizes the text, runs the model, samples each character's DwellTime, FlightTime
and typing_speed from the predicted Gaussians, clamps them to physical bounds and
returns a DataFrame. Ported from KeyForge's synthesize.py; the math is unchanged.
"""

import contextlib

import numpy as np
import pandas as pd
import torch

from keyforge.config import FEATURE_BOUNDS, FEATURE_COLUMNS, MAX_TOKEN_LENGTH
from keyforge.synth.model import CHAR_VOCAB

# Model output order of the continuous features.
_FEATURES = ["DwellTime", "FlightTime", "typing_speed"]
# Floor for the predicted variance, so its square root is never NaN or zero.
_MIN_VARIANCE = 1e-8


def predict_keystrokes(text: str, bundle: dict) -> pd.DataFrame:
    """Predict keystroke timing features for every character in text.

    Args:
        text: Raw text; leading and trailing whitespace is stripped.
        bundle: The output of load_model.

    Returns:
        Columns char, prev_char, DwellTime, FlightTime, typing_speed (ms), one row per
        character, truncated to what MAX_TOKEN_LENGTH tokens cover. The first row's
        FlightTime is NaN (there's no previous key).

    Raises:
        TypeError: text isn't a str.
        ValueError: text is empty after stripping.
    """
    if not isinstance(text, str):
        raise TypeError(f"text must be str, got {type(text).__name__}")
    text = text.strip()
    if not text:
        raise ValueError("text is empty")

    device = bundle["device"]
    enc = bundle["tokenizer"](
        text,
        return_tensors="pt",
        truncation=True,
        padding="max_length",
        max_length=MAX_TOKEN_LENGTH,
        return_offsets_mapping=True,
    )
    token_to_char_idx, char_len = _char_to_token_map(enc["offset_mapping"].squeeze(0), len(text))
    char_ids = torch.tensor(
        [ord(ch) % CHAR_VOCAB for ch in text[:char_len]], dtype=torch.long, device=device
    ).unsqueeze(0)
    model_inputs = {k: enc[k].to(device) for k in ("input_ids", "attention_mask")}

    continuous = _sample_timings(
        bundle, model_inputs, token_to_char_idx.to(device).unsqueeze(0), char_ids
    )
    return _to_frame(continuous, text, char_len)


def _char_to_token_map(offset_mapping: torch.Tensor, text_len: int) -> tuple[torch.Tensor, int]:
    """For each covered character, the index of the token that covers it.

    Args:
        offset_mapping: [T_tok, 2] (start, end) character offsets per token.
        text_len: Length of the stripped text.

    Returns:
        (token index per character [T_char], T_char). T_char stops where truncation
        stopped covering the text.
    """
    char_len = min(text_len, int(offset_mapping[:, 1].max().item()))
    token_to_char_idx = torch.zeros(char_len, dtype=torch.long)
    for tok_idx in range(offset_mapping.shape[0]):
        start, end = (int(v) for v in offset_mapping[tok_idx].tolist())
        if start == end:  # special token (CLS, SEP, PAD)
            continue
        for c in range(start, min(end, char_len)):
            token_to_char_idx[c] = tok_idx
    return token_to_char_idx, char_len


def _sample_timings(bundle: dict, model_inputs: dict, token_to_char_idx, char_ids) -> torch.Tensor:
    """Run the model and sample N(mean, std) per character, in ms, clamped to bounds.

    Returns:
        float32 tensor [1, T_char, 3].
    """
    device = bundle["device"]
    cont_mean, cont_std = bundle["cont_mean"], bundle["cont_std"]
    # autocast only on CUDA; CPU autocast uses bfloat16 and clashes with the float32
    # LayerNorm params shipped in the checkpoint.
    amp_ctx = torch.amp.autocast("cuda") if device.type == "cuda" else contextlib.nullcontext()
    with torch.no_grad(), amp_ctx:
        # The model outputs STANDARDIZED mean and log-variance.
        mean_std, logvar_std = bundle["model"](
            token_to_char_idx=token_to_char_idx, char_ids=char_ids, **model_inputs
        )
        # Per-user affine calibration, trained in standardized space; only with an adapter.
        if bundle.get("a_mean") is not None and bundle.get("b_mean") is not None:
            mean_std = bundle["a_mean"] * mean_std + bundle["b_mean"]

        mean = mean_std * cont_std + cont_mean
        variance = torch.exp(logvar_std) * (cont_std**2)
        std = torch.sqrt(variance.clamp(min=_MIN_VARIANCE))
        continuous = torch.randn_like(mean) * std + mean

    continuous = continuous.float()
    # Physical constraints, matching the training data preprocessing.
    for idx, key in enumerate(_FEATURES):
        lo, hi = FEATURE_BOUNDS[key]
        continuous[:, :, idx] = torch.clamp(continuous[:, :, idx], min=lo, max=hi)
    return continuous


def _to_frame(continuous: torch.Tensor, text: str, char_len: int) -> pd.DataFrame:
    """The sampled timings as a DataFrame with each row's char and the char before it."""
    preds = continuous.cpu().numpy()[0][:char_len]
    if len(preds) > 0:
        preds[0, 1] = np.nan  # the first keystroke has no FlightTime

    df = pd.DataFrame(preds, columns=_FEATURES)
    chars = list(text[: len(df)])
    df.insert(0, "char", chars)
    df.insert(1, "prev_char", [""] + chars[:-1])
    return df[FEATURE_COLUMNS]
