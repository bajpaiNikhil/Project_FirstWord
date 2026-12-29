"""Deterministic 100-slot pilot quota planner.

The planner enforces:
- category quotas (all 33 categories at least twice)
- exact action totals and action x kind splits
- allowed category-action pairs via a small max-flow assignment
- 70 English / 30 Hinglish slots, Hinglish modes 12/12/6
- noise profile mix 25/45/20/10 and follow-up subtypes 7/4/4
"""
from __future__ import annotations

import random
from collections import Counter, defaultdict
from dataclasses import dataclass

from firstword.v2.labels import ACTIONS, CATEGORIES, KINDS

from .rubric import (
    HINGLISH_MODES,
    HINGLISH_PERSONAS,
    PERSONAS,
    SITUATION_BANK,
    STYLES,
)

PILOT_TOTAL = 100

# Categories with 2 slots; math_reasoning gets 7 slots so all `solve` rows are pure calculations.
TWO_SLOT_CATEGORIES = {
    "file_analysis",
    "image_generation",
    "document_generation",
    "spirituality",
    "farming",
    "sports",
    "entertainment",
    "society",
    "ideas",
}
CATEGORY_QUOTAS = {
    c: 8
    if c == "general"
    else 4
    if c == "personal_support"
    else 7
    if c == "math_reasoning"
    else 2
    if c in TWO_SLOT_CATEGORIES
    else 3
    for c in CATEGORIES
}

# Non-general slots (92) split by action and kind. Greeting slots (8, category=general, action=none)
# are added separately, bringing total action none to 10 and total rows to 100.
ACTION_KIND_COUNTS = {
    "find": {"topic": 11, "unclear": 1},
    "explain": {"topic": 8, "follow_up": 2, "unclear": 2},
    "create": {"topic": 7, "follow_up": 3, "unclear": 2},
    "edit": {"topic": 3, "follow_up": 6, "unclear": 1},
    "summarize": {"topic": 8, "unclear": 1},
    "fix": {"topic": 7, "follow_up": 1, "unclear": 2},
    "suggest": {"topic": 7, "follow_up": 2, "unclear": 1},
    "solve": {"topic": 7},
    "do": {"topic": 7, "follow_up": 1},
    "none": {"topic": 2},
}
GREETING_SLOTS = 8

# Curated plausible category-action pairs. Every category allows only action classes that
# fit its LABEL_PROMPT.md definition; solve is confined to math_reasoning (calculations).
ALLOWED_ACTIONS = {
    "coding": {"fix", "create", "explain", "edit", "summarize", "suggest"},
    "math_reasoning": {"solve"},
    "concepts": {"explain", "summarize"},
    "writing": {"edit", "create", "summarize", "suggest"},
    "email_messages": {"create", "edit", "summarize", "suggest"},
    "file_analysis": {"summarize", "explain"},
    "creative": {"create", "edit", "suggest"},
    "ideas": {"suggest", "create"},
    "planning": {"create", "suggest", "do", "edit", "fix", "summarize"},
    "travel": {"find", "suggest", "create", "do", "edit"},
    "health": {"explain", "suggest", "find", "create", "fix", "do"},
    "personal_finance": {"find", "suggest", "explain", "create", "summarize", "fix"},
    "business_tax": {"find", "explain", "create", "edit", "summarize", "suggest", "fix"},
    "legal": {"explain", "create", "summarize", "suggest", "fix", "edit"},
    "career": {"suggest", "create", "edit", "explain", "find", "fix"},
    "study": {"create", "explain", "summarize", "edit", "find", "suggest", "fix"},
    "shopping": {"find", "suggest", "do"},
    "latest_info": {"find"},
    "food": {"find", "suggest", "create", "explain", "edit"},
    "personal_support": {"none", "suggest", "explain"},
    "data_sheets": {"create", "edit", "summarize", "explain", "find", "fix", "solve", "suggest"},
    "language": {"edit", "explain", "find", "create", "suggest"},
    "entertainment": {"find", "suggest", "explain", "summarize", "create", "do"},
    "tech_help": {"fix", "explain", "find", "suggest", "do"},
    "image_generation": {"create", "edit"},
    "document_generation": {"create", "edit"},
    "society": {"explain", "summarize", "suggest"},
    "spirituality": {"explain", "suggest", "create"},
    "sports": {"find", "explain", "suggest"},
    "farming": {"find", "suggest", "explain", "create", "summarize"},
    "my_account": {"find", "do", "fix", "explain", "suggest", "summarize"},
    "urgent": {"fix", "do", "find"},
}
ALLOWED_ACTIONS = {k: set(v) for k, v in ALLOWED_ACTIONS.items()}

