from firstword.partial_study import first_shown, prefixes

def test_prefixes_grow_word_by_word():
    assert prefixes("a b c") == ["a", "a b", "a b c"]

def test_shown_at_first_confident_guess():
    assert first_shown([5, 5, 5], [False, True, True], 1) == 1

def test_shown_at_the_second_match_in_a_row():
    assert first_shown([4, 5, 5], [True, True, True], 2) == 2

def test_never_shown_when_no_confident_group_repeats():
    assert first_shown([4, 5, 4], [True, True, True], 2) is None

def test_an_unsure_guess_resets_the_run():
    assert first_shown([5, 5, 5, 5], [True, False, True, True], 2) == 3
