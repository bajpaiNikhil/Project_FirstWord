"""End-to-end pilot pipeline: plan -> write -> noise -> blind label -> consensus -> review export."""
from __future__ import annotations

import collections
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

from firstword.v2.labels import ACTIONS, CATEGORIES, KINDS

from .client import ChatClient, ChatCompletionError
from .noise import apply_noise, has_typo_op
from .planner import (
    PILOT_TOTAL,
    Slot,
    build_pilot_slots,
    slots_summary,
    validate_plan,
)
from .rubric import (
    ACTION_CUES,
    ACTION_MANDATES,
    BLIND_RULES,
    CATEGORY_DEFS,
    CATEGORY_GUARDRAILS,
    EXAM_FILES,
    HINGLISH_MODES,
    HINGLISH_TOKENS,
    RAW_PROMPT,
    ROOT,
    RUBRIC_VERSION,
)

MAX_MESSAGE_CHARS = 300
MAX_WORDS = 35
TOPIC_MAX_WORDS = 9
NEAR_DUP_THRESHOLD = 0.75
SHORT_NEAR_DUP_THRESHOLD = 0.80
EXAM_NEAR_THRESHOLD = 0.78

EMAIL_OR_PHONE = re.compile(r"\S+@\S+\.\w|\b\d{9,}\b")
DEVANAGARI = re.compile(r"[\u0900-\u097f]")


class ValidationError(ValueError):
    """A generated row or label failed a deterministic contract check."""


# ---------------------------------------------------------------------------
# basic normalisation / duplicate helpers


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text.lower())).strip()


def char_ngrams(text: str, k: int = 4) -> frozenset[str]:
    if not text:
        return frozenset()
    if len(text) <= k:
        return frozenset({text})
    return frozenset(text[i : i + k] for i in range(len(text) - k + 1))


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def has_devanagari(text: str) -> bool:
    return bool(DEVANAGARI.search(text or ""))


def contains_pii(text: str) -> bool:
    return bool(EMAIL_OR_PHONE.search(text or ""))


def redact_pii(text: str) -> str:
    s = re.sub(r"\S+@\S+\.\w+", "<email>", text or "")
    s = re.sub(r"\b\d{9,}\b", "<phone>", s)
    s = s.replace("\r", " ").replace("\n", " ")
    return re.sub(r"\s+", " ", s).strip()[:400]


def clean_message(raw: Any) -> str:
    s = "" if raw is None else str(raw)
    s = s.replace("\r", " ").replace("\n", " ")
    s = re.sub(r"\s+", " ", s).strip().strip("`").strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        s = s[1:-1].strip()
    return s


def word_count(text: str) -> int:
    return len(text.split())


def count_hinglish_tokens(text: str) -> int:
    return len(HINGLISH_TOKENS.findall(text or ""))


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


# ---------------------------------------------------------------------------
# exam guard and duplicate checks


def load_exam_entries() -> list[tuple[str, frozenset[str], int]]:
    """Load messages from all existing exam files, normalised for leak checks."""
    seen: set[str] = set()
    out: list[tuple[str, frozenset[str], int]] = []
    for rel in EXAM_FILES:
        path = ROOT / rel
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(obj, dict):
                continue
            for key in ("text", "message", "before", "previous"):
                value = obj.get(key)
                if isinstance(value, str) and value.strip():
                    norm = normalize_text(value)
                    if norm and norm not in seen:
                        seen.add(norm)
                        out.append((norm, char_ngrams(norm), len(norm.split())))
    return out


def conflicts_with_exam(text: str, exam_entries: Iterable[tuple[str, frozenset[str], int]]) -> bool:
    norm = normalize_text(text)
    if not norm:
        return True
    grams = char_ngrams(norm)
    wc = len(norm.split())
    for e_norm, e_grams, e_wc in exam_entries:
        if norm == e_norm:
            return True
        if wc >= 3 and e_wc >= 3 and jaccard(grams, e_grams) >= EXAM_NEAR_THRESHOLD:
            return True
    return False


def duplicate_reason(
    text: str,
    accepted_entries: list[tuple[str, frozenset[str], int, str]],
) -> str | None:
    norm = normalize_text(text)
    if not norm:
        return "duplicate:empty"
    grams = char_ngrams(norm)
    wc = len(norm.split())
    short_grams = char_ngrams(norm, 2) if wc < 3 else None
    for e_norm, e_grams, e_wc, e_id in accepted_entries:
        if norm == e_norm:
            return f"duplicate:exact:{e_id}"
        if wc >= 3 and e_wc >= 3 and jaccard(grams, e_grams) >= NEAR_DUP_THRESHOLD:
            return f"duplicate:near:{e_id}"
        if wc < 3 and e_wc < 3 and len(norm) >= 2 and len(e_norm) >= 2:
            # Short greetings/acks are often identical after a typo or repeated
            # letter; compare a collapsed form and 2-gram similarity too.
            collapsed_norm = re.sub(r"(.)\1+", r"\1", norm)
            collapsed_old = re.sub(r"(.)\1+", r"\1", e_norm)
            if collapsed_norm == collapsed_old:
                return f"duplicate:short:{e_id}"
            if jaccard(short_grams or frozenset(), char_ngrams(e_norm, 2)) >= SHORT_NEAR_DUP_THRESHOLD:
                return f"duplicate:near:{e_id}"
    return None


# ---------------------------------------------------------------------------
# robust JSON parsing


