import json
import random
from collections import Counter

import pytest

from firstword.v2.labels import ACTIONS, CATEGORIES, KINDS
from firstword.v2.synthetic.noise import (
    POINTER_WORDS,
    apply_noise,
    has_hinglish_variant_op,
    has_typo_op,
    hinglish_variant,
)
from firstword.v2.synthetic.planner import (
    ACTION_KIND_COUNTS,
    ALLOWED_ACTIONS,
    CATEGORY_QUOTAS,
    HINGLISH_MODE_COUNTS,
    LANGUAGE_COUNTS,
    NOISE_PROFILE_COUNTS,
    PAIR_SUBTYPE_COUNTS,
    build_pilot_slots,
    slots_summary,
    validate_plan,
)
from firstword.v2.synthetic.pipeline import (
    Candidate,
    ValidationError,
    accepted_counts,
    build_labeller_messages,
    build_summary,
    build_writer_messages,
    char_ngrams,
    conflicts_with_exam,
    consensus_labels,
    duplicate_reason,
    load_exam_entries,
    normalize_text,
    parse_json_values,
    render_review,
    target_gate,
    validate_label,
    validate_noisy_candidate,
    validate_writer_item,
    write_pilot_files,
)
from firstword.v2.synthetic.rubric import (
    ACTION_CUES,
    ACTION_RUBRIC,
    BLIND_RULES,
    CATEGORY_DEFS,
    HINGLISH_MODES,
    HINGLISH_TOKENS,
    RUBRIC_VERSION,
    SITUATION_BANK,
)


def test_ontology_rubric_and_banks_are_loaded():
    assert len(CATEGORIES) == 33
    assert set(CATEGORY_DEFS) == set(CATEGORIES)
    assert set(SITUATION_BANK) == set(CATEGORIES)
    assert set(ACTION_CUES) == set(ACTIONS)
    assert set(HINGLISH_MODES) == {"hindi_matrix", "english_matrix", "roman_hindi"}
    assert "topic_inferred" not in BLIND_RULES
    assert "Action precedence" in ACTION_RUBRIC
    assert "topic_inferred" not in "".join(RAW for RAW in [BLIND_RULES])
    assert RUBRIC_VERSION


def test_hinglish_token_detector_ignores_common_english_words():
    assert HINGLISH_TOKENS.findall("mera order kab aayega, kya hai yeh")  # Hinglish
    assert not HINGLISH_TOKENS.findall("the file is fine and please check the reply")  # English
    assert len(HINGLISH_TOKENS.findall("iska matlab kya hai samjhao")) >= 2


def test_pilot_plan_quotas_coverage_and_determinism():
    slots = build_pilot_slots()
    assert slots == build_pilot_slots()
    assert len(slots) == 100
    assert len({s.id for s in slots}) == 100
    validate_plan(slots)

    cats = Counter(s.category for s in slots)
    assert cats == Counter(CATEGORY_QUOTAS)
    assert set(cats) == set(CATEGORIES)
    assert min(cats.values()) >= 2

    kinds = Counter(s.kind for s in slots)
    assert kinds == Counter({"topic": 67, "follow_up": 15, "unclear": 10, "greeting": 8})

    actions = Counter(s.action for s in slots)
    expected = {a: sum(d.values()) for a, d in ACTION_KIND_COUNTS.items()}
    expected["none"] += 8  # general greeting slots
    assert actions == Counter(expected)
    assert set(actions) == set(ACTIONS)

    assert Counter(s.language for s in slots) == Counter(LANGUAGE_COUNTS)
    assert Counter(s.hinglish_mode for s in slots if s.hinglish_mode) == Counter(HINGLISH_MODE_COUNTS)
    assert len({s.category for s in slots if s.language == "hinglish"}) == 30
    assert Counter(s.noise_profile for s in slots) == Counter(NOISE_PROFILE_COUNTS)
    assert Counter(s.pair_subtype for s in slots if s.pair_subtype) == Counter(PAIR_SUBTYPE_COUNTS)

    for s in slots:
        if s.kind == "follow_up":
            assert s.pair_subtype in PAIR_SUBTYPE_COUNTS
        else:
            assert s.pair_subtype is None
        if s.category == "general":
            assert (s.kind, s.action) == ("greeting", "none")
        else:
            assert s.action in ALLOWED_ACTIONS[s.category]
        if s.language == "hinglish":
            assert s.hinglish_mode in HINGLISH_MODES
        else:
            assert s.hinglish_mode is None

    summary = slots_summary(slots)
    assert summary["action"]["none"] == 10
    assert summary["kind"]["topic"] == 67
    assert summary["language"]["hinglish"] == 30


