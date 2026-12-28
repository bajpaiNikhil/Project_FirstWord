"""Scaled synthetic data runner.

Repeats the 100-row pilot blueprint to an arbitrary total, varying persona,
style, situation and seeds on every copy. Requests are sent sequentially in
large waves (no concurrent teacher calls). Results are appended incrementally
with resume support.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable

from .client import ChatClient, OpenCodeClient
from .noise import apply_noise
from .pipeline import (
    Candidate,
    _accepted_row,
    _rejection,
    accepted_counts,
    char_ngrams,
    consensus_labels,
    duplicate_reason,
    load_exam_entries,
    normalize_text,
    run_label_pass,
    target_gate,
    validate_noisy_candidate,
    write_messages,
)
from .planner import Slot, build_pilot_slots
from .rubric import (
    HINGLISH_PERSONAS,
    PERSONAS,
    SITUATION_BANK,
    STYLES,
    UNCLEAR_SITUATIONS,
)

DIMENSIONS = (
    "category",
    "action",
    "kind",
    "language",
    "hinglish_mode",
    "noise_profile",
    "pair_subtype",
)


# ---------------------------------------------------------------------------
# quota targets


def _slot_values(slot: Slot) -> dict[str, str]:
    values = {
        "category": slot.category,
        "action": slot.action,
        "kind": slot.kind,
        "language": slot.language,
        "noise_profile": slot.noise_profile,
    }
    if slot.language == "hinglish":
        values["hinglish_mode"] = slot.hinglish_mode or ""
    if slot.kind == "follow_up":
        values["pair_subtype"] = slot.pair_subtype or ""
    return values


def scale_quotas(
    total: int,
    seed: int = 13,
    base_slots: list[Slot] | None = None,
) -> dict[str, dict[str, int]]:
    """Target counts for every dimension for `total` rows.

    The 100-row pilot blueprint is repeated `total // 100` times; the first
    `total % 100` slots contribute one extra copy each.
    """
    if total < 1:
        raise ValueError("total must be positive")
    base = list(base_slots) if base_slots is not None else build_pilot_slots(seed)
    factor, rem = divmod(total, len(base))
    quotas: dict[str, collections.Counter[str]] = {
        dim: collections.Counter() for dim in DIMENSIONS
    }
    for slot in base:
        values = _slot_values(slot)
        for dim in DIMENSIONS:
            if dim in values:
                quotas[dim][values[dim]] += factor
    for slot in base[:rem]:
        values = _slot_values(slot)
        for dim in DIMENSIONS:
            if dim in values:
                quotas[dim][values[dim]] += 1
    return {dim: dict(counter) for dim, counter in quotas.items()}


# ---------------------------------------------------------------------------
# slot generation


def scale_slot(
    base_slots: list[Slot],
    idx: int,
    seed: int,
    rng: random.Random,
    *,
    avoid_examples: tuple[str, ...] = (),
) -> Slot:
    """Create the idx-th scaled slot by cycling the pilot blueprint."""
    base = base_slots[(idx - 1) % len(base_slots)]
    persona = rng.choice(HINGLISH_PERSONAS if base.language == "hinglish" else PERSONAS)
    situations = list(SITUATION_BANK[base.category])
    if base.kind == "unclear":
        situations.extend(UNCLEAR_SITUATIONS)
    return Slot(
        id=f"scale{idx:07d}",
        index=idx,
        category=base.category,
        action=base.action,
        kind=base.kind,
        language=base.language,
        hinglish_mode=base.hinglish_mode,
        persona=persona,
        style=rng.choice(STYLES),
        situation=rng.choice(situations),
        noise_profile=base.noise_profile,
        pair_subtype=base.pair_subtype,
        seed=seed + idx * 131 + 7,
        avoid_examples=tuple(avoid_examples),
    )


# ---------------------------------------------------------------------------
# JSONL / summary helpers


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            rows.append(obj)
    return rows


def _append_jsonl(path: Path, obj: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False) + "\n")
        fh.flush()


def _build_summary(
    *,
    total: int,
    quotas: dict[str, dict[str, int]],
    rows: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
    waves: int,
    started: float,
    model: str,
    seed: int,
    votes: int,
    usage: dict[str, dict[str, int]] | None = None,
) -> dict[str, Any]:
    reasons = collections.Counter(
        str(r).split(":", 1)[0] for rec in rejected for r in rec.get("reasons", [])
    )
    counts = accepted_counts(rows)
    target_categories = set(quotas.get("category", {}))
    actual_categories = set(counts.get("category", {}))
    target_actions = set(quotas.get("action", {}))
    actual_actions = set(counts.get("action", {}))
    target_kinds = set(quotas.get("kind", {}))
    actual_kinds = set(counts.get("kind", {}))
    return {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "teacher_model": model,
        "rubric_version": "v2-synth-scale-2026-12-27",
        "seed": seed,
        "votes_per_row": votes,
        "target_total": total,
        "accepted": len(rows),
        "rejected_attempts": len(rejected),
        "waves": waves,
        "elapsed_seconds": round(time.time() - started, 1),
        "finished": len(rows) >= total,
        "target_quotas": quotas,
        "accepted_counts": counts,
        "coverage": {
            "missing_categories": sorted(target_categories - actual_categories),
            "missing_actions": sorted(target_actions - actual_actions),
            "missing_kinds": sorted(target_kinds - actual_kinds),
        },
        "rejected_reasons": dict(sorted(reasons.items())),
        "token_usage": {label: dict(stats) for label, stats in sorted((usage or {}).items())},
    }


def _write_summary(path: Path, summary: dict[str, Any]) -> None:
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# writer history / dedupe helpers


def _build_history_index(
    rows: list[dict[str, Any]],
    extra_candidates: list[Candidate] = (),
) -> dict[tuple[str, str, str], list[str]]:
    """Index accepted text and in-flight candidates by target slot bucket."""
    index: dict[tuple[str, str, str], list[str]] = collections.defaultdict(list)
    for row in rows:
        text = str(row.get("text", "") or "")
        if not text:
            continue
        key = (
            str(row.get("target_category") or row.get("category") or ""),
            str(row.get("target_action") or row.get("action") or ""),
            str(row.get("target_kind") or row.get("kind") or ""),
        )
        index[key].append(text)
    for cand in extra_candidates:
        if not cand.message:
            continue
        slot = cand.slot
        index[(slot.category, slot.action, slot.kind)].append(cand.message)
    return index


def _pick_avoid_examples(
    index: dict[tuple[str, str, str], list[str]],
    category: str,
    action: str,
    kind: str,
    limit: int = 2,
) -> tuple[str, ...]:
    """Pick recent distinct examples for a slot's target bucket."""
    pool = index.get((category, action, kind), [])
    out: list[str] = []
    seen: set[str] = set()
    for text in reversed(pool):
        norm = normalize_text(text)
        if not norm or norm in seen:
            continue
        seen.add(norm)
        out.append(text)
        if len(out) >= limit:
            break
    return tuple(reversed(out))


