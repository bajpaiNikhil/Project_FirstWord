"""Shared constants and helpers: seed, device pick, LM Studio client."""
import os, random
SEED = 13
LM_URL = os.environ.get("LM_URL", "http://localhost:1234/v1")
TEACHER = "qwen/qwen3.5-9b"
TEMPERATURE = 0.9

def seed_all(seed: int = SEED):
    import numpy as np, torch
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)

def pick_device() -> str:
    import torch
    if torch.cuda.is_available(): return "cuda"
    if torch.backends.mps.is_available(): return "mps"
    return "cpu"

def client():
    from openai import OpenAI
    return OpenAI(base_url=LM_URL, api_key="lm-studio")


def message_text(msg) -> str:
    """LM Studio quirk (qwen3.5-9b + json_schema): the JSON arrives in
    `reasoning_content` and `content` is empty. Prefer content, fall back."""
    if msg.content and msg.content.strip():
        return msg.content
    extra = msg.model_extra or {}
    return extra.get("reasoning_content") or extra.get("reasoning") or ""