def test_writer_prompt_conditions_on_slot_and_labeller_prompt_is_blind():
    slots = build_pilot_slots()
    topic_slot = next(s for s in slots if s.kind == "topic")
    follow_slot = next(s for s in slots if s.kind == "follow_up")
    hinglish_slot = next(s for s in slots if s.language == "hinglish")

    writer = build_writer_messages([topic_slot, follow_slot, hinglish_slot])
    assert writer[0]["role"] == "system" and writer[1]["role"] == "user"
    text = writer[1]["content"]
    assert topic_slot.id in text and follow_slot.id in text and hinglish_slot.id in text
    assert topic_slot.category in text and topic_slot.action in text
    assert topic_slot.situation in text
    assert "previous" in text and "follow_up" in text
    assert "Hinglish" in text and "Devanagari" in text
    assert "Return only a JSON array" in text

    rows = [
        {"id": topic_slot.id, "previous": "", "message": "explain recursion"},
        {"id": follow_slot.id, "previous": "plan a trip to goa", "message": "make it cheaper"},
    ]
    labeller = build_labeller_messages(rows)
    lab = labeller[1]["content"]
    assert topic_slot.id in lab and follow_slot.id in lab
    assert "explain recursion" in lab and "plan a trip to goa" in lab
    # No target / generator metadata may leak into the blind labelling prompt.
    assert "target_action" not in lab and "persona:" not in lab
    assert topic_slot.persona not in lab and topic_slot.situation not in lab
    assert "MESSAGES" in lab


def test_deterministic_json_parsing_handles_fences_arrays_and_jsonl():
    raw = '```json\n[{"id":"a","message":"x"}, {"id":"b","message":"y"}]\n```'
    vals = parse_json_values(raw)
    assert [v["id"] for v in vals] == ["a", "b"]

    raw2 = 'Here:\n{"id":"a"}\n{"id":"b"}\nDone'
    assert [v["id"] for v in parse_json_values(raw2)] == ["a", "b"]

    raw3 = '{"messages":[{"id":"x","message":"m"}]}'
    assert parse_json_values(raw3)[0]["id"] == "x"


def test_noise_profiles_are_deterministic_and_bounded():
    text = "Can you please explain this concept to me"
    clean = apply_noise(text, seed=11, profile="clean", category="concepts")
    assert clean.text == text and clean.ops == ()

    a = apply_noise(text, seed=42, profile="typo", category="concepts")
    b = apply_noise(text, seed=42, profile="typo", category="concepts")
    assert a == b
    assert has_typo_op(a.ops)
    assert a.text != text

    h = apply_noise("mujhe ek accha sa poster bana do yaar", seed=9, profile="heavy", hinglish=True, category="image_generation")
    assert h.text and not any("\u0900" <= ch <= "\u097f" for ch in h.text)
    assert has_typo_op(h.ops)

    # Hinglish romanisation variant helper is deterministic and records the change.
    out, op = hinglish_variant("mujhe chahiye", random.Random(3))
    assert op and op.startswith("hinglish_variant:") and out != "mujhe chahiye"
    assert "it" in POINTER_WORDS and "this" in POINTER_WORDS