def _writer_candidates(
    slots: list[Slot],
    writer_results: dict[str, dict[str, str]],
    writer_errors: dict[str, str],
    exam_entries: Any,
    *,
    attempt: int,
    rejected: list[dict[str, Any]],
    rejected_path: Path,
) -> list[Candidate]:
    candidates: list[Candidate] = []
    for slot in slots:
        item = writer_results.get(slot.id)
        if item is None:
            rec = _rejection(slot, attempt, [writer_errors.get(slot.id, "writer_failed")])
            rejected.append(rec)
            _append_jsonl(rejected_path, rec)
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
            rec = _rejection(
                slot,
                attempt,
                reasons,
                message=noise.text,
                previous=item["previous"],
                noise_ops=noise.ops,
            )
            rejected.append(rec)
            _append_jsonl(rejected_path, rec)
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
    return candidates


def _dedupe_candidates(
    candidates: list[Candidate],
    pending_entries: list[tuple[str, frozenset[str], int, str]],
) -> tuple[list[Candidate], list[tuple[Candidate, str]]]:
    kept: list[Candidate] = []
    duplicates: list[tuple[Candidate, str]] = []
    for cand in candidates:
        dup = duplicate_reason(cand.message, pending_entries)
        if dup:
            duplicates.append((cand, dup))
            continue
        kept.append(cand)
        norm = normalize_text(cand.message)
        pending_entries.append((norm, char_ngrams(norm), len(norm.split()), cand.slot.id))
    return kept, duplicates


