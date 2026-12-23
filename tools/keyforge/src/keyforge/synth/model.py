"""The DeBERTa multi-head network that predicts keystroke timing distributions from text.

Copied from KeyForge's TextToKeystrokeModelMultiHead.py. The layer names and sizes
must stay exactly as they are, or the trained checkpoint won't load into it.
"""

import torch
import torch.nn as nn
from transformers import AutoModel

# Size of the per-character identity embedding concatenated onto DeBERTa's output.
CHAR_EMBED_DIM = 32
# Characters are embedded by ord(char) % CHAR_VOCAB.
CHAR_VOCAB = 256


class TextToKeystrokeModelMultiHead(nn.Module):
    """DeBERTa-based model that predicts keystroke timing distributions from text.

    Architecture:
        1. A pretrained DeBERTa encoder maps token sequences to contextual embeddings.
        2. Token embeddings are expanded to character level via an index mapping.
        3. A shared backbone MLP projects embeddings to a lower dimension.
        4. Two parallel heads predict per-character mean and log-variance for each
           continuous feature (DwellTime, FlightTime, typing_speed).

    Args:
        base_model: HuggingFace model id for the encoder.
        num_continuous: Number of continuous features to predict.
    """

    def __init__(self, base_model: str, num_continuous: int = 3):
        super().__init__()
        self.encoder = AutoModel.from_pretrained(base_model)
        hidden = self.encoder.config.hidden_size

        # Explicit per-key signal (e.g. 'l' is always fast), indexed by ord(char) % 256.
        self.char_embed = nn.Embedding(CHAR_VOCAB, CHAR_EMBED_DIM)
        # Moderate init: enough to tell chars apart without dominating DeBERTa.
        nn.init.normal_(self.char_embed.weight, mean=0.0, std=0.05)

        self.backbone = nn.Sequential(
            nn.Linear(hidden + CHAR_EMBED_DIM, 768),
            nn.LayerNorm(768),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(768, 256),
            nn.ReLU(),
        )

        # Heteroscedastic regression heads: mean and log-variance (log for stability).
        self.mean_head = nn.Linear(256, num_continuous)
        self.logvar_head = nn.Linear(256, num_continuous)
        nn.init.normal_(self.logvar_head.weight, mean=0.0, std=0.1)
        nn.init.constant_(self.logvar_head.bias, 0.0)

    def forward(self, input_ids, attention_mask, token_to_char_idx=None, char_ids=None):
        """Run a forward pass.

        Args:
            input_ids: Token ids [B, T_tok].
            attention_mask: Attention mask [B, T_tok].
            token_to_char_idx: For each character, the token covering it [B, T_char].
                When given, token embeddings are expanded to character level.
            char_ids: ord(char) % 256 per character [B, T_char].

        Returns:
            (mean, logvar), each [B, T, num_continuous], T being T_char when the
            mapping is given, else T_tok.
        """
        encoded = self.encoder(input_ids=input_ids, attention_mask=attention_mask)
        hidden = encoded.last_hidden_state

        if token_to_char_idx is not None:
            hidden = self._expand_to_chars(hidden, token_to_char_idx)

        if char_ids is not None:
            hidden = torch.cat([hidden, self.char_embed(char_ids)], dim=-1)
        else:
            # Zero-pad the char embed dims so the backbone input size stays the same.
            pad = torch.zeros(
                *hidden.shape[:-1], CHAR_EMBED_DIM, device=hidden.device, dtype=hidden.dtype
            )
            hidden = torch.cat([hidden, pad], dim=-1)

        shared = self.backbone(hidden)
        return self.mean_head(shared), self.logvar_head(shared)

    def _expand_to_chars(self, token_embeds, token_to_char_idx):
        """Give each character the embedding of the subword token that covers it.

        Args:
            token_embeds: Encoder output [B, T_tok, hidden].
            token_to_char_idx: Covering token per character [B, T_char].

        Returns:
            Character embeddings [B, T_char, hidden].
        """
        safe_idx = token_to_char_idx.clamp(0, token_embeds.size(1) - 1)
        return torch.gather(
            token_embeds, 1, safe_idx.unsqueeze(-1).expand(-1, -1, token_embeds.size(-1))
        )