def test_label_validation_accepts_valid_and_rejects_contract_violations():
    text = "can you explain recursion in simple words"
    good = validate_label(
        {"id": "s1", "category": "concepts", "kind": "topic", "action": "explain", "topic": "recursion", "chat_category": "concepts", "subject": "recursion"},
        text,
        "",
    )
    assert good["topic"] == "recursion" and good["action"] == "explain"

    # topic alias + original casing are preserved from the message
    good2 = validate_label(
        {"id": "s2", "category": "food", "kind": "topic", "action": "edit", "topic_copied": "Paneer Recipe", "chat_category": "food"},
        "Make the Paneer Recipe spicier", "",
    )
    assert good2["topic"] == "Paneer Recipe"

    bad_cases = [
        # bad enum
        ({"category": "unknown", "kind": "topic", "action": "explain", "topic": "recursion", "chat_category": "concepts"}, text, ""),
        # topic not copied
        ({"category": "concepts", "kind": "topic", "action": "explain", "topic": "dynamic programming", "chat_category": "concepts"}, text, ""),
        # empty topic for topic kind
        ({"category": "concepts", "kind": "topic", "action": "explain", "topic": "", "chat_category": "concepts"}, text, ""),
        # greeting must be none / general / no topic
        ({"category": "concepts", "kind": "greeting", "action": "explain", "topic": "", "chat_category": "concepts"}, "hi", ""),
        ({"category": "concepts", "kind": "greeting", "action": "none", "topic": "", "chat_category": "concepts"}, "hi", ""),
        ({"category": "general", "kind": "greeting", "action": "none", "topic": "hi", "chat_category": "general"}, "hi", ""),
        # unclear must have no topic
        ({"category": "study", "kind": "unclear", "action": "create", "topic": "assignment", "chat_category": "study"}, "help me with my assignment", ""),
        # follow-up without previous / without chat_category
        ({"category": "general", "kind": "follow_up", "action": "edit", "topic": "", "chat_category": "writing"}, "make it shorter", ""),
        ({"category": "general", "kind": "follow_up", "action": "edit", "topic": ""}, "make it shorter", "write a note"),
        # topic too long
        ({"category": "concepts", "kind": "topic", "action": "explain", "topic": "this is a very long topic that has far too many words", "chat_category": "concepts"}, "this is a very long topic that has far too many words in it", ""),
    ]
    for obj, msg, prev in bad_cases:
        with pytest.raises(ValidationError):
            validate_label(obj, msg, prev)

    follow = validate_label(
        {"id": "s3", "category": "general", "kind": "follow_up", "action": "edit", "topic": "", "chat_category": "writing", "subject": "the note"},
        "make it shorter", "write a note about recycling",
    )
    assert follow["chat_category"] == "writing" and follow["kind"] == "follow_up"


def test_consensus_and_target_gate():
    a = {"category": "concepts", "kind": "topic", "action": "explain", "topic": "recursion", "chat_category": "concepts", "subject": ""}
    b = dict(a)
    label, reason = consensus_labels([a, b])
    assert label is not None and reason is None and label["action"] == "explain"

    c = dict(a, action="find")
    label2, reason2 = consensus_labels([a, c])
    assert label2 is None and "action" in (reason2 or "")

    d = dict(a, topic="different topic span", category="writing", chat_category="writing")
    label3, reason3 = consensus_labels([a, d])
    assert label3 is not None and reason3 is None
    assert label3["action"] == "explain" and label3["category"] == "concepts"

    slots = build_pilot_slots()
    topic_slot = next(s for s in slots if s.kind == "topic")
    assert target_gate(topic_slot, {**a, "category": topic_slot.category, "chat_category": topic_slot.category, "action": topic_slot.action, "kind": "topic", "topic": "something"}) == []
    bad = {**a, "category": topic_slot.category, "chat_category": topic_slot.category, "action": "find", "kind": "topic", "topic": "something"}
    assert any(r.startswith("action=") for r in target_gate(topic_slot, bad))

    fu_slot = next(s for s in slots if s.kind == "follow_up")
    fu_label = {"category": "general", "kind": "follow_up", "action": fu_slot.action, "topic": "", "chat_category": fu_slot.category, "subject": ""}
    assert target_gate(fu_slot, fu_label) == []
    bad_chat = {**fu_label, "chat_category": "general" if fu_slot.category != "general" else "food"}
    assert bad_chat["chat_category"] != fu_slot.category
    assert any(r.startswith("chat_category=") for r in target_gate(fu_slot, bad_chat))


def test_noisy_candidate_validation_and_duplicates():
    slots = build_pilot_slots()
    clean = next(s for s in slots if s.noise_profile == "clean" and s.kind == "topic" and s.language == "english")
    exams = load_exam_entries()
    assert validate_noisy_candidate(clean, "explain recursion with a simple example", "", [], exams) == []

    bad = validate_noisy_candidate(clean, "explain recursion मे", "", [], exams)
    assert "devanagari" in bad
    assert "pii" in validate_noisy_candidate(clean, "mail me at a@b.com", "", [], exams)
    assert "typo_profile_without_typo" in validate_noisy_candidate(next(s for s in slots if s.noise_profile == "typo"), "please explain recursion", "", [], exams)

    h_slot = next(s for s in slots if s.language == "hinglish")
    too_english = validate_noisy_candidate(h_slot, "please explain this concept", "", [], exams)
    assert any(r.startswith("too_little_hinglish") for r in too_english)

    assert conflicts_with_exam(exams[0][0], exams)
    assert duplicate_reason("can you explain recursion", []) is None
    entries = [(normalize_text("can you explain recursion"), char_ngrams(normalize_text("can you explain recursion")), 4, "syn001")]
    assert duplicate_reason("Can you explain recursion?!", entries) == "duplicate:exact:syn001"
    assert duplicate_reason("explain recursion in simple words", entries) is None

    def short_entry(text, rid):
        norm = normalize_text(text)
        return (norm, char_ngrams(norm), len(norm.split()), rid)

    short_entries = [short_entry("thanks", "syn001"), short_entry("good night", "syn002")]
    assert duplicate_reason("thank", short_entries) == "duplicate:near:syn001"
    assert duplicate_reason("Thanks!!", short_entries) == "duplicate:exact:syn001"
    assert duplicate_reason("good morning", short_entries) is None


def test_exam_guard_and_writer_item_validation():
    slots = build_pilot_slots()
    fu = next(s for s in slots if s.kind == "follow_up")
    exams = load_exam_entries()
    item, reasons = validate_writer_item(fu, "make it shorter", "", exams)
    assert "missing_previous" in reasons
    item2, reasons2 = validate_writer_item(fu, "make it shorter", "write a note about recycling", exams)
    assert reasons2 == [] and item2["previous"] == "write a note about recycling"


def test_summary_review_and_files(tmp_path):
    slots = build_pilot_slots()
    topic_slot = next(s for s in slots if s.kind == "topic")
    rows = [
        {
            "id": topic_slot.id,
            "text": "can you explain recursion | with example",
            "previous": "",
            "category": topic_slot.category,
            "kind": "topic",
            "action": topic_slot.action,
            "topic": "recursion",
            "chat_category": topic_slot.category,
            "subject": "recursion",
            "source": "synthetic_pilot",
            "language": topic_slot.language,
            "hinglish_mode": topic_slot.hinglish_mode or "",
            "persona": topic_slot.persona,
            "style": topic_slot.style,
            "situation": topic_slot.situation,
            "noise_profile": topic_slot.noise_profile,
            "noise_ops": ["typo:replace"] if topic_slot.noise_profile in ("typo", "heavy") else [],
            "target_category": topic_slot.category,
            "target_action": topic_slot.action,
            "target_kind": topic_slot.kind,
            "pair_subtype": "",
            "blind_votes": [],
            "vote_count": 2,
            "consensus": True,
            "target_match": True,
            "needs_review": False,
            "target_gate_reasons": [],
            "blind_disagreement_fields": [],
            "rubric_version": RUBRIC_VERSION,
            "teacher_model": "fake",
            "generation_attempt": 1,
            "seed": topic_slot.seed,
        }
    ]
    rebucketed = dict(
        rows[0],
        id="syn-b",
        target_match=False,
        needs_review=True,
        target_gate_reasons=["action=find expected=explain"],
        blind_disagreement_fields=["topic"],
    )
    rows.append(rebucketed)
    rejected = [{"id": "syn999", "reasons": ["no_consensus:action=['find', 'explain']"], "message": "x", "previous": "", "blind_votes": []}]
    summary = build_summary(slots, rows, rejected, rounds=1, model="fake", seed=13, votes=2)
    assert summary["accepted"] == 2 and summary["rejected"] == 1
    assert accepted_counts(rows)["kind"] == {"topic": 2}
    assert summary["target_match_rate"] == 0.5
    assert summary["re_bucketed_rows"] == 1 and summary["needs_review_rows"] == 1

    review = render_review(rows, summary)
    assert "# Firstword v2 synthetic pilot" in review
    assert topic_slot.id in review
    assert "recursion" in review
    assert "can you explain recursion \\| with example" in review
    assert "re-bucketed from" in review

    paths = write_pilot_files(tmp_path, rows, rejected, summary)
    assert paths["jsonl"].exists() and paths["review"].exists()
    assert paths["summary"].exists() and paths["rejected"].exists()
    loaded = [json.loads(line) for line in paths["jsonl"].read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(loaded) == 2 and loaded[0]["action"] == topic_slot.action
    assert len([line for line in paths["rejected"].read_text(encoding="utf-8").splitlines() if line.strip()]) == 1