def _process_written_wave(
    slots: list[Slot],
    writer_results: dict[str, dict[str, str]],
    writer_errors: dict[str, str],
    *,
    accepted_entries: list[tuple[str, frozenset[str], int, str]],
    rejected: list[dict[str, Any]],
    rejected_path: Path,
    exam_entries: Any,
    client: ChatClient,
    retry_duplicates: bool,
    writer_temperature: float,
    wave_size: int,
    workers: int,
    writer_attempts: int = 3,
    progress: Callable[[str], None] | None = None,
) -> list[Candidate]:
    pending_entries = list(accepted_entries)
    first = _writer_candidates(
        slots,
        writer_results,
        writer_errors,
        exam_entries,
        attempt=0,
        rejected=rejected,
        rejected_path=rejected_path,
    )
    kept, duplicates = _dedupe_candidates(first, pending_entries)
    for cand, dup in duplicates:
        rec = _rejection(
            cand.slot,
            cand.attempt,
            [dup],
            message=cand.message,
            previous=cand.previous,
            noise_ops=cand.noise_ops,
        )
        rejected.append(rec)
        _append_jsonl(rejected_path, rec)

    if duplicates and retry_duplicates:
        if progress:
            progress(f"duplicate retry: {len(duplicates)} slots with avoid examples")
        retry_slots: list[Slot] = []
        for cand, _dup in duplicates:
            extra = list(cand.slot.avoid_examples) + [cand.message]
            uniq: list[str] = []
            for text in extra:
                if text and text not in uniq:
                    uniq.append(text)
            retry_slots.append(
                replace(cand.slot, avoid_examples=tuple(uniq[-3:]))
            )
        retry_started = time.time()
        retry_results, retry_errors = write_messages(
            retry_slots,
            client,
            batch_size=wave_size,
            workers=workers,
            max_attempts=writer_attempts,
            temperature=min(1.0, writer_temperature + 0.05),
            exam_entries=exam_entries,
            progress=None,
        )
        if progress:
            progress(f"duplicate retry writer done in {round(time.time() - retry_started, 1)}s")
        retry_candidates = _writer_candidates(
            retry_slots,
            retry_results,
            retry_errors,
            exam_entries,
            attempt=1,
            rejected=rejected,
            rejected_path=rejected_path,
        )
        retry_kept, retry_duplicates = _dedupe_candidates(retry_candidates, pending_entries)
        for cand, dup in retry_duplicates:
            rec = _rejection(
                cand.slot,
                cand.attempt,
                [dup],
                message=cand.message,
                previous=cand.previous,
                noise_ops=cand.noise_ops,
            )
            rejected.append(rec)
            _append_jsonl(rejected_path, rec)
        kept.extend(retry_kept)
    return kept


# ---------------------------------------------------------------------------
# runner


