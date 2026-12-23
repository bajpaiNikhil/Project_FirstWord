"""Rule 2: no seed or prompt text may have char-3-gram Jaccard >= 0.4 with any CLINC val/test query."""
import json
from firstword.prompts import SPECS, SYSTEM, STYLES, SUBTOPIC_PROMPT, NEAR_MISS, FIXED_SUBTOPICS
from firstword.text import ngrams3, jaccard

def _load(split): return [json.loads(l)["text"] for l in open(f"data/clinc/{split}.jsonl")]

def prompt_strings():
    for k, (d, seeds) in SPECS.items():
        yield k, d
        for s in seeds: yield k, s
    for k, v in FIXED_SUBTOPICS.items():
        for t in v: yield "fixed_subtopic:" + k, t
    yield "system", SYSTEM
    yield "subtopic_prompt", SUBTOPIC_PROMPT
    for k, v in STYLES.items(): yield "style:" + k, v
    for i, (a, b, f) in enumerate(NEAR_MISS): yield f"near_miss:{a}", f

def test_near_miss_never_names_lookalike():
    for a, b, focus in NEAR_MISS:
        assert a in SPECS and b in SPECS
        for token in (b, b.replace("_", " ")):
            assert token not in focus.lower(), (a, b, focus)

def test_all_intents_have_spec():
    names = json.load(open("data/clinc/intents.json"))
    assert set(SPECS) == set(names)
    assert all(len(s) == 3 for _, s in SPECS.values())

def test_no_seed_or_prompt_leaks_val_test():
    ref = [(q, ngrams3(q)) for q in _load("val") + _load("test")]
    worst = []
    for k, text in prompt_strings():
        g = ngrams3(text)
        j = max(jaccard(g, rg) for _, rg in ref)
        if j >= 0.4: worst.append((round(j, 2), k, text))  # never print the CLINC query
    assert not worst, "\n".join(map(str, sorted(worst, reverse=True)))
