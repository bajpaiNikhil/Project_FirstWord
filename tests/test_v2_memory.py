from firstword.v2.memory import IDLE_SECONDS, Memory

def ans(kind, category="general", confidence=.9, topic="", line="x"): return dict(category=category, confidence=confidence, kind=kind, action="none", topic=topic, line=line)

def test_follow_up_uses_the_last_subject():
    m = Memory(); m.apply(ans("topic", "creative", topic="poem about rain"), 0); a = m.apply(ans("follow_up", "writing", .4), 5)
    assert (a["category"], a["about"], a["from_memory"]) == ("creative", "poem about rain", True) and "poem about rain" in a["line"]

def test_new_subject_replaces_the_old_one_and_is_not_changed():
    m = Memory(); m.apply(ans("topic", "food", topic="pasta"), 0); a = m.apply(ans("topic", "travel", topic="goa"), 1)
    assert a["category"] == "travel" and not a["from_memory"] and m.apply(ans("follow_up"), 2)["about"] == "goa"

def test_greeting_and_unclear_change_nothing():
    m = Memory(); m.apply(ans("topic", "food", topic="pasta"), 0)
    for k in ("greeting", "unclear"): assert not m.apply(ans(k), 1)["from_memory"]
    assert m.apply(ans("follow_up"), 2)["about"] == "pasta"

def test_urgent_is_never_carried_forward():
    m = Memory(); m.apply(ans("topic", "food", topic="pasta"), 0); m.apply(ans("topic", "urgent", topic="card was stolen"), 1); a = m.apply(ans("follow_up"), 2)
    assert a["category"] == "general" and not a["from_memory"]

def test_urgent_follow_up_stays_urgent():
    m = Memory(); m.apply(ans("topic", "food", topic="pasta"), 0); a = m.apply(ans("follow_up", "urgent", .9), 1); assert a["category"] == "urgent" and not a["from_memory"]

def test_a_very_sure_category_wins_but_the_subject_stays():
    m = Memory(); m.apply(ans("topic", "concepts", topic="binary search"), 0); a = m.apply(ans("follow_up", "coding", .95), 1)
    assert (a["category"], a["about"]) == ("coding", "binary search") and m.apply(ans("follow_up"), 2)["category"] == "coding"

def test_an_unsure_subject_gives_a_neutral_line():
    m = Memory(); m.apply(ans("topic", "legal", .3, "photo"), 0); a = m.apply(ans("follow_up"), 1); assert a["category"] == "general" and a["line"] == "One moment…"

def test_first_message_quiet_time_and_new_chat():
    m = Memory(); assert not m.apply(ans("follow_up"), 0)["from_memory"]
    m.apply(ans("topic", "food", topic="pasta"), 0); assert m.apply(ans("follow_up"), IDLE_SECONDS)["from_memory"]
    assert not m.apply(ans("follow_up"), 2 * IDLE_SECONDS + 1)["from_memory"]
    m.apply(ans("topic", "food", topic="pasta"), 0); m.clear(); assert not m.apply(ans("follow_up"), 1)["from_memory"]

def test_the_previous_message_is_kept_for_looking_back():
    m = Memory(); m.apply(ans("topic", "food", topic="pasta"), 0, "make pasta"); assert m.previous == "make pasta"
    m.apply(ans("greeting"), 1, "thanks"); assert m.previous == "make pasta"
    m.apply(ans("topic", "urgent", topic="card"), 2, "card stolen"); assert m.previous is None
    m.apply(ans("topic", "food", topic="pasta"), 3, "make pasta"); m.expire(IDLE_SECONDS + 4); assert m.previous is None

def test_after_looking_back_the_models_own_category_counts_sooner():
    m = Memory(); m.apply(ans("topic", "travel", topic="goa"), 0); assert m.apply(ans("follow_up", "food", .6), 1)["category"] == "travel"
    assert m.apply(ans("follow_up", "food", .6), 2, looked=True)["category"] == "food" and m.apply(ans("follow_up", "general", .6), 3, looked=True)["category"] == "general" and m.category == "food"