def _flatten_json_values(value: Any, out: list[Any]) -> None:
    if isinstance(value, list):
        for item in value:
            _flatten_json_values(item, out)
    elif isinstance(value, dict):
        if "id" in value or not any(isinstance(v, list) for v in value.values()):
            out.append(value)
        else:
            for v in value.values():
                if isinstance(v, list):
                    _flatten_json_values(v, out)


def parse_json_values(raw: str) -> list[Any]:
    """Extract JSON arrays/objects from fenced or mixed text."""
    if not isinstance(raw, str):
        return []
    s = raw.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.I)
        s = re.sub(r"\s*```$", "", s)
    dec = json.JSONDecoder()
    out: list[Any] = []
    i = 0
    while i < len(s):
        m = re.search(r"[\[{]", s[i:])
        if not m:
            break
        j = i + m.start()
        try:
            val, end = dec.raw_decode(s[j:])
        except json.JSONDecodeError:
            i = j + 1
            continue
        _flatten_json_values(val, out)
        i = j + end
    return out


def objects_by_id(raw: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for obj in parse_json_values(raw):
        if isinstance(obj, dict) and obj.get("id") is not None:
            out[str(obj["id"]).strip()] = obj
    return out


# ---------------------------------------------------------------------------
# prompts


def _kind_instruction(slot: Slot) -> str:
    if slot.kind == "topic":
        return "Standalone first message of a new chat. It must name its own subject. 2 to 25 words."
    if slot.kind == "unclear":
        return (
            "First message of a new chat whose specific subject/content is missing, so the assistant "
            "would have to ask what they mean; the requested action should still be clear from the "
            "wording. Do not use pointer words like it/that/this/again (this is not a follow-up), "
            "and do not name a specific subject. 2 to 14 words."
        )
    if slot.kind == "greeting":
        return "Short greeting, thanks, goodbye or small talk with no request. 1 to 8 words."
    if slot.kind == "follow_up":
        return {
            "hidden": (
                "Second message after the assistant replied to `previous`. It looks like a complete "
                "question or remark but cannot be understood without `previous`, and it must NOT "
                "name the subject (e.g. 'what if it rains' after a trip question). "
                "The second message's primary requested action must be "
                f"{slot.action}: {ACTION_MANDATES[slot.action]} "
                "Return `previous` (the person's first message in this chat) and `message`."
            ),
            "change": (
                "Second message asking to change, redo, shorten, extend or correct the previous answer "
                "without naming the subject (e.g. 'make it cheaper', 'no the other one'). "
                "The second message's primary requested action must be "
                f"{slot.action}: {ACTION_MANDATES[slot.action]} "
                "Return `previous` (the person's first message in this chat) and `message`."
            ),
            "detail": (
                "Second message adding a new detail or limit to the previous request; it makes no sense "
                "without `previous` (e.g. 'i only have two days', 'without onions'). "
                "The second message's primary requested action must be "
                f"{slot.action}: {ACTION_MANDATES[slot.action]} "
                "Return `previous` (the person's first message in this chat) and `message`."
            ),
        }[slot.pair_subtype]  # type: ignore[index]
    raise ValueError(f"unknown kind: {slot.kind}")


def _language_instruction(slot: Slot) -> str:
    if slot.language == "hinglish":
        mode = HINGLISH_MODES[slot.hinglish_mode]  # type: ignore[index]
        return (
            f"Hinglish ({slot.hinglish_mode}): {mode} "
            "Every Hinglish message MUST include at least two natural Hindi words in Latin script "
            "(for example yeh, kya, kaise, thoda, batao, chahiye, nahi); do not write plain English. "
            "Latin script only — never Devanagari."
        )
    return "English. Natural casual chat English; occasional Indian English phrasing is fine."


def _slot_block(slot: Slot) -> str:
    cat_line = f"chat context category: {slot.category} — {CATEGORY_DEFS[slot.category]}"
    if slot.kind != "follow_up":
        cat_line = f"category: {slot.category} — {CATEGORY_DEFS[slot.category]}"
    subtype = f" ({slot.pair_subtype})" if slot.pair_subtype else ""
    cues = "; ".join(ACTION_CUES[slot.action])
    return "\n".join(
        [
            f"id: {slot.id}",
            f"kind: {slot.kind}{subtype}",
            cat_line,
            f"target action (mandatory): {slot.action} — {ACTION_MANDATES[slot.action]} Cues: {cues}",
            f"category cue: {CATEGORY_GUARDRAILS[slot.category]}",
            f"language: {_language_instruction(slot)}",
            f"persona: {slot.persona}",
            f"style: {slot.style}",
            f"situation (loose inspiration): {slot.situation}",
            *(
                [
                    "do not duplicate or closely paraphrase these existing messages: "
                    + json.dumps(list(slot.avoid_examples), ensure_ascii=False)
                ]
                if slot.avoid_examples
                else []
            ),
            f"instruction: {_kind_instruction(slot)}",
        ]
    )


def build_writer_messages(slots: list[Slot]) -> list[dict[str, str]]:
    header = (
        "You write realistic chat messages that ordinary people type to a chat assistant on their phone. "
        "You never answer the messages. Follow each slot's persona, style, target action, kind and language.\n\n"
        "Rules:\n"
        "- Write exactly one message for every slot below, using the slot's exact id.\n"
        "- Keep messages natural and human-like: vary sentence form and length; do not mechanically repeat the action word.\n"
        "- If a slot lists existing messages to avoid, write a clearly different message with a fresh wording and angle; never copy or closely paraphrase them.\n"
        "- The target action and kind are mandatory. The situation hint is only loose inspiration: if it does not fit the target action, replace it with a different everyday situation in the same category that clearly requests that action. Never write a message that requests a different action.\n"
        "- The blind labeller sees only your message. Make the category unmistakable from the wording using its category cue; do not drift into a neighbouring category.\n"
        "- Every topic message must name its subject explicitly and stand alone. Never write bare 'this/that/it' without naming or including the thing (especially for edit, summarize and explain).\n"
        "- Length: 2 to 25 words for topic/unclear/follow_up; 1 to 8 words for greeting. Follow the kind instruction.\n"
        "- No real names, phone numbers, email addresses or links. Never use Devanagari; Hinglish is Latin letters only.\n"
        "- follow_up slots: return \"previous\" (the person's earlier message) and \"message\" (what they type next after the assistant answered). All other slots: \"previous\": \"\".\n"
        "- Do not add labels, explanations or extra keys.\n\n"
        "Return only a JSON array of objects with exactly the keys id, message, previous.\n\n"
        "Slots:\n\n" + "\n\n".join(_slot_block(s) for s in slots)
    )
    return [
        {
            "role": "system",
            "content": (
                "You write realistic synthetic chat messages. You never answer them. "
                "Reply with only valid JSON. Do not include private details."
            ),
        },
        {"role": "user", "content": header},
    ]


def build_labeller_messages(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    lines = "\n".join(
        json.dumps(
            {"id": r["id"], "previous": r.get("previous", ""), "message": r["message"]},
            ensure_ascii=False,
        )
        for r in rows
    )
    user = BLIND_RULES.rstrip() + "\n\nMESSAGES\n" + lines
    return [
        {
            "role": "system",
            "content": (
                "You are a careful data labeller. Follow the instructions exactly. "
                "Reply with only the JSON asked for."
            ),
        },
        {"role": "user", "content": user},
    ]


# ---------------------------------------------------------------------------
# validation functions


def validate_writer_item(
    slot: Slot,
    message_raw: Any,
    previous_raw: Any,
    exam_entries: Iterable[tuple[str, frozenset[str], int]],
) -> tuple[dict[str, str], list[str]]:
    msg = clean_message(message_raw)
    reasons: list[str] = []
    if not msg:
        reasons.append("empty_message")
    elif len(msg) > MAX_MESSAGE_CHARS:
        reasons.append("too_long_chars")
    if msg and has_devanagari(msg):
        reasons.append("devanagari")
    if msg and contains_pii(msg):
        reasons.append("pii")
    if msg and conflicts_with_exam(msg, exam_entries):
        reasons.append("exam_collision")
    if msg and word_count(msg) > MAX_WORDS:
        reasons.append("too_long_words")

    prev = ""
    if slot.kind == "follow_up":
        prev = clean_message(previous_raw)
        if not prev:
            reasons.append("missing_previous")
        else:
            if len(prev) > MAX_MESSAGE_CHARS:
                reasons.append("previous_too_long")
            if has_devanagari(prev):
                reasons.append("previous_devanagari")
            if contains_pii(prev):
                reasons.append("previous_pii")
            if conflicts_with_exam(prev, exam_entries):
                reasons.append("previous_exam_collision")
    return {"message": msg, "previous": prev}, reasons


def _clean_topic(raw_topic: Any, text: str, kind: str) -> str:
    if raw_topic is None:
        raw = ""
    elif isinstance(raw_topic, str):
        raw = raw_topic.strip()
    else:
        raise ValidationError("topic_not_string")
    if not raw:
        if kind == "topic":
            raise ValidationError("empty_topic")
        return ""
    candidates = [raw]
    stripped = raw.strip(" .,?!…\"'`")
    if stripped and stripped != raw:
        candidates.append(stripped)
    lower_text = text.lower()
    for cand in candidates:
        idx = lower_text.find(cand.lower())
        if idx >= 0:
            actual = text[idx : idx + len(cand)]
            if not actual.strip():
                continue
            if word_count(actual) > TOPIC_MAX_WORDS:
                raise ValidationError("topic_too_long")
            return actual
    raise ValidationError(f"topic_not_copied:{raw[:80]}")


def validate_label(obj: dict[str, Any], text: str, previous: str) -> dict[str, str]:
    """Validate one blind label against the final noisy message and pair context."""
    if not isinstance(obj, dict):
        raise ValidationError("label_not_object")

    def enum(value: Any, allowed: Iterable[str], name: str) -> str:
        if not isinstance(value, str):
            raise ValidationError(f"{name}_not_string")
        v = value.strip().lower()
        if v not in set(allowed):
            raise ValidationError(f"bad_{name}:{value[:30]}")
        return v

    category = enum(obj.get("category"), CATEGORIES, "category")
    kind = enum(obj.get("kind"), KINDS, "kind")
    action = enum(obj.get("action"), ACTIONS, "action")

    raw_topic = obj.get("topic", obj.get("topic_copied", ""))
    if kind == "greeting":
        if action != "none":
            raise ValidationError("greeting_must_be_none")
        if category != "general":
            raise ValidationError("greeting_must_be_general")
        if raw_topic and str(raw_topic).strip():
            raise ValidationError("greeting_topic_not_empty")
        topic = ""
    elif kind == "unclear":
        if raw_topic and str(raw_topic).strip():
            raise ValidationError("unclear_topic_not_empty")
        topic = ""
    elif kind == "topic":
        topic = _clean_topic(raw_topic, text, kind)
        if not topic:
            raise ValidationError("empty_topic")
    elif kind == "follow_up":
        if not previous.strip():
            raise ValidationError("follow_up_without_previous")
        topic = _clean_topic(raw_topic, text, kind)
    else:
        raise ValidationError(f"unknown_kind:{kind}")

    raw_chat = obj.get("chat_category")
    if kind == "follow_up":
        if not isinstance(raw_chat, str) or not raw_chat.strip():
            raise ValidationError("missing_chat_category")
        chat_category = enum(raw_chat, CATEGORIES, "chat_category")
    else:
        chat_category = category if raw_chat in (None, "") else enum(raw_chat, CATEGORIES, "chat_category")

    subject_raw = obj.get("subject", "")
    subject = " ".join(str(subject_raw or "").split())[:200]
    return {
        "id": str(obj.get("id", "")).strip(),
        "category": category,
        "kind": kind,
        "action": action,
        "topic": topic,
        "chat_category": chat_category,
        "subject": subject,
    }


def validate_noisy_candidate(
    slot: Slot,
    message: str,
    previous: str,
    noise_ops: Iterable[str],
    exam_entries: Iterable[tuple[str, frozenset[str], int]],
) -> list[str]:
    reasons: list[str] = []
    ops = list(noise_ops)
    if not message:
        reasons.append("empty_message")
    if len(message) > MAX_MESSAGE_CHARS:
        reasons.append("too_long_chars")
    if word_count(message) > MAX_WORDS:
        reasons.append("too_long_words")
    if has_devanagari(message):
        reasons.append("devanagari")
    if contains_pii(message):
        reasons.append("pii")
    if conflicts_with_exam(message, exam_entries):
        reasons.append("exam_collision")

    if slot.kind == "follow_up":
        if not previous:
            reasons.append("missing_previous")
        else:
            if len(previous) > MAX_MESSAGE_CHARS:
                reasons.append("previous_too_long")
            if has_devanagari(previous):
                reasons.append("previous_devanagari")
            if contains_pii(previous):
                reasons.append("previous_pii")
            if conflicts_with_exam(previous, exam_entries):
                reasons.append("previous_exam_collision")

    if slot.language == "hinglish":
        count = count_hinglish_tokens(message)
        need = 2 if slot.hinglish_mode in ("hindi_matrix", "roman_hindi") else 1
        if count < need:
            reasons.append(f"too_little_hinglish:{count}<{need}")

    if slot.noise_profile in ("typo", "heavy"):
        if not has_typo_op(ops):
            reasons.append("typo_profile_without_typo")
    elif slot.noise_profile == "clean" and ops:
        reasons.append("clean_profile_has_noise")
    return reasons


# ---------------------------------------------------------------------------
# teacher calls for writer and labeller


def _write_one_batch(
    batch: list[Slot],
    client: ChatClient,
    *,
    temperature: float,
    max_attempts: int,
    exam_entries: Iterable[tuple[str, frozenset[str], int]],
) -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    pending = list(batch)
    results: dict[str, dict[str, str]] = {}
    errors: dict[str, str] = {}
    for attempt in range(max_attempts):
        if not pending:
            break
        messages = build_writer_messages(pending)
        try:
            raw = client.chat(
                messages,
                temperature=temperature if attempt == 0 else min(1.0, temperature + 0.05),
                max_tokens=30000,
                usage_label="writer",
            )
        except ChatCompletionError as e:
            for slot in pending:
                errors[slot.id] = f"writer_call_error:{str(e)[:160]}"
            break
        by_id = objects_by_id(raw)
        next_pending: list[Slot] = []
        for slot in pending:
            obj = by_id.get(slot.id)
            if obj is None:
                errors[slot.id] = "writer_missing_output"
                next_pending.append(slot)
                continue
            item, reasons = validate_writer_item(slot, obj.get("message", ""), obj.get("previous", ""), exam_entries)
            if reasons:
                errors[slot.id] = "writer_invalid:" + ",".join(reasons)
                next_pending.append(slot)
                continue
            results[slot.id] = item
            errors.pop(slot.id, None)
        pending = next_pending
    for slot in pending:
        errors.setdefault(slot.id, "writer_failed")
    return results, errors


def write_messages(
    slots: list[Slot],
    client: ChatClient,
    *,
    batch_size: int,
    workers: int,
    max_attempts: int,
    temperature: float,
    exam_entries: Iterable[tuple[str, frozenset[str], int]],
    progress: Callable[[str], None] | None = None,
) -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    batches = [slots[i : i + batch_size] for i in range(0, len(slots), batch_size)]
    results: dict[str, dict[str, str]] = {}
    errors: dict[str, str] = {}

    def work(batch: list[Slot]) -> tuple[dict[str, dict[str, str]], dict[str, str]]:
        return _write_one_batch(batch, client, temperature=temperature, max_attempts=max_attempts, exam_entries=exam_entries)

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = [pool.submit(work, b) for b in batches]
        for fut in as_completed(futures):
            r, e = fut.result()
            results.update(r)
            errors.update(e)
            if progress:
                progress(f"writer: {len(results)} written, {len(errors)} pending/failed")
    return results, errors


def _label_one_batch(
    rows: list[dict[str, str]],
    client: ChatClient,
    *,
    max_attempts: int,
) -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    pending = list(rows)
    results: dict[str, dict[str, str]] = {}
    errors: dict[str, str] = {}
    for attempt in range(max_attempts):
        if not pending:
            break
        messages = build_labeller_messages(pending)
        try:
            raw = client.chat(
                messages,
                temperature=0.0 if attempt == 0 else 0.2,
                max_tokens=30000,
                usage_label="labeller",
            )
        except ChatCompletionError as e:
            for row in pending:
                errors[row["id"]] = f"labeller_call_error:{str(e)[:160]}"
            break
        by_id = objects_by_id(raw)
        next_pending: list[dict[str, str]] = []
        for row in pending:
            obj = by_id.get(row["id"])
            if obj is None:
                errors[row["id"]] = "labeller_missing_output"
                next_pending.append(row)
                continue
            try:
                label = validate_label(obj, row["message"], row.get("previous", ""))
            except ValidationError as e:
                errors[row["id"]] = f"labeller_invalid:{e}"
                next_pending.append(row)
                continue
            results[row["id"]] = label
            errors.pop(row["id"], None)
        pending = next_pending
    for row in pending:
        errors.setdefault(row["id"], "labeller_failed")
    return results, errors


def run_label_pass(
    rows: list[dict[str, str]],
    client: ChatClient,
    *,
    batch_size: int,
    workers: int,
    max_attempts: int = 3,
    progress: Callable[[str], None] | None = None,
) -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    batches = [rows[i : i + batch_size] for i in range(0, len(rows), batch_size)]
    results: dict[str, dict[str, str]] = {}
    errors: dict[str, str] = {}

    def work(batch: list[dict[str, str]]) -> tuple[dict[str, dict[str, str]], dict[str, str]]:
        return _label_one_batch(batch, client, max_attempts=max_attempts)

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = [pool.submit(work, b) for b in batches]
        for fut in as_completed(futures):
            r, e = fut.result()
            results.update(r)
            errors.update(e)
            if progress:
                progress(f"labeller: {len(results)} labelled, {len(errors)} pending/failed")
    return results, errors


# ---------------------------------------------------------------------------
# consensus, target gate, row building


def consensus_labels(vote_labels: list[dict[str, str]]) -> tuple[dict[str, str] | None, str | None]:
    """Require blind action agreement (strategy §7).

    Other fields are kept from the first valid blind vote; disagreements are
    recorded on the row and flagged for human review instead of forcing the target.
    """
    if not vote_labels:
        return None, "no_votes"
    actions = [l["action"] for l in vote_labels]
    if len(set(actions)) != 1:
        return None, f"no_consensus:action={actions!r}"
    label = dict(vote_labels[0])
    subjects = [l.get("subject", "") for l in vote_labels if l.get("subject")]
    label["subject"] = collections.Counter(subjects).most_common(1)[0][0] if subjects else ""
    return label, None


def target_gate(slot: Slot, label: dict[str, str]) -> list[str]:
    reasons: list[str] = []
    if label["chat_category"] != slot.category:
        reasons.append(f"chat_category={label['chat_category']} expected={slot.category}")
    if label["kind"] != slot.kind:
        reasons.append(f"kind={label['kind']} expected={slot.kind}")
    if label["action"] != slot.action:
        reasons.append(f"action={label['action']} expected={slot.action}")
    if slot.kind == "follow_up":
        # Category is judged from message alone by LABEL_PROMPT; follow-ups can be general.
        return reasons
    if label["category"] != slot.category:
        reasons.append(f"category={label['category']} expected={slot.category}")
    if slot.kind == "greeting":
        if label["action"] != "none":
            reasons.append(f"greeting_action={label['action']} expected=none")
        if label["category"] != "general":
            reasons.append(f"greeting_category={label['category']} expected=general")
        if label["topic"]:
            reasons.append("greeting_topic_nonempty")
    elif slot.kind == "unclear":
        if label["topic"]:
            reasons.append("unclear_topic_nonempty")
    elif slot.kind == "topic" and not label["topic"]:
        reasons.append("topic_empty")
    return reasons


@dataclass
class Candidate:
    slot: Slot
    attempt: int
    previous: str
    message: str
    noise_ops: tuple[str, ...]


def _vote_summary(vote_labels: Iterable[dict[str, str]]) -> list[dict[str, str]]:
    return [
        {k: l.get(k, "") for k in ("category", "kind", "action", "topic", "chat_category")}
        for l in vote_labels
    ]


def _accepted_row(
    slot: Slot,
    attempt: int,
    candidate: Candidate,
    label: dict[str, str],
    vote_labels: list[dict[str, str]],
    model: str,
    gate_reasons: Iterable[str] = (),
    *,
    writer_model: str = "",
    labeller_models: Iterable[str] = (),
) -> dict[str, Any]:
    gate = list(gate_reasons)
    fields = ("category", "kind", "action", "topic", "chat_category")
    disagreements = sorted(
        f for f in fields if len({l.get(f, "") for l in vote_labels}) > 1
    )
    return {
        "id": slot.id,
        "text": candidate.message,
        "previous": candidate.previous if label["kind"] == "follow_up" else "",
        "category": label["category"],
        "kind": label["kind"],
        "action": label["action"],
        "topic": label["topic"],
        "chat_category": label["chat_category"],
        "subject": label.get("subject", ""),
        "source": "synthetic_pilot",
        "language": slot.language,
        "hinglish_mode": slot.hinglish_mode or "",
        "persona": slot.persona,
        "style": slot.style,
        "situation": slot.situation,
        "noise_profile": slot.noise_profile,
        "noise_ops": list(candidate.noise_ops),
        "target_category": slot.category,
        "target_action": slot.action,
        "target_kind": slot.kind,
        "pair_subtype": slot.pair_subtype or "",
        "blind_votes": _vote_summary(vote_labels),
        "vote_count": len(vote_labels),
        "consensus": True,
        "blind_unanimous": not disagreements,
        "blind_disagreement_fields": disagreements,
        "target_match": not gate,
        "target_gate_reasons": gate,
        "needs_review": bool(gate or disagreements),
        "rubric_version": RUBRIC_VERSION,
        "teacher_model": model,
        "writer_model": writer_model or model,
        "labeller_models": list(labeller_models),
        "generation_attempt": attempt + 1,
        "seed": slot.seed,
    }


def _rejection(
    slot: Slot,
    attempt: int,
    reasons: Iterable[str],
    *,
    message: str = "",
    previous: str = "",
    noise_ops: Iterable[str] = (),
    blind_votes: Iterable[dict[str, str]] = (),
) -> dict[str, Any]:
    return {
        "id": slot.id,
        "attempt": attempt + 1,
        "target_category": slot.category,
        "target_action": slot.action,
        "target_kind": slot.kind,
        "language": slot.language,
        "hinglish_mode": slot.hinglish_mode or "",
        "noise_profile": slot.noise_profile,
        "message": redact_pii(message),
        "previous": redact_pii(previous),
        "noise_ops": list(noise_ops),
        "reasons": [str(r) for r in reasons],
        "blind_votes": _vote_summary(blind_votes) if blind_votes else [],
    }


# ---------------------------------------------------------------------------
# summary and export


def accepted_counts(rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    def cnt(key: str, *, skip_empty: bool = False) -> dict[str, int]:
        vals = [r.get(key) for r in rows if not skip_empty or r.get(key)]
        return dict(sorted(collections.Counter(str(v) for v in vals).items()))

    return {
        "category": cnt("category"),
        "chat_category": cnt("chat_category"),
        "kind": cnt("kind"),
        "action": cnt("action"),
        "language": cnt("language"),
        "hinglish_mode": cnt("hinglish_mode", skip_empty=True),
        "noise_profile": cnt("noise_profile"),
        "pair_subtype": cnt("pair_subtype", skip_empty=True),
    }


def build_summary(
    slots: list[Slot],
    rows: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
    *,
    rounds: int,
    model: str,
    seed: int,
    votes: int,
) -> dict[str, Any]:
    reasons = collections.Counter(
        str(r).split(":", 1)[0] for rec in rejected for r in rec.get("reasons", [])
    )
    return {
        "generated_at": _now_iso(),
        "teacher_model": model,
        "rubric_version": RUBRIC_VERSION,
        "seed": seed,
        "votes_per_row": votes,
        "pilot_total": len(slots),
        "accepted": len(rows),
        "attempts": len(rows) + len(rejected),
        "rejected": len(rejected),
        "rounds": rounds,
        "slot_plan": slots_summary(slots),
        "accepted_counts": accepted_counts(rows),
        "rejected_reasons": dict(sorted(reasons.items())),
        "consensus_rate": round(sum(1 for r in rows if r.get("consensus")) / len(rows), 4) if rows else 0.0,
        "target_match_rate": round(sum(1 for r in rows if r.get("target_match", True)) / len(rows), 4) if rows else 0.0,
        "re_bucketed_rows": sum(1 for r in rows if not r.get("target_match", True)),
        "needs_review_rows": sum(1 for r in rows if r.get("needs_review")),
        "blind_disagreement_rows": sum(1 for r in rows if r.get("blind_disagreement_fields")),
        "target_mismatch_reasons": dict(
            sorted(
                collections.Counter(
                    str(x).split("=", 1)[0]
                    for r in rows
                    for x in r.get("target_gate_reasons", [])
                ).items()
            )
        ),
        "limitations": [
            "Pilot: 100 rows cover all 33 categories and all 10 actions globally, not every category x action cell.",
            "One teacher model was served in this environment; blind action consensus uses two passes of that model; target mismatches are re-bucketed and flagged per strategy §7.",
            "A human review of the 100 rows is the human gate before scaling or training integration.",
            "Data.py/pair.py training integration is not part of this pilot.",
        ],
    }


def _md_cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _count_table(title: str, counts: dict[str, int]) -> list[str]:
    lines = [f"### {title}", "", "| Value | Count |", "| --- | ---: |"]
    for k, v in counts.items():
        lines.append(f"| {_md_cell(k)} | {v} |")
    return lines


def render_review(rows: list[dict[str, Any]], summary: dict[str, Any]) -> str:
    lines: list[str] = []
    lines += [
        "# Firstword v2 synthetic pilot — 100 rows for review",
        "",
        f"- Generated: {summary.get('generated_at', '')}",
        f"- Teacher model: `{summary.get('teacher_model', '')}`",
        f"- Rubric: `{summary.get('rubric_version', '')}`",
        f"- Accepted rows: {summary.get('accepted', 0)} / {summary.get('pilot_total', 0)}",
        f"- Attempts: {summary.get('attempts', 0)} (rejected: {summary.get('rejected', 0)})",
        f"- Rounds: {summary.get('rounds', 0)}",
        f"- Blind votes per row: {summary.get('votes_per_row', 0)}",
        f"- Target-matched rows: {round(summary.get('target_match_rate', 0) * summary.get('accepted', 0))} / {summary.get('accepted', 0)}",
        f"- Re-bucketed rows (target mismatch kept and flagged per strategy §7): {summary.get('re_bucketed_rows', 0)}",
        f"- Rows needing review: {summary.get('needs_review_rows', 0)}",
        "",
        "All rows below passed deterministic validators, blind action consensus (two independent passes), exam-leak checks and duplicate checks. Per strategy §7, rows whose stable blind label differs from the target slot are re-bucketed and flagged in the Target / flags column. Rejected attempts are in `rejected.jsonl`; machine-readable accepted rows are in `synthetic_100.jsonl`.",
        "",
        "## Review checklist",
        "",
        "- [ ] Is the message natural and human-like for the persona/style?",
        "- [ ] Does the action label match what the person asks for?",
        "- [ ] Are category and kind sensible? For follow-ups, check `chat_category` against `previous`.",
        "- [ ] Is the topic span copied exactly from the message (typos included, no request verb)?",
        "- [ ] Does Hinglish read like real Hindi-English chat (Latin script only)?",
        "- [ ] Are typos/casing/emoji natural and not excessive?",
        "",
        "## Summary counts",
        "",
    ]
    counts = summary.get("accepted_counts", {})
    lines += _count_table("Actions", counts.get("action", {}))
    lines += [""]
    lines += _count_table("Kinds", counts.get("kind", {}))
    lines += [""]
    lines += _count_table("Languages", counts.get("language", {}))
    lines += [""]
    lines += _count_table("Hinglish modes", counts.get("hinglish_mode", {}))
    lines += [""]
    lines += _count_table("Noise profiles", counts.get("noise_profile", {}))
    lines += [""]
    lines += _count_table("Pair subtypes", counts.get("pair_subtype", {}))
    lines += [""]
    cat_counts = counts.get("category", {})
    lines += ["### Categories (blind `category` label)", "", ", ".join(f"{k}: {v}" for k, v in cat_counts.items()), ""]
    lines += ["### Rejected reasons", "", ", ".join(f"{k}: {v}" for k, v in summary.get("rejected_reasons", {}).items()) or "(none)", ""]
    lines += ["## Rows", ""]
    lines += [
        "| # | ID | Kind | Action | Category | Chat cat. | Topic | Lang / mode | Noise / ops | Target / flags | Message | Previous |",
        "| ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for i, r in enumerate(rows, 1):
        lang = r.get("language", "")
        if r.get("hinglish_mode"):
            lang += f" / {r['hinglish_mode']}"
        noise = r.get("noise_profile", "")
        if r.get("noise_ops"):
            noise += " / " + ", ".join(r["noise_ops"])
        prev = r.get("previous") or "—"
        topic = r.get("topic") or "—"
        if r.get("target_match", True):
            target = "match"
        else:
            target = (
                f"re-bucketed from {r.get('target_kind', '')}/"
                f"{r.get('target_category', '')}/{r.get('target_action', '')}"
            )
            if r.get("target_gate_reasons"):
                target += " (" + ", ".join(r["target_gate_reasons"]) + ")"
        if r.get("blind_disagreement_fields"):
            target += "; votes differ on " + ",".join(r["blind_disagreement_fields"])
        lines.append(
            "| "
            + " | ".join(
                _md_cell(x)
                for x in [
                    i,
                    r.get("id", ""),
                    r.get("kind", ""),
                    r.get("action", ""),
                    r.get("category", ""),
                    r.get("chat_category", ""),
                    topic,
                    lang,
                    noise,
                    target,
                    r.get("text", ""),
                    prev,
                ]
            )
            + " |"
        )
    lines += [
        "",
        "## Pilot limitations",
        "",
    ]
    for item in summary.get("limitations", []):
        lines.append(f"- {item}")
    lines.append("")
    return "\n".join(lines)


def write_pilot_files(
    out_dir: str | Path,
    rows: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
    summary: dict[str, Any],
) -> dict[str, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {
        "jsonl": out / "synthetic_100.jsonl",
        "review": out / "review.md",
        "rejected": out / "rejected.jsonl",
        "summary": out / "summary.json",
    }
    paths["jsonl"].write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )
    paths["rejected"].write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rejected), encoding="utf-8"
    )
    paths["summary"].write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    paths["review"].write_text(render_review(rows, summary), encoding="utf-8")
    return paths


# ---------------------------------------------------------------------------
# orchestration


def run_pilot(
    client: ChatClient,
    out_dir: str | Path = "v2/make_data/pilot",
    *,
    seed: int = 13,
    limit: int = PILOT_TOTAL,
    batch_writer: int = 50,
    batch_label: int = 50,
    workers: int = 1,
    votes: int = 2,
    max_rounds: int = 6,
    writer_temperature: float = 0.9,
    progress: Callable[[str], None] | None = print,
) -> dict[str, Any]:
    if limit != PILOT_TOTAL:
        raise ValueError(f"pilot planner builds exactly {PILOT_TOTAL} slots; --limit must be {PILOT_TOTAL}")
    if votes < 1:
        raise ValueError("votes must be at least 1")
    workers = max(1, min(int(workers), 3))
    slots = build_pilot_slots(seed)
    validate_plan(slots)
    exam_entries = load_exam_entries()
    accepted: dict[str, dict[str, Any]] = {}
    accepted_entries: list[tuple[str, frozenset[str], int, str]] = []
    rejected: list[dict[str, Any]] = []
    rounds = 0

    def say(msg: str) -> None:
        if progress:
            progress(msg)

    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    state_path = out_path / ".pilot_state.json"
    if state_path.exists():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
            slot_ids = {s.id for s in slots}
            for row in state.get("accepted", []):
                if str(row.get("id", "")) in slot_ids:
                    accepted[str(row["id"])] = row
            rejected = list(state.get("rejected", []))
            for row in accepted.values():
                norm = normalize_text(row.get("text", ""))
                accepted_entries.append((norm, char_ngrams(norm), len(norm.split()), row["id"]))
            say(f"resumed {len(accepted)} accepted rows, {len(rejected)} prior rejected attempts")
        except Exception:
            accepted = {}
            accepted_entries = []
            rejected = []
    pending: list[tuple[Slot, int]] = [(s, 0) for s in slots if s.id not in accepted]

    while pending and rounds < max_rounds:
        rounds += 1
        say(f"round {rounds}: {len(pending)} pending, {len(accepted)} accepted")
        pending_slots = [slot for slot, _ in pending]
        writer_results, writer_errors = write_messages(
            pending_slots,
            client,
            batch_size=batch_writer,
            workers=workers,
            max_attempts=3,
            temperature=writer_temperature,
            exam_entries=exam_entries,
            progress=say if rounds == 1 else None,
        )
        candidates: list[Candidate] = []
        next_pending: list[tuple[Slot, int]] = []
        for slot, attempt in pending:
            item = writer_results.get(slot.id)
            if item is None:
                reason = writer_errors.get(slot.id, "writer_failed")
                rejected.append(_rejection(slot, attempt, [reason]))
                next_pending.append((slot, attempt + 1))
                continue
            noise = apply_noise(
                item["message"],
                seed=slot.seed,
                profile=slot.noise_profile,
                hinglish=(slot.language == "hinglish"),
                category=slot.category,
                attempt=attempt,
            )
            reasons = validate_noisy_candidate(
                slot, noise.text, item["previous"], noise.ops, exam_entries
            )
            if reasons:
                rejected.append(
                    _rejection(
                        slot,
                        attempt,
                        reasons,
                        message=noise.text,
                        previous=item["previous"],
                        noise_ops=noise.ops,
                    )
                )
                next_pending.append((slot, attempt + 1))
                continue
            candidates.append(
                Candidate(
                    slot=slot,
                    attempt=attempt,
                    previous=item["previous"] if slot.kind == "follow_up" else "",
                    message=noise.text,
                    noise_ops=noise.ops,
                )
            )

        if candidates:
            label_rows = [
                {"id": c.slot.id, "previous": c.previous, "message": c.message}
                for c in candidates
            ]
            passes: list[tuple[dict[str, dict[str, str]], dict[str, str]]] = []
            for vote_idx in range(votes):
                labels, label_errors = run_label_pass(
                    label_rows,
                    client,
                    batch_size=batch_label,
                    workers=workers,
                    max_attempts=3,
                    progress=(lambda m, v=vote_idx + 1: say(f"vote {v}: {m}")) if rounds == 1 else None,
                )
                passes.append((labels, label_errors))

            for cand in candidates:
                slot = cand.slot
                attempt = cand.attempt
                vote_labels: list[dict[str, str]] = []
                missing: list[str] = []
                for v_idx, (labels, label_errors) in enumerate(passes):
                    if slot.id in labels:
                        vote_labels.append(labels[slot.id])
                    else:
                        missing.append(label_errors.get(slot.id, f"vote_{v_idx + 1}_missing"))
                if len(vote_labels) < votes:
                    rejected.append(
                        _rejection(
                            slot,
                            attempt,
                            ["label_missing:" + ",".join(missing)],
                            message=cand.message,
                            previous=cand.previous,
                            noise_ops=cand.noise_ops,
                            blind_votes=vote_labels,
                        )
                    )
                    next_pending.append((slot, attempt + 1))
                    continue

                label, consensus_reason = consensus_labels(vote_labels)
                if label is None:
                    rejected.append(
                        _rejection(
                            slot,
                            attempt,
                            [consensus_reason or "no_consensus"],
                            message=cand.message,
                            previous=cand.previous,
                            noise_ops=cand.noise_ops,
                            blind_votes=vote_labels,
                        )
                    )
                    next_pending.append((slot, attempt + 1))
                    continue

                # Strategy §7: do not force a target label when blind action
                # consensus is stable. Re-bucket and flag target mismatches.
                gate_reasons = target_gate(slot, label)

                dup = duplicate_reason(cand.message, accepted_entries)
                if dup:
                    rejected.append(
                        _rejection(
                            slot,
                            attempt,
                            [dup],
                            message=cand.message,
                            previous=cand.previous,
                            noise_ops=cand.noise_ops,
                            blind_votes=vote_labels,
                        )
                    )
                    next_pending.append((slot, attempt + 1))
                    continue

                row = _accepted_row(slot, attempt, cand, label, vote_labels, client.model, gate_reasons)
                accepted[slot.id] = row
                norm = normalize_text(cand.message)
                accepted_entries.append((norm, char_ngrams(norm), len(norm.split()), slot.id))

        pending = next_pending
        if pending:
            state_path.write_text(
                json.dumps(
                    {
                        "accepted": [accepted[s.id] for s in slots if s.id in accepted],
                        "rejected": rejected,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        say(f"round {rounds} done: {len(accepted)} accepted, {len(rejected)} rejected attempts, {len(pending)} pending")

    if pending:
        raise RuntimeError(
            f"pilot incomplete: accepted {len(accepted)}/{len(slots)}; {len(pending)} slots pending after {rounds} rounds; "
            f"rejections={len(rejected)}"
        )
    ordered = [accepted[s.id] for s in slots]
    summary = build_summary(
        slots, ordered, rejected, rounds=rounds, model=client.model, seed=seed, votes=votes
    )
    paths = write_pilot_files(out_dir, ordered, rejected, summary)
    state_path.unlink(missing_ok=True)
    summary["files"] = {k: str(v) for k, v in paths.items()}
    # Refresh summary.json with file paths included.
    paths["summary"].write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary
