import hashlib
import json
import random
import subprocess
import types
from dataclasses import replace

import pytest

from firstword.v2.synthetic import client as client_module
from firstword.v2.synthetic.client import (
    OpenCodeClient,
    OpenCodeQuotaError,
    parse_opencode_models,
)
from firstword.v2.synthetic.pipeline import (
    build_writer_messages,
    char_ngrams,
    normalize_text,
)
from firstword.v2.synthetic.planner import build_pilot_slots
from firstword.v2.synthetic import scale


def test_scale_quotas_match_total_and_cover_all_categories():
    base = build_pilot_slots()
    quotas = scale.scale_quotas(250, seed=13, base_slots=base)
    for dim in ("category", "action", "kind", "language", "noise_profile"):
        assert sum(quotas[dim].values()) == 250
    assert sum(quotas["hinglish_mode"].values()) == quotas["language"]["hinglish"]
    assert sum(quotas["pair_subtype"].values()) == quotas["kind"]["follow_up"]
    assert set(quotas["category"]) == {s.category for s in base}
    assert all(v > 0 for v in quotas["category"].values())


def test_scale_slot_cycles_blueprint_with_unique_ids_and_seeds():
    base = build_pilot_slots()
    rng = random.Random(7)
    slots = [scale.scale_slot(base, idx, 13, rng) for idx in range(1, 205)]
    assert len({s.id for s in slots}) == len(slots)
    assert len({s.seed for s in slots}) == len(slots)
    assert slots[0].category == base[0].category
    assert slots[100].category == base[0].category
    assert slots[101].category == base[1].category
    assert slots[0].language == base[0].language
    assert slots[0].noise_profile == base[0].noise_profile
    assert slots[0].id == "scale0000001"


def test_writer_prompt_includes_avoid_examples_and_rule():
    slot = replace(build_pilot_slots()[0], avoid_examples=("old message one", "old message two"))
    messages = build_writer_messages([slot])
    user = messages[1]["content"]
    assert "do not duplicate or closely paraphrase these existing messages" in user
    assert "old message one" in user
    assert "write a clearly different message with a fresh wording and angle" in user


def test_history_examples_select_recent_bucket_messages():
    rows = [
        {"target_category": "general", "target_action": "none", "target_kind": "greeting", "text": "hello there"},
        {"target_category": "general", "target_action": "none", "target_kind": "greeting", "text": "thanks a lot"},
    ]
    index = scale._build_history_index(rows)
    assert scale._pick_avoid_examples(index, "general", "none", "greeting", limit=2) == (
        "hello there",
        "thanks a lot",
    )
    assert scale._pick_avoid_examples(index, "general", "none", "topic") == ()


def test_duplicate_candidates_are_retried_with_negative_example(tmp_path, monkeypatch):
    slot = build_pilot_slots()[0]
    duplicate = "write a short leave note for work"
    norm = normalize_text(duplicate)
    accepted_entries = [(norm, char_ngrams(norm), len(norm.split()), "syn001")]
    writer_calls = []

    monkeypatch.setattr(
        scale,
        "apply_noise",
        lambda message, **kwargs: types.SimpleNamespace(text=message, ops=()),
    )
    monkeypatch.setattr(scale, "validate_noisy_candidate", lambda *args, **kwargs: [])

    def fake_write(slots, client, *, batch_size, workers, max_attempts, temperature, exam_entries, progress=None):
        writer_calls.append((slots, temperature))
        return {s.id: {"message": "draft a different note about my leave", "previous": ""} for s in slots}, {}

    monkeypatch.setattr(scale, "write_messages", fake_write)
    rejected = []
    kept = scale._process_written_wave(
        [slot],
        {slot.id: {"message": duplicate, "previous": ""}},
        {},
        accepted_entries=accepted_entries,
        rejected=rejected,
        rejected_path=tmp_path / "rejected.jsonl",
        exam_entries=[],
        client=types.SimpleNamespace(model="fake"),
        retry_duplicates=True,
        writer_temperature=0.9,
        wave_size=400,
        workers=1,
        progress=None,
    )
    assert len(writer_calls) == 1
    assert duplicate in writer_calls[0][0][0].avoid_examples
    assert len(kept) == 1
    assert kept[0].attempt == 1
    assert kept[0].message == "draft a different note about my leave"
    assert rejected and rejected[0]["reasons"][0].startswith("duplicate:")


def test_parse_opencode_models_and_events(monkeypatch):
    assert parse_opencode_models("a/b:low, c/d") == (("a/b", "low"), ("c/d", None))
    calls = []
    events = [
        {"type": "step_start"},
        {"type": "text", "part": {"text": '[{"id":"syn001","message":"hi"}]'}},
        {
            "type": "step_finish",
            "part": {
                "reason": "stop",
                "tokens": {"total": 10, "input": 6, "output": 3, "reasoning": 1},
            },
        },
    ]

    class Proc:
        returncode = 0
        stderr = ""
        stdout = "\n".join(json.dumps(e) for e in events) + "\n"

    def fake_run(cmd, capture_output, text, timeout, env=None):
        calls.append(cmd)
        assert env and env.get("OPENCODE_CONFIG_DIR")
        return Proc()

    monkeypatch.setattr(client_module.subprocess, "run", fake_run)
    seen = []
    client = OpenCodeClient(
        "opencode/muse-ember-1.1-free:minimal",
        timeout=30,
        usage_callback=seen.append,
    )
    text = client.chat([{"role": "user", "content": "hello"}], usage_label="writer")
    assert text == '[{"id":"syn001","message":"hi"}]'
    assert client.last_model_used == "opencode/muse-ember-1.1-free:minimal"
    assert "--variant" in calls[0] and "minimal" in calls[0]
    assert seen[0]["label"] == "writer"
    assert seen[0]["usage"]["total_tokens"] == 10


