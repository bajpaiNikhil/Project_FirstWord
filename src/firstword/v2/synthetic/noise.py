"""Deterministic human-like surface noise layer.

The writer produces semantic text; this module adds realistic surface variation:
- keyboard slips (neighbour substitution, deletion, insertion, transposition)
- Hinglish romanisation variants
- casing / punctuation / apostrophe style
- chat abbreviations and occasional fillers / emoji

Noise is applied before blind labelling so topic spans are copied from the final text.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass

from .rubric import HINGLISH_VARIANTS, SERIOUS_CATEGORIES

_KEYBOARD_ROWS = ["qwertyuiop", "asdfghjkl", "zxcvbnm"]


def _build_neighbors() -> dict[str, tuple[str, ...]]:
    out: dict[str, tuple[str, ...]] = {}
    for ri, row in enumerate(_KEYBOARD_ROWS):
        for i, ch in enumerate(row):
            ns: set[str] = set()
            if i > 0:
                ns.add(row[i - 1])
            if i + 1 < len(row):
                ns.add(row[i + 1])
            for rj in (ri - 1, ri + 1):
                if 0 <= rj < len(_KEYBOARD_ROWS):
                    other = _KEYBOARD_ROWS[rj]
                    for j in (i - 1, i, i + 1):
                        if 0 <= j < len(other):
                            ns.add(other[j])
            ns.discard(ch)
            out[ch] = tuple(sorted(ns))
    return out


KEY_NEIGHBORS = _build_neighbors()
POINTER_WORDS = {
    "it", "its", "this", "that", "these", "those", "them", "they",
    "one", "ones", "the", "his", "her", "more", "again",
}
ABBREVIATIONS = {
    "you": "u",
    "your": "ur",
    "please": "pls",
    "thanks": "thx",
    "thank you": "thx",
    "because": "coz",
    "people": "ppl",
    "message": "msg",
    "tomorrow": "tmrw",
    "as soon as possible": "asap",
    "i don't know": "idk",
}
PREFIXES = ["hey ", "so ", "please ", "wait "]
HINGLISH_PREFIXES = ["yaar ", "bhai ", "please ", "hey "]
EMOJIS = ["🙂", "😅", "🤔", "😭", "🔥", "❤️", "👍", "😊", "🙏"]


@dataclass(frozen=True)
class NoiseResult:
    text: str
    ops: tuple[str, ...]


def _clean_spaces(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _typo_word(word: str, rng: random.Random) -> tuple[str, str | None]:
    if len(word) < 2:
        return word, None
    lower = word.lower()
    weights = [45, 20, 20, 15]
    ops = ["replace", "delete", "insert", "transpose"]
    for _ in range(12):
        op = rng.choices(ops, weights=weights, k=1)[0]
        if op == "replace":
            i = rng.randrange(len(lower))
            neighbors = KEY_NEIGHBORS.get(lower[i])
            if not neighbors:
                continue
            cand = lower[:i] + rng.choice(neighbors) + lower[i + 1:]
        elif op == "delete":
            if len(lower) < 3:
                continue
            i = rng.randrange(len(lower))
            cand = lower[:i] + lower[i + 1:]
        elif op == "insert":
            i = rng.randrange(len(lower) + 1)
            anchor = lower[min(i, len(lower) - 1)]
            neighbors = KEY_NEIGHBORS.get(anchor)
            if not neighbors:
                continue
            cand = lower[:i] + rng.choice(neighbors) + lower[i:]
        else:  # transpose
            i = rng.randrange(len(lower) - 1)
            if lower[i] == lower[i + 1]:
                continue
            cand = lower[:i] + lower[i + 1] + lower[i] + lower[i + 2:]
        if cand and cand != lower and cand.isalpha():
            return cand, op
    return word, None


def inject_typo(text: str, rng: random.Random, *, allow_pointers: bool = True) -> tuple[str, str | None]:
    """Mistype one word. Includes small pointing words (it/this/that), per NIGHT_LOG Step 16."""
    matches = [m for m in re.finditer(r"[A-Za-z]+", text) if len(m.group()) >= 2]
    if not matches:
        return text, None
    pointer_matches = [m for m in matches if m.group().lower() in POINTER_WORDS]
    if allow_pointers and pointer_matches and rng.random() < 0.35:
        first = rng.choice(pointer_matches)
        order = [first] + [m for m in matches if m is not first]
    else:
        order = rng.sample(matches, len(matches))
    for m in order:
        cand, op = _typo_word(m.group(), rng)
        if op is not None:
            return text[: m.start()] + cand + text[m.end():], op
    return text, None


def hinglish_variant(text: str, rng: random.Random) -> tuple[str, str | None]:
    """Replace one canonical Hinglish token with a realistic romanisation variant."""
    tokens = list(re.finditer(r"[A-Za-z]+", text))
    candidates: list[tuple[re.Match[str], str, list[str]]] = []
    for m in tokens:
        key = m.group().lower()
        variants = [v for v in HINGLISH_VARIANTS.get(key, []) if v.lower() != key]
        if variants:
            candidates.append((m, key, variants))
    if not candidates:
        return text, None
    m, key, variants = rng.choice(candidates)
    variant = rng.choice(variants)
    return text[: m.start()] + variant + text[m.end():], f"hinglish_variant:{key}->{variant}"


def _apply_abbreviation(text: str, rng: random.Random, prob: float) -> tuple[str, str | None]:
    if rng.random() >= prob:
        return text, None
    items = sorted(ABBREVIATIONS.items(), key=lambda kv: -len(kv[0]))
    available = []
    for src, dst in items:
        pattern = re.compile(rf"(?<!\w){re.escape(src)}(?!\w)", re.I)
        m = pattern.search(text)
        if m:
            available.append((src, dst, pattern, m))
    if not available:
        return text, None
    src, dst, pattern, _ = rng.choice(available)
    new_text, n = pattern.subn(dst, text, count=1)
    if n and new_text != text:
        return new_text, f"abbrev:{src}->{dst}"
    return text, None


def _matching(matches: list[re.Match[str]], start: int, end: int) -> bool:
    return any(not (m.end() <= start or m.start() >= end) for m in matches)


def apply_noise(
    text: str,
    *,
    seed: int,
    profile: str,
    hinglish: bool = False,
    category: str = "",
    attempt: int = 0,
) -> NoiseResult:
    """Apply a deterministic noise profile to one message.

    Profiles: clean | light | typo | heavy.
    """
    rng = random.Random(seed + attempt * 100_000)
    text = _clean_spaces(text)
    if profile == "clean":
        return NoiseResult(text, ())
    if profile not in ("light", "typo", "heavy"):
        raise ValueError(f"unknown noise profile: {profile!r}")

    ops: list[str] = []
    heavy = profile == "heavy"
    has_typo_profile = profile in ("typo", "heavy")

    # 1. Hinglish romanisation variant (dominant non-keyboard variance for Hinglish).
    if hinglish and rng.random() < (0.55 if heavy else 0.35 if profile == "light" else 0.45):
        text, op = hinglish_variant(text, rng)
        if op:
            ops.append(op)

    # 2. Casing
    if rng.random() < (0.5 if heavy else 0.32):
        lowered = text.lower()
        if lowered != text:
            text = lowered
            ops.append("lowercase")

    # 3. Apostrophes
    if "'" in text and rng.random() < 0.35:
        text2 = text.replace("'", "")
        if text2 != text:
            text = text2
            ops.append("drop_apostrophe")

    # 4. Chat abbreviations
    text, op = _apply_abbreviation(text, rng, 0.45 if heavy else 0.28)
    if op:
        ops.append(op)

    # 5. Keyboard typos (typo/heavy profiles only).
    typo_count = 0
    if has_typo_profile:
        typo_count = 2 if heavy else 1
        for _ in range(typo_count):
            text, op = inject_typo(text, rng)
            if op:
                ops.append(f"typo:{op}")

    # 6. Terminal punctuation drop
    if rng.random() < (0.55 if heavy else 0.35):
        stripped = re.sub(r"[.!?…]+$", "", text).rstrip()
        if stripped != text:
            text = stripped
            ops.append("drop_terminal_punctuation")

    # 7. Optional filler prefix
    if rng.random() < (0.22 if heavy else 0.14):
        prefix = rng.choice(HINGLISH_PREFIXES if hinglish else PREFIXES)
        if not text.lower().startswith(prefix.strip().lower()):
            text = prefix + text
            ops.append(f"prefix:{prefix.strip()}")

    # 8. Optional emoji (not for serious categories)
    emoji_prob = 0.0 if category in SERIOUS_CATEGORIES else (0.28 if heavy else 0.16)
    if emoji_prob and rng.random() < emoji_prob:
        emoji = rng.choice(EMOJIS)
        text = text.rstrip() + " " + emoji
        ops.append(f"emoji:{emoji}")

    return NoiseResult(_clean_spaces(text), tuple(ops))


def has_typo_op(noise_ops: tuple[str, ...] | list[str]) -> bool:
    return any(op.startswith("typo:") for op in noise_ops)


def has_hinglish_variant_op(noise_ops: tuple[str, ...] | list[str]) -> bool:
    return any(op.startswith("hinglish_variant:") for op in noise_ops)