# Special per-pair flow capacities (default is 2). `solve` fills math_reasoning,
# `find` can fill latest_info, and `personal_support` gets `none` twice.
FLOW_CAPACITIES = {
    ("solve", "math_reasoning"): 7,
    ("find", "latest_info"): 3,
    ("none", "personal_support"): 2,
}

NOISE_PROFILE_COUNTS = {"clean": 25, "light": 45, "typo": 20, "heavy": 10}
PAIR_SUBTYPE_COUNTS = {"hidden": 7, "change": 4, "detail": 4}
LANGUAGE_COUNTS = {"english": 70, "hinglish": 30}
HINGLISH_MODE_COUNTS = {"hindi_matrix": 12, "english_matrix": 12, "roman_hindi": 6}


@dataclass(frozen=True)
class Slot:
    id: str
    index: int
    category: str
    action: str
    kind: str
    language: str                  # "english" | "hinglish"
    hinglish_mode: str | None      # one of HINGLISH_MODES keys, or None
    persona: str
    style: str
    situation: str
    noise_profile: str             # clean | light | typo | heavy
    pair_subtype: str | None       # hidden | change | detail for follow_up, else None
    seed: int
    avoid_examples: tuple[str, ...] = ()


class _Edge:
    __slots__ = ("to", "rev", "cap", "cap0")

    def __init__(self, to: int, rev: int, cap: int):
        self.to, self.rev, self.cap, self.cap0 = to, rev, cap, cap


class _Dinic:
    def __init__(self, n: int):
        self.g: list[list[_Edge]] = [[] for _ in range(n)]

    def add(self, u: int, v: int, cap: int) -> _Edge:
        f = _Edge(v, len(self.g[v]), cap)
        r = _Edge(u, len(self.g[u]), 0)
        self.g[u].append(f)
        self.g[v].append(r)
        return f

    def max_flow(self, s: int, t: int) -> int:
        from collections import deque

        total = 0
        while True:
            level = [-1] * len(self.g)
            level[s] = 0
            q = deque([s])
            while q:
                u = q.popleft()
                for e in self.g[u]:
                    if e.cap > 0 and level[e.to] < 0:
                        level[e.to] = level[u] + 1
                        q.append(e.to)
            if level[t] < 0:
                return total
            it = [0] * len(self.g)

            def dfs(u: int, f: int) -> int:
                if u == t:
                    return f
                while it[u] < len(self.g[u]):
                    e = self.g[u][it[u]]
                    if e.cap > 0 and level[e.to] == level[u] + 1:
                        pushed = dfs(e.to, min(f, e.cap))
                        if pushed:
                            e.cap -= pushed
                            self.g[e.to][e.rev].cap += pushed
                            return pushed
                    it[u] += 1
                return 0

            while True:
                pushed = dfs(s, 10**9)
                if not pushed:
                    break
                total += pushed


def _validate_tables() -> None:
    assert set(CATEGORIES) == set(ALLOWED_ACTIONS) | {"general"}
    assert set(ALLOWED_ACTIONS) == {c for c in CATEGORIES if c != "general"}
    assert sum(CATEGORY_QUOTAS.values()) == PILOT_TOTAL, sum(CATEGORY_QUOTAS.values())
    assert sum(v for d in ACTION_KIND_COUNTS.values() for v in d.values()) == 92
    assert all(k in KINDS for d in ACTION_KIND_COUNTS.values() for k in d)
    assert set(ACTION_KIND_COUNTS) == set(ACTIONS)
    assert sum(NOISE_PROFILE_COUNTS.values()) == 100
    assert sum(PAIR_SUBTYPE_COUNTS.values()) == 15
    assert sum(LANGUAGE_COUNTS.values()) == 100
    assert sum(HINGLISH_MODE_COUNTS.values()) == 30
    assert set(SITUATION_BANK) == set(CATEGORIES)