def run_scale(
    client: ChatClient,
    out_dir: str | Path = "work/synthetic",
    *,
    total: int = 25000,
    seed: int = 13,
    wave_size: int = 300,
    batch_label: int = 100,
    workers: int = 1,
    votes: int = 2,
    max_waves: int = 100000,
    writer_temperature: float = 0.9,
    retry_duplicates: bool = True,
    writer_attempts: int = 3,
    label_attempts: int = 3,
    writer_client: Any | None = None,
    writer_retry_client: Any | None = None,
    labeller_clients: list[Any] | None = None,
    parallel_votes: bool = False,
    progress: Callable[[str], None] | None = print,
) -> dict[str, Any]:
    """Generate `total` rows, resuming existing output.

    A big writer wave runs for the next wave while the main thread blind-labels
    the current wave; at most two large requests overlap at once. Duplicate
    candidates are retried once in-wave with the rejected text as a negative
    example before final rejection.
    """
    if total < 1:
        raise ValueError("total must be positive")
    workers = max(1, min(int(workers), 3))
    writer_client = writer_client or client
    writer_retry_client = writer_retry_client or writer_client
    if labeller_clients is None:
        labeller_clients = [client] * max(1, votes)
    else:
        labeller_clients = list(labeller_clients)
    if not labeller_clients:
        labeller_clients = [client]
    labeller_clients = [
        labeller_clients[i % len(labeller_clients)] for i in range(votes)
    ]
    writer_model_label = str(getattr(writer_client, "model", "unknown"))
    labeller_model_labels = [
        str(getattr(c, "model", "unknown")) for c in labeller_clients
    ]
    if len(set([writer_model_label, *labeller_model_labels])) == 1:
        teacher_label = writer_model_label
    else:
        teacher_label = (
            f"writer={writer_model_label}; "
            f"labellers={','.join(labeller_model_labels)}"
        )
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    jsonl_path = out / "synthetic.jsonl"
    rejected_path = out / "rejected.jsonl"
    summary_path = out / "summary.json"

    started = time.time()
    base_slots = build_pilot_slots(seed)
    quotas = scale_quotas(total, seed, base_slots)
    rows = _load_jsonl(jsonl_path)
    if len(rows) > total:
        rows = rows[:total]
    rejected = _load_jsonl(rejected_path)
    accepted_entries: list[tuple[str, frozenset[str], int, str]] = []
    for row in rows:
        norm = normalize_text(str(row.get("text", "")))
        accepted_entries.append(
            (norm, char_ngrams(norm), len(norm.split()), str(row.get("id", "")))
        )
    next_idx = 1
    for row in rows + rejected:
        rid = str(row.get("id", ""))
        if rid.startswith("scale"):
            try:
                next_idx = max(next_idx, int(rid[5:]) + 1)
            except ValueError:
                pass

    exam_entries = load_exam_entries()
    rng = random.Random(seed)
    waves_done = 0
    next_wave_no = 0
    pending: tuple[int, list[Slot], Any] | None = None
    current_candidates: list[Candidate] | None = None
    current_wave_no: int | None = None
    current_writer_seconds = 0.0
    current_writer_model = writer_model_label
    current_labeller_models = list(labeller_model_labels)

    usage_lock = threading.Lock()
    usage_totals: dict[str, dict[str, int]] = {}

    def say(msg: str) -> None:
        if progress:
            progress(msg)

    def on_usage(event: dict[str, Any]) -> None:
        label = str(event.get("label") or "other")
        usage = event.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        total_tokens = int(usage.get("total_tokens") or 0)
        details = usage.get("completion_tokens_details") or {}
        reasoning_tokens = int(
            details.get("reasoning_tokens") or usage.get("reasoning_tokens") or 0
        )
        with usage_lock:
            stats = usage_totals.setdefault(
                label,
                {
                    "calls": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "reasoning_tokens": 0,
                },
            )
            stats["calls"] += 1
            stats["prompt_tokens"] += prompt_tokens
            stats["completion_tokens"] += completion_tokens
            stats["total_tokens"] += total_tokens
            stats["reasoning_tokens"] += reasoning_tokens
        extra = f" reasoning={reasoning_tokens}" if reasoning_tokens else ""
        finish = event.get("finish_reason") or "unknown"
        chars = int(event.get("response_chars") or 0)
        model_name = event.get("model")
        model_part = f" model={model_name}" if model_name else ""
        say(
            f"token usage [{label}]{model_part}: prompt={prompt_tokens} "
            f"completion={completion_tokens} total={total_tokens} "
            f"finish={finish} chars={chars}{extra}"
        )

    seen_clients: set[int] = set()
    for role_client in [writer_client, writer_retry_client, *labeller_clients]:
        if id(role_client) in seen_clients:
            continue
        seen_clients.add(id(role_client))
        try:
            role_client.usage_callback = on_usage
        except Exception:
            pass

    say(f"scale start: {len(rows)}/{total} accepted, {len(rejected)} rejected attempts")

    writer_pool = ThreadPoolExecutor(max_workers=1)

    def run_writer_request(
        slots: list[Slot],
    ) -> tuple[dict[str, dict[str, str]], dict[str, str], float]:
        writer_started = time.time()
        results, errors = write_messages(
            slots,
            writer_client,
            batch_size=wave_size,
            workers=workers,
            max_attempts=writer_attempts,
            temperature=writer_temperature,
            exam_entries=exam_entries,
            progress=None,
        )
        return results, errors, round(time.time() - writer_started, 1)

    def schedule_next_wave(
        *,
        reserved: int,
        extra_candidates: list[Candidate],
        in_flight: bool,
    ) -> tuple[int, list[Slot], Any] | None:
        nonlocal pending, next_idx, next_wave_no
        completed_after_current = waves_done + (1 if in_flight else 0)
        if completed_after_current >= max_waves:
            return None
        remaining = total - len(rows) - reserved
        if remaining <= 0:
            return None
        wave_n = min(wave_size, remaining)
        if wave_n <= 0:
            return None
        history = _build_history_index(rows, extra_candidates)
        slots: list[Slot] = []
        for offset in range(wave_n):
            idx = next_idx + offset
            base = base_slots[(idx - 1) % len(base_slots)]
            avoid = _pick_avoid_examples(
                history, base.category, base.action, base.kind
            )
            slots.append(
                scale_slot(base_slots, idx, seed, rng, avoid_examples=avoid)
            )
        next_idx += wave_n
        next_wave_no += 1
        wave_no = next_wave_no
        say(
            f"wave {wave_no}: writer request for {len(slots)} slots; "
            f"accepted {len(rows)}/{total}"
        )
        fut = writer_pool.submit(run_writer_request, slots)
        pending = (wave_no, slots, fut)
        return pending

    try:
        while len(rows) < total and waves_done < max_waves:
            if current_candidates is None:
                if pending is None:
                    schedule_next_wave(
                        reserved=0, extra_candidates=[], in_flight=False
                    )
                if pending is None:
                    break
                wave_no, slots, fut = pending
                pending = None
                writer_results, writer_errors, writer_seconds = fut.result()
                current_writer_seconds = writer_seconds
                current_writer_model = str(
                    getattr(writer_client, "last_model_used", None)
                    or getattr(writer_client, "model", "unknown")
                )
                say(f"wave {wave_no}: writer done in {writer_seconds}s")
                process_started = time.time()
                current_candidates = _process_written_wave(
                    slots,
                    writer_results,
                    writer_errors,
                    accepted_entries=accepted_entries,
                    rejected=rejected,
                    rejected_path=rejected_path,
                    exam_entries=exam_entries,
                    client=writer_retry_client,
                    retry_duplicates=retry_duplicates,
                    writer_temperature=writer_temperature,
                    wave_size=wave_size,
                    workers=workers,
                    writer_attempts=writer_attempts,
                    progress=lambda m, w=wave_no: say(f"wave {w}: {m}"),
                )
                say(
                    f"wave {wave_no}: candidates ready in "
                    f"{round(time.time() - process_started, 1)}s "
                    f"({len(current_candidates)} kept)"
                )
                current_wave_no = wave_no
                schedule_next_wave(
                    reserved=len(current_candidates),
                    extra_candidates=current_candidates,
                    in_flight=True,
                )

            wave_no = current_wave_no or next_wave_no
            candidates = current_candidates or []
            label_seconds = 0.0
            if candidates:
                label_rows = [
                    {"id": c.slot.id, "previous": c.previous, "message": c.message}
                    for c in candidates
                ]

                def run_vote(
                    vote_idx: int,
                ) -> tuple[dict[str, dict[str, str]], dict[str, str], float]:
                    vote_client = labeller_clients[vote_idx]
                    vote_started = time.time()
                    labels, label_errors = run_label_pass(
                        label_rows,
                        vote_client,
                        batch_size=batch_label,
                        workers=workers,
                        max_attempts=label_attempts,
                        progress=lambda m, v=vote_idx + 1, w=wave_no: say(
                            f"wave {w} vote {v}: {m}"
                        ),
                    )
                    elapsed_vote = round(time.time() - vote_started, 1)
                    say(f"wave {wave_no} vote {vote_idx + 1} done in {elapsed_vote}s")
                    return labels, label_errors, elapsed_vote

                label_started = time.time()
                use_parallel_votes = (
                    parallel_votes
                    and votes > 1
                    and len({id(c) for c in labeller_clients}) >= votes
                )
                if use_parallel_votes:
                    with ThreadPoolExecutor(max_workers=votes) as vote_pool:
                        vote_futures = [
                            vote_pool.submit(run_vote, i) for i in range(votes)
                        ]
                        vote_results = [fut.result() for fut in vote_futures]
                else:
                    vote_results = [run_vote(i) for i in range(votes)]
                passes = []
                vote_seconds = []
                for labels, label_errors, elapsed_vote in vote_results:
                    passes.append((labels, label_errors))
                    vote_seconds.append(elapsed_vote)
                label_seconds = round(time.time() - label_started, 1)
                current_labeller_models = [
                    str(
                        getattr(c, "last_model_used", None)
                        or getattr(c, "model", "unknown")
                    )
                    for c in labeller_clients
                ]
                say(
                    f"wave {wave_no}: label done in {label_seconds}s "
                    f"(votes {vote_seconds})"
                )

                for cand in candidates:
                    if len(rows) >= total:
                        break
                    slot = cand.slot
                    vote_labels: list[dict[str, str]] = []
                    missing: list[str] = []
                    for v_idx, (labels, label_errors) in enumerate(passes):
                        if slot.id in labels:
                            vote_labels.append(labels[slot.id])
                        else:
                            missing.append(
                                label_errors.get(
                                    slot.id, f"vote_{v_idx + 1}_missing"
                                )
                            )
                    if len(vote_labels) < votes:
                        rec = _rejection(
                            slot,
                            cand.attempt,
                            ["label_missing:" + ",".join(missing)],
                            message=cand.message,
                            previous=cand.previous,
                            noise_ops=cand.noise_ops,
                            blind_votes=vote_labels,
                        )
                        rejected.append(rec)
                        _append_jsonl(rejected_path, rec)
                        continue

                    label, consensus_reason = consensus_labels(vote_labels)
                    if label is None:
                        rec = _rejection(
                            slot,
                            cand.attempt,
                            [consensus_reason or "no_consensus"],
                            message=cand.message,
                            previous=cand.previous,
                            noise_ops=cand.noise_ops,
                            blind_votes=vote_labels,
                        )
                        rejected.append(rec)
                        _append_jsonl(rejected_path, rec)
                        continue

                    dup = duplicate_reason(cand.message, accepted_entries)
                    if dup:
                        rec = _rejection(
                            slot,
                            cand.attempt,
                            [dup],
                            message=cand.message,
                            previous=cand.previous,
                            noise_ops=cand.noise_ops,
                            blind_votes=vote_labels,
                        )
                        rejected.append(rec)
                        _append_jsonl(rejected_path, rec)
                        continue

                    gate_reasons = target_gate(slot, label)
                    row_writer_model = (
                        current_writer_model
                        if cand.attempt == 0
                        else str(
                            getattr(writer_retry_client, "last_model_used", None)
                            or current_writer_model
                        )
                    )
                    row = _accepted_row(
                        slot,
                        cand.attempt,
                        cand,
                        label,
                        vote_labels,
                        teacher_label,
                        gate_reasons,
                        writer_model=row_writer_model,
                        labeller_models=current_labeller_models,
                    )
                    rows.append(row)
                    _append_jsonl(jsonl_path, row)
                    norm = normalize_text(cand.message)
                    accepted_entries.append(
                        (norm, char_ngrams(norm), len(norm.split()), slot.id)
                    )

            waves_done += 1
            summary = _build_summary(
                total=total,
                quotas=quotas,
                rows=rows,
                rejected=rejected,
                waves=waves_done,
                started=started,
                model=teacher_label,
                seed=seed,
                votes=votes,
                usage=usage_totals,
            )
            _write_summary(summary_path, summary)
            say(
                f"wave {wave_no} done: {len(rows)}/{total} accepted, "
                f"{len(rejected)} rejected attempts, {round(time.time() - started, 1)}s "
                f"(writer {current_writer_seconds}s, label {label_seconds}s)"
            )
            current_candidates = None
            current_wave_no = None
    finally:
        writer_pool.shutdown(wait=True)

    summary = _build_summary(
        total=total,
        quotas=quotas,
        rows=rows,
        rejected=rejected,
        waves=waves_done,
        started=started,
        model=teacher_label,
        seed=seed,
        votes=votes,
        usage=usage_totals,
    )
    summary["files"] = {
        "jsonl": str(jsonl_path),
        "rejected": str(rejected_path),
        "summary": str(summary_path),
    }
    _write_summary(summary_path, summary)
    return summary


