import numpy as np
from firstword.clean import normalise, bad_reason, key
from firstword.evaluate import outcomes, GRID, FB, URG
from firstword.openers import GROUPS, GROUP_INDEX

def test_normalise():
    assert normalise('  "How   many days?"  ') == "How many days?"
    assert normalise("1. check my balance") == "check my balance"
    assert normalise("- ‘it’s’ fine") == "'it's' fine" or normalise("- ‘it’s’ fine").startswith("'it'")

def test_bad_reason():
    assert bad_reason("") == "empty"
    assert bad_reason("tell me about 你好") == "non-latin"
    assert bad_reason("hi [Name], my balance?") == "placeholder"
    assert bad_reason("???") == "no-word"
    assert bad_reason("Dear Sir,\nplease\nthanks\nBest regards") == "email-shaped"
    assert bad_reason("pto_balance please") == "intent-name-leak"
    assert bad_reason("what is my balance") is None
    assert bad_reason("café menu") is None          # accents are Latin

def test_key_ignores_case_and_punct():
    assert key("What's my  balance?") == key("whats my balance")

def test_grid_is_rounded():
    assert all(c == round(c, 2) for c in GRID) and 0.3 in GRID

def _P(rows):
    P = np.zeros((len(rows), len(GROUPS)))
    for i, (g, conf) in enumerate(rows):
        P[i] = (1 - conf) / (len(GROUPS) - 1); P[i, GROUP_INDEX[g]] = conf
    return P

def test_outcomes_definitions():
    u, bal, fb = "urgent_security", "account_lookup", "fallback"
    # msgs: right-specific, wrong-specific, low-confidence (generic), oos routed specific (bad), oos -> fallback, urgent missed as casual
    P = _P([(bal, .9), (bal, .9), (bal, .4), (bal, .95), (fb, .9), (bal, .9)])
    y = np.array([GROUP_INDEX[g] for g in [bal, "leave", bal, fb, fb, u]])
    oos = np.array([False, False, False, True, True, False])
    d = outcomes(P, y, oos, 0.5)
    assert d["bad_rate"] == 3 / 6                       # wrong-specific: #2, oos-specific #4, urgent->casual #6
    assert d["coverage"] == 3 / 4                       # in-scope: #1,#2,#3,#6 -> specific for 1,2,6
    assert d["oos_recall"] == 0.5
    assert d["urgent_casual_or_wrong"] == 1 and d["urgent_recall_any"] == 0
