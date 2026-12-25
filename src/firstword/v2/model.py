"""One MiniLM encoder with four outputs: category, kind, action, and the start and end of the topic."""
import torch, torch.nn as nn

class FirstwordV2(nn.Module):
    def __init__(self, encoder, n_categories, n_kinds, n_actions):
        super().__init__(); h = encoder.config.hidden_size
        self.enc, self.drop = encoder, nn.Dropout(0.1)
        self.category, self.kind, self.action, self.span = nn.Linear(h, n_categories), nn.Linear(h, n_kinds), nn.Linear(h, n_actions), nn.Linear(h, 2)
    def forward(self, ids, mask):
        h = self.enc(input_ids=ids, attention_mask=mask).last_hidden_state
        m = mask.unsqueeze(-1).float(); pooled = self.drop((h * m).sum(1) / m.sum(1).clamp(min=1))
        span = self.span(self.drop(h)).masked_fill(mask.unsqueeze(-1) == 0, -1e4)   # position 0, [CLS], means "no topic"
        return self.category(pooled), self.kind(pooled), self.action(pooled), span[..., 0], span[..., 1]