# ---------------------------------------------------------------------------
# CLI


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Generate scaled Firstword v2 synthetic data")
    ap.add_argument("--base-url", default="")
    ap.add_argument("--model", default=os.environ.get("SYNTHETIC_MODEL", "openai/DeepSeek-V4.1-Flash-1214"))
    ap.add_argument(
        "--backend",
        choices=("local", "opencode", "opencode-go"),
        default=os.environ.get("SYNTHETIC_BACKEND", "local"),
        help="teacher backend: local OpenAI-compatible gateway, OpenCode CLI, or OpenCode Go direct API",
    )
    ap.add_argument("--out-dir", default="work/synthetic")
    ap.add_argument("--total", type=int, default=25000)
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--wave-size", type=int, default=None, help="slots per writer request/wave")
    ap.add_argument("--batch-label", type=int, default=None, help="rows per labeller request")
    ap.add_argument("--workers", type=int, default=1, help="concurrent teacher calls (default 1 for local model)")
    ap.add_argument("--votes", type=int, default=2)
    ap.add_argument("--max-waves", type=int, default=100000)
    ap.add_argument("--temperature", type=float, default=0.9)
    ap.add_argument(
        "--writer-attempts",
        type=int,
        default=None,
        help="writer retry attempts for missing/invalid rows",
    )
    ap.add_argument(
        "--label-attempts",
        type=int,
        default=None,
        help="labeller retry attempts for missing/invalid rows",
    )
    ap.add_argument(
        "--no-retry-duplicates",
        dest="retry_duplicates",
        action="store_false",
        default=True,
        help="drop duplicate candidates immediately instead of retrying writer once",
    )
    ap.add_argument("--reasoning-effort", default=os.environ.get("SYNTHETIC_REASONING_EFFORT", "low"))
    ap.add_argument("--timeout", type=int, default=int(os.environ.get("SYNTHETIC_TIMEOUT", "1800")))
    ap.add_argument(
        "--opencode-writer",
        default=os.environ.get(
            "SYNTHETIC_OPENCODE_WRITER",
            "opencode/iceman-free,opencode/flint-v1.1-free,"
            "opencode/muse-ember-1.1-free:minimal,opencode/hy4-flash-free,"
            "opencode/nemotron-3.5-super-vl-free:none",
        ),
        help="comma-separated primary,fallback OpenCode model[:variant] specs for writer",
    )
    ap.add_argument(
        "--opencode-writer-retry",
        default=os.environ.get(
            "SYNTHETIC_OPENCODE_WRITER_RETRY",
            "opencode/flint-v1.1-free,opencode/iceman-free,"
            "opencode/muse-ember-1.1-free:minimal,"
            "opencode/nemotron-3.5-super-vl-free:none",
        ),
        help="OpenCode model[:variant] specs for duplicate retry writer",
    )
    ap.add_argument(
        "--opencode-labeller-1",
        default=os.environ.get(
            "SYNTHETIC_OPENCODE_LABELLER_1",
            "opencode/flint-v1.1-free,opencode/iceman-free,"
            "opencode/muse-ember-1.1-free:minimal,"
            "opencode/nemotron-3.5-super-vl-free:none",
        ),
        help="OpenCode model[:variant] specs for blind labeller vote 1",
    )
    ap.add_argument(
        "--opencode-labeller-2",
        default=os.environ.get(
            "SYNTHETIC_OPENCODE_LABELLER_2",
            "opencode/muse-ember-1.1-free:minimal,opencode/iceman-free,"
            "opencode/flint-v1.1-free,"
            "opencode/nemotron-3.5-super-vl-free:none",
        ),
        help="OpenCode model[:variant] specs for blind labeller vote 2",
    )
    ap.add_argument(
        "--opencode-timeout",
        type=int,
        default=int(os.environ.get("SYNTHETIC_OPENCODE_TIMEOUT", "120")),
        help="seconds per OpenCode process attempt",
    )
    ap.add_argument(
        "--opencode-label-timeout",
        type=int,
        default=int(os.environ.get("SYNTHETIC_OPENCODE_LABEL_TIMEOUT", "180")),
        help="seconds per OpenCode labeller process attempt",
    )
    ap.add_argument(
        "--opencode-cooldown",
        type=int,
        default=int(os.environ.get("SYNTHETIC_OPENCODE_COOLDOWN", "900")),
        help="seconds to skip an OpenCode model after a timeout/error",
    )
    ap.add_argument(
        "--opencode-rounds",
        type=int,
        default=int(os.environ.get("SYNTHETIC_OPENCODE_ROUNDS", "1")),
        help="rounds over the OpenCode model fallback list per call",
    )
    a = ap.parse_args(argv)
    if a.wave_size is not None:
        wave_size = a.wave_size
    elif a.backend == "opencode":
        wave_size = 25
    elif a.backend == "opencode-go":
        wave_size = 50
    else:
        wave_size = 300
    if a.batch_label is not None:
        batch_label = a.batch_label
    elif a.backend in ("opencode", "opencode-go"):
        batch_label = 25
    else:
        batch_label = 100

    if a.backend == "opencode":
        common = dict(
            timeout=a.opencode_timeout,
            max_rounds=a.opencode_rounds,
            cooldown_seconds=a.opencode_cooldown,
        )
        writer_client = OpenCodeClient(a.opencode_writer, **common)
        writer_retry_client = OpenCodeClient(a.opencode_writer_retry, **common)
        label_common = dict(common, timeout=a.opencode_label_timeout)
        labeller_clients = [
            OpenCodeClient(a.opencode_labeller_1, **label_common),
            OpenCodeClient(a.opencode_labeller_2, **label_common),
        ]
        summary = run_scale(
            writer_client,
            a.out_dir,
            total=a.total,
            seed=a.seed,
            wave_size=wave_size,
            batch_label=batch_label,
            workers=a.workers,
            votes=a.votes,
            max_waves=a.max_waves,
            writer_temperature=a.temperature,
            retry_duplicates=a.retry_duplicates,
            writer_attempts=(
                a.writer_attempts if a.writer_attempts is not None else 2
            ),
            label_attempts=(
                a.label_attempts if a.label_attempts is not None else 1
            ),
            writer_client=writer_client,
            writer_retry_client=writer_retry_client,
            labeller_clients=labeller_clients,
            parallel_votes=True,
        )
    elif a.backend == "opencode-go":
        base_url = (
            a.base_url
            or os.environ.get("OPENCODE_GO_BASE_URL")
            or "https://opencode.ai/inference/go/openai/v1"
        )
        api_key = os.environ.get("OPENCODE_GO_API_KEY") or os.environ.get(
            "SYNTHETIC_API_KEY"
        )
        if not api_key:
            ap.error("set OPENCODE_GO_API_KEY")
        model = a.model
        if model == "openai/DeepSeek-V4.1-Flash-1214":
            model = "deepseek-v4.1-flash"
        session = os.environ.get("OPENCODE_GO_SESSION") or (
            f"firstword-synthetic-{a.seed}"
        )
        client = ChatClient(
            base_url=base_url,
            api_key=api_key,
            model=model,
            timeout=a.timeout,
            max_retries=2,
            reasoning_effort=a.reasoning_effort or None,
            extra_headers={
                "User-Agent": "firstword-synthetic/1.0",
                "x-opencode-session": session,
            },
            bifrost_header=False,
            fatal_errors=True,
        )
        summary = run_scale(
            client,
            a.out_dir,
            total=a.total,
            seed=a.seed,
            wave_size=wave_size,
            batch_label=batch_label,
            workers=a.workers,
            votes=a.votes,
            max_waves=a.max_waves,
            writer_temperature=a.temperature,
            retry_duplicates=a.retry_duplicates,
            writer_attempts=(
                a.writer_attempts if a.writer_attempts is not None else 2
            ),
            label_attempts=(
                a.label_attempts if a.label_attempts is not None else 2
            ),
            parallel_votes=True,
        )
    else:
        base_url = a.base_url or os.environ.get("SYNTHETIC_BASE_URL") or os.environ.get("BIFROST_BASE_URL") or os.environ.get("OPENAI_BASE_URL")
        api_key = os.environ.get("SYNTHETIC_API_KEY") or os.environ.get("BIFROST_API_KEY") or os.environ.get("OPENAI_API_KEY")
        if not base_url:
            ap.error("set --base-url or SYNTHETIC_BASE_URL/BIFROST_BASE_URL/OPENAI_BASE_URL")
        if not api_key:
            ap.error("set SYNTHETIC_API_KEY/BIFROST_API_KEY/OPENAI_API_KEY")
        client = ChatClient(
            base_url=base_url,
            api_key=api_key,
            model=a.model,
            timeout=a.timeout,
            reasoning_effort=a.reasoning_effort or None,
        )
        summary = run_scale(
            client,
            a.out_dir,
            total=a.total,
            seed=a.seed,
            wave_size=wave_size,
            batch_label=batch_label,
            workers=a.workers,
            votes=a.votes,
            max_waves=a.max_waves,
            writer_temperature=a.temperature,
            retry_duplicates=a.retry_duplicates,
            writer_attempts=(
                a.writer_attempts if a.writer_attempts is not None else 3
            ),
            label_attempts=(
                a.label_attempts if a.label_attempts is not None else 3
            ),
        )
    print(json.dumps({
        "accepted": summary["accepted"],
        "target_total": summary["target_total"],
        "rejected_attempts": summary["rejected_attempts"],
        "waves": summary["waves"],
        "finished": summary["finished"],
        "elapsed_seconds": summary["elapsed_seconds"],
        "coverage": summary["coverage"],
        "files": summary.get("files", {}),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
