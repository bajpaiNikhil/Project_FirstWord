import json, re
from firstword.openers import *

INTENTS = json.load(open("data/clinc/intents.json"))

def test_all_150_intents_mapped_exactly_once():
    assert set(INTENT_TO_GROUP) == set(INTENTS)
    assert len(INTENTS) == 151 and len(INTENT_TO_GROUP) == 151  # 150 in-scope + oos

def test_group_count_and_openers():
    assert 15 <= len(GROUPS) <= 25
    for g in GROUPS: assert 3 <= len(OPENERS[g]) <= 5, g
    assert GROUPS[-1] == FALLBACK and INTENT_TO_GROUP["oos"] == FALLBACK

def test_every_fallback_intent_justified():
    fb = {i for i, g in INTENT_TO_GROUP.items() if g == FALLBACK}
    assert fb == set(FALLBACK_JUSTIFICATION)

def test_openers_assert_no_facts():
    bad = re.compile(r"\b(your \w+ (is|are)|you have|you've|\d)\b|\d", re.I)
    for g, os_ in OPENERS.items():
        for o in os_: assert not bad.search(o), (g, o)