def _assign_non_general(rng: random.Random) -> list[tuple[str, str, str]]:
    """Assign 92 (category, action, kind) slots using max flow + seeded kind ordering."""
    actions = list(ACTION_KIND_COUNTS)
    cats = [c for c in CATEGORIES if c != "general"]
    action_counts = {a: sum(d.values()) for a, d in ACTION_KIND_COUNTS.items()}
    assert sum(action_counts.values()) == sum(CATEGORY_QUOTAS[c] for c in cats) == 92

    S = 0
    A0 = 1
    C0 = A0 + len(actions)
    T = C0 + len(cats)
    flow = _Dinic(T + 1)
    for i, a in enumerate(actions):
        flow.add(S, A0 + i, action_counts[a])
    refs: dict[tuple[int, int], _Edge] = {}
    for i, a in enumerate(actions):
        for j, c in enumerate(cats):
            if a in ALLOWED_ACTIONS[c]:
                cap = FLOW_CAPACITIES.get((a, c), 2)
                refs[(i, j)] = flow.add(A0 + i, C0 + j, cap)
    for j, c in enumerate(cats):
        flow.add(C0 + j, T, CATEGORY_QUOTAS[c])

    got = flow.max_flow(S, T)
    if got != 92:
        raise RuntimeError(f"slot planner max-flow failed: {got}/92; adjust ALLOWED_ACTIONS")

    kinds_by_action = {
        a: [k for k, n in d.items() for _ in range(n)]
        for a, d in ACTION_KIND_COUNTS.items()
    }
    for a in actions:
        rng.shuffle(kinds_by_action[a])

    out: list[tuple[str, str, str]] = []
    for (i, j), e in refs.items():
        used = e.cap0 - e.cap
        if not used:
            continue
        a, c = actions[i], cats[j]
        for _ in range(used):
            if not kinds_by_action[a]:
                raise RuntimeError(f"kind supply exhausted for {a}/{c}")
            out.append((c, a, kinds_by_action[a].pop()))
    if any(kinds_by_action.values()):
        raise RuntimeError(f"unassigned kinds: {kinds_by_action}")
    counted = Counter(c for c, _, _ in out)
    if counted != Counter({c: CATEGORY_QUOTAS[c] for c in cats}):
        raise RuntimeError(f"category quota mismatch: {dict(counted)}")
    return out


def build_pilot_slots(seed: int = 13) -> list[Slot]:
    """Build the deterministic 100-slot pilot plan."""
    _validate_tables()
    rng = random.Random(seed)

    triples = _assign_non_general(rng)
    triples += [("general", "none", "greeting") for _ in range(GREETING_SLOTS)]
    assert len(triples) == PILOT_TOTAL
    rng.shuffle(triples)

    # Follow-up subtypes
    follow_idx = [i for i, (_, a, k) in enumerate(triples) if k == "follow_up"]
    assert len(follow_idx) == sum(PAIR_SUBTYPE_COUNTS.values()) == 15
    subtypes = [s for s, n in PAIR_SUBTYPE_COUNTS.items() for _ in range(n)]
    rng.shuffle(subtypes)
    pair_subtype = {i: s for i, s in zip(follow_idx, subtypes)}

    # Language / Hinglish modes: one Hinglish slot in 30 distinct categories.
    by_cat: dict[str, list[int]] = defaultdict(list)
    for i, (c, a, k) in enumerate(triples):
        by_cat[c].append(i)
    chosen_cats = rng.sample(list(CATEGORIES), k=sum(HINGLISH_MODE_COUNTS.values()))
    hinglish_idx = {rng.choice(by_cat[c]) for c in chosen_cats}
    assert len(hinglish_idx) == 30 and len({triples[i][0] for i in hinglish_idx}) == 30
    modes = [m for m, n in HINGLISH_MODE_COUNTS.items() for _ in range(n)]
    rng.shuffle(modes)
    hinglish_mode = {i: m for i, m in zip(sorted(hinglish_idx), modes)}

    # Noise profiles
    profiles = [p for p, n in NOISE_PROFILE_COUNTS.items() for _ in range(n)]
    rng.shuffle(profiles)
    assert len(profiles) == PILOT_TOTAL

    # Use a shuffled situation cycle in each category so repeated category slots
    # (e.g. 7 math_reasoning calculations) do not reuse the same scenario.
    situation_pool = {}
    for c in CATEGORIES:
        pool = list(SITUATION_BANK[c])
        rng.shuffle(pool)
        situation_pool[c] = pool

    slots: list[Slot] = []
    for i, (category, action, kind) in enumerate(triples):
        hinglish = i in hinglish_idx
        pool = situation_pool[category]
        situation = pool.pop(0) if pool else rng.choice(SITUATION_BANK[category])
        slots.append(
            Slot(
                id=f"syn{i + 1:03d}",
                index=i,
                category=category,
                action=action,
                kind=kind,
                language="hinglish" if hinglish else "english",
                hinglish_mode=hinglish_mode.get(i),
                persona=rng.choice(HINGLISH_PERSONAS if hinglish else PERSONAS),
                style=rng.choice(STYLES),
                situation=situation,
                noise_profile=profiles[i],
                pair_subtype=pair_subtype.get(i),
                seed=seed * 10000 + i * 131 + 7,
            )
        )
    validate_plan(slots)
    return slots