def test_opencode_client_falls_back_and_cools_down_failed_model(monkeypatch):
    calls = []

    class Proc:
        returncode = 0
        stderr = ""
        stdout = json.dumps(
            {
                "type": "text",
                "part": {"text": "fallback ok"},
            }
        )

    def fake_run(cmd, capture_output, text, timeout, env=None):
        calls.append(cmd)
        model = cmd[cmd.index("--model") + 1]
        if model == "opencode/bad":
            raise subprocess.TimeoutExpired(cmd, timeout)
        return Proc()

    monkeypatch.setattr(client_module.subprocess, "run", fake_run)
    client = OpenCodeClient(
        "opencode/bad:low,opencode/good:none",
        timeout=1,
        cooldown_seconds=60,
    )
    assert client.chat([{"role": "user", "content": "x"}]) == "fallback ok"
    assert client.last_model_used == "opencode/good:none"
    assert len(calls) == 2
    assert client.chat([{"role": "user", "content": "y"}]) == "fallback ok"
    assert len(calls) == 3
    assert calls[-1][calls[-1].index("--model") + 1] == "opencode/good"


def test_opencode_client_detects_free_quota_error(monkeypatch):
    class Proc:
        returncode = 1
        stdout = ""
        stderr = '"error":{"type":"FreeUsageLimitError"}'

    def fake_run(cmd, capture_output, text, timeout, env=None):
        return Proc()

    monkeypatch.setattr(client_module.subprocess, "run", fake_run)
    client = OpenCodeClient("opencode/iceman-free", timeout=1)
    with pytest.raises(OpenCodeQuotaError):
        client.chat([{"role": "user", "content": "x"}])


def test_run_scale_fake_teacher_end_to_end(tmp_path, monkeypatch):
    base = build_pilot_slots()
    store = {}
    writer_seen = set()
    labeller_seen = set()

    def uniq(slot):
        digest = hashlib.sha1(slot.id.encode()).hexdigest()[:24]
        return "".join(chr(ord("a") + int(c, 16) % 26) for c in digest)

    def fake_write(slots, client, *, batch_size, workers, max_attempts, temperature, exam_entries, progress=None):
        out = {}
        writer_seen.add(client.model)
        for slot in slots:
            store[slot.id] = slot
            u = uniq(slot)
            hindi = "kya yeh thoda theek hai batao" if slot.language == "hinglish" else ""
            if slot.kind == "greeting":
                msg = f"{slot.id} {u} hello" + (f" {hindi}" if hindi else "")
                prev = ""
            elif slot.kind == "unclear":
                msg = f"{slot.id} {u} explain something please" + (f" {hindi}" if hindi else "")
                prev = ""
            elif slot.kind == "follow_up":
                msg = f"{slot.id} {u} more details please" + (f" {hindi}" if hindi else "")
                prev = f"{slot.id} {u} previous message"
            else:
                msg = f"alpha topic {slot.id} {u}" + (f" {hindi}" if hindi else "")
                prev = ""
            out[slot.id] = {"message": msg, "previous": prev}
        return out, {}

    def fake_label(rows, client, *, batch_size, workers, max_attempts=3, progress=None):
        out = {}
        labeller_seen.add(client.model)
        for row in rows:
            slot = store[row["id"]]
            if slot.kind == "greeting":
                lab = dict(category="general", kind="greeting", action="none", topic="", chat_category="general", subject="")
            elif slot.kind == "unclear":
                lab = dict(category=slot.category, kind="unclear", action=slot.action, topic="", chat_category=slot.category, subject="")
            elif slot.kind == "follow_up":
                lab = dict(category=slot.category, kind="follow_up", action=slot.action, topic="", chat_category=slot.category, subject="previous")
            else:
                lab = dict(category=slot.category, kind="topic", action=slot.action, topic="alpha topic", chat_category=slot.category, subject="alpha topic")
            out[row["id"]] = lab
        return out, {}

    def fake_noise(message, *, seed, profile, hinglish, category, attempt=0):
        ops = ("typo:replace",) if profile in ("typo", "heavy") else ()
        return types.SimpleNamespace(text=message, ops=ops)

    monkeypatch.setattr(scale, "write_messages", fake_write)
    monkeypatch.setattr(scale, "run_label_pass", fake_label)
    monkeypatch.setattr(scale, "apply_noise", fake_noise)

    class FakeClient:
        def __init__(self, model="fake"):
            self.model = model

    writer = FakeClient("writer")
    retry_client = FakeClient("retry")
    labeller_1 = FakeClient("label1")
    labeller_2 = FakeClient("label2")
    summary = scale.run_scale(
        writer,
        tmp_path,
        total=100,
        seed=13,
        wave_size=25,
        batch_label=25,
        votes=2,
        max_waves=20,
        writer_client=writer,
        writer_retry_client=retry_client,
        labeller_clients=[labeller_1, labeller_2],
        parallel_votes=True,
        progress=None,
    )
    assert writer_seen == {"writer"}
    assert labeller_seen == {"label1", "label2"}
    assert summary["accepted"] == 100 and summary["finished"] is True
    assert summary["coverage"] == {
        "missing_categories": [],
        "missing_actions": [],
        "missing_kinds": [],
    }
    lines = [json.loads(line) for line in (tmp_path / "synthetic.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 100
    assert len({row["id"] for row in lines}) == 100
    for row in lines:
        if row["kind"] == "topic":
            assert row["topic"] in row["text"]