def validate_plan(slots: list[Slot]) -> None:
    if len(slots) != PILOT_TOTAL:
        raise ValueError(f"expected {PILOT_TOTAL} slots, got {len(slots)}")
    if len({s.id for s in slots}) != len(slots):
        raise ValueError("duplicate slot ids")
    cats = Counter(s.category for s in slots)
    if cats != Counter(CATEGORY_QUOTAS):
        raise ValueError(f"category quotas mismatch: {dict(cats)}")
    acts = Counter(s.action for s in slots)
    expected = {a: sum(d.values()) for a, d in ACTION_KIND_COUNTS.items()}
    expected["none"] += GREETING_SLOTS
    if acts != Counter(expected):
        raise ValueError(f"action quotas mismatch: {dict(acts)} vs {expected}")
    kinds = Counter(s.kind for s in slots)
    expected_kinds = Counter()
    for d in ACTION_KIND_COUNTS.values():
        expected_kinds.update(d)
    expected_kinds["greeting"] = GREETING_SLOTS
    if kinds != expected_kinds:
        raise ValueError(f"kind quotas mismatch: {dict(kinds)} vs {dict(expected_kinds)}")
    for s in slots:
        if s.action not in ACTIONS or s.kind not in KINDS or s.category not in CATEGORIES:
            raise ValueError(f"bad ontology values in {s}")
        if s.category == "general":
            if (s.kind, s.action) != ("greeting", "none"):
                raise ValueError(f"general slot must be greeting/none: {s}")
        else:
            if s.action not in ALLOWED_ACTIONS[s.category]:
                raise ValueError(f"disallowed category-action pair: {s.category}/{s.action}")
        if s.language == "hinglish":
            if s.hinglish_mode not in HINGLISH_MODES:
                raise ValueError(f"bad hinglish mode: {s}")
        else:
            if s.hinglish_mode is not None:
                raise ValueError(f"English slot has hinglish mode: {s}")
        if s.kind == "follow_up":
            if s.pair_subtype not in PAIR_SUBTYPE_COUNTS:
                raise ValueError(f"follow_up missing subtype: {s}")
        elif s.pair_subtype is not None:
            raise ValueError(f"non follow_up has subtype: {s}")
    if Counter(s.language for s in slots) != Counter(LANGUAGE_COUNTS):
        raise ValueError("language mix mismatch")
    if Counter(s.noise_profile for s in slots) != Counter(NOISE_PROFILE_COUNTS):
        raise ValueError("noise profile mix mismatch")


def slots_summary(slots: list[Slot]) -> dict[str, dict[str, int]]:
    """Small summary helper for tests/run metadata."""
    def cnt(attr: str) -> dict[str, int]:
        return dict(sorted(Counter(getattr(s, attr) for s in slots).items()))

    return {
        "category": cnt("category"),
        "action": cnt("action"),
        "kind": cnt("kind"),
        "language": cnt("language"),
        "hinglish_mode": dict(sorted(Counter(s.hinglish_mode for s in slots if s.hinglish_mode).items())),
        "noise_profile": cnt("noise_profile"),
        "pair_subtype": dict(sorted(Counter(s.pair_subtype for s in slots if s.pair_subtype).items())),
    }
