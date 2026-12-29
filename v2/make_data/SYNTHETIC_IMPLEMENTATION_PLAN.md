# Synthetic pilot implementation plan (Firstword v2)

Date: 2026-12-26
Strategy reference: `v2/make_data/SYNTHETIC_DATA_STRATEGY.md`
Scope: build the strategy as a reusable generator, generate a 100-row pilot with action labels for review, and record a strategy → implementation traceability matrix.

## 1. Objective and deliverables

Build an executable synthetic data factory from the strategy and produce exactly **100 reviewed pilot rows** spanning all 33 categories, all 10 actions, 4 kinds, English + Hinglish, and human-like surface noise.

| Deliverable | Path | State |
|---|---|---|
| Strategy document (reference) | `v2/make_data/SYNTHETIC_DATA_STRATEGY.md` | written |
| Implementation plan + traceability | `v2/make_data/SYNTHETIC_IMPLEMENTATION_PLAN.md` | this file |
| Generator package | `src/firstword/v2/synthetic/` | built |
| Unit tests | `tests/test_v2_synthetic.py` | built, 11 passing |
| Pilot data + labels (machine readable) | `v2/make_data/pilot/synthetic_100.jsonl` | generated (100 rows) |
| Pilot review table (human readable) | `v2/make_data/pilot/review.md` | generated |
| Rejected attempt log | `v2/make_data/pilot/rejected.jsonl` | generated (15 attempts) |
| Run metadata | `v2/make_data/pilot/summary.json` | generated |
| Scaled data output (in progress) | `work/synthetic/synthetic.jsonl` | running (seeded with 100 pilot rows; target 25,000) |

Out of scope for this pilot (deferred strategy phases): full 25k-row scale-up, `data.py`/`pair.py` training integration, new sealed real Hinglish test set, and human κ audit with two annotators. The generated review artifacts are intentionally reviewable before training integration.

## 2. Architecture

```text
src/firstword/v2/synthetic/
├── __init__.py        # public exports
├── rubric.py          # ontology, action rubric/cues, situations, personas, styles, Hinglish lexicons, exam paths
├── planner.py         # deterministic 100-slot quota planner (category × action × kind × language × noise)
├── noise.py           # deterministic surface noise layer (keyboard typos, style, Hinglish variants)
├── client.py          # OpenAI-compatible HTTP client (Bifrost/OpenAI-style endpoints), retries, redaction
├── pipeline.py        # writer prompts, blind labeller prompts, parsing, validators, consensus, dedupe, export
├── __main__.py        # CLI: python -m firstword.v2.synthetic ...
└── ...
tests/test_v2_synthetic.py
```

Design rules:

- **Reuse the canonical ontology**: import `CATEGORIES`, `KINDS`, `ACTIONS` from `src/firstword/v2/labels.py`; use `v2/label/LABEL_PROMPT.md` as the blind labelling rubric (adapted to remove `topic_inferred` and rename `topic_copied` → `topic`).
- **Separate meaning from surface**: the writer produces natural wording; deterministic noise layer produces typos/casing/Hinglish variants; blind labeller labels the final noisy text.
- **Stdlib only** for the generator (no new runtime dependencies).
- **No secrets in files/logs**: API key passed via environment variable and never written to artifacts or error text.
- **Deterministic planning and noise**: fixed seed; LLM sampling is the only nondeterministic element.

## 3. Pilot quotas (100 rows)

### 3.1 Categories

- `general`: **8** (all greeting slots)
- `personal_support`: **4** (including 2 `none` feeling slots)
- `math_reasoning`: **7** (all `solve` slots are pure calculations; `solve` is confined to this category)
- Nine low-quota categories: **2** each — `file_analysis`, `image_generation`, `document_generation`, `spirituality`, `farming`, `sports`, `entertainment`, `society`, `ideas`
- Remaining 21 categories: **3** each
- Total: `8 + 4 + 7 + 9×2 + 21×3 = 100`; every one of the 33 categories appears at least twice.

### 3.2 Actions

| Action | Count | Kind split (`topic` / `follow_up` / `unclear`) |
|---|---:|---|
| `find` | 12 | 11 / 0 / 1 |
| `explain` | 12 | 8 / 2 / 2 |
| `create` | 12 | 7 / 3 / 2 |
| `edit` | 10 | 3 / 6 / 1 |
| `summarize` | 9 | 8 / 0 / 1 |
| `fix` | 10 | 7 / 1 / 2 |
| `suggest` | 10 | 7 / 2 / 1 |
| `solve` | 7 | 7 / 0 / 0 |
| `do` | 8 | 7 / 1 / 0 |
| `none` | 10 | 8 greeting (`general`) + 2 topic (`personal_support`) |
| **Total** | **100** | |

Kind totals: `topic` 67, `follow_up` 15, `unclear` 10, `greeting` 8.

A max-flow assignment enforces curated allowed category–action pairs (e.g. `solve` only in `math_reasoning`; `none` only in `personal_support` or greeting `general`; `latest_info` only `find`; `coding` excludes `do`) and exact category quota counts. Per-pair flow capacities are 2 by default, 7 for `solve↔math_reasoning`, 3 for `find↔latest_info`, and 2 for `none↔personal_support`.

### 3.3 Language

- 70 English rows; **30 Hinglish rows** (one Hinglish slot in 30 of 33 categories, one per selected category).
- Hinglish mode split: `hindi_matrix` 12, `english_matrix` 12, `roman_hindi` 6.
- No Devanagari characters anywhere. Writer prompt requires at least two natural Hindi-in-Latin words per Hinglish row; validation requires at least two tokens for `hindi_matrix`/`roman_hindi` and at least one for `english_matrix`.

### 3.4 Human-like surface profiles

| Profile | Count | Deterministic surface layer |
|---|---:|---|
| `clean` | 25 | no deterministic perturbation (writer still writes natural persona/style) |
| `light` | 45 | style perturbation only: optional lowercase, punctuation drop, apostrophe drop, abbreviation/filler/emoji; Hinglish variant probability |
| `typo` | 20 | style perturbation + 1 keyboard typo (including small pointer words) |
| `heavy` | 10 | style perturbation + 2 typos + stronger emoji/abbreviation/filler variation |

Follow-up subtypes among the 15 `follow_up` slots: `hidden` 7, `change` 4, `detail` 4.

### 3.5 Slot metadata

Each slot records: `id`, `category`, `action`, `kind`, `language`, `hinglish_mode`, `persona`, `style`, `situation`, `noise_profile`, `pair_subtype`, `seed`.

## 4. Pipeline stages

1. **Plan slots** (`planner.py`)
   - Build 8 greeting slots.
   - Run Dinic max-flow over action counts → allowed categories → category quotas to assign 92 non-general slots.
   - Expand action assignments into kind slots from the action↔kind table; shuffle deterministically.
   - Assign 30 Hinglish slots/modes, 4 noise profiles, personas/styles/situations, and follow-up subtypes.
   - Verify quota invariants and allowed-pair rules.

2. **Write messages** (`pipeline.py` + `client.py`)
   - Batch slots (default 50) into a writer prompt containing: task rules (including explicit category guardrails and standalone-topic rule), schema instructions, and per-slot `id`, `kind` instruction, category + definition + category cue, action mandate + cue bank, language/mode instruction (explicit minimum Hindi-token requirement), persona, style, situation, length bounds (2–25 words), and no-PII constraint. Requests are sent sequentially (`--workers 1`): local serving handles one big request better than many concurrent ones.
   - For `follow_up`: writer returns `previous` (person's earlier message) and `message` (next message), following subtype `hidden`/`change`/`detail`; follow-up must not name the subject for hidden/change/detail.
   - Parse JSON robustly (fenced/mixed output); retry missing or invalid items per batch; enforce no Devanagari, 2–300 chars, no email/phone, not an exam copy.
   - Never ask the writer for labels beyond the target conditioning used for quotas.

3. **Apply human-like surface layer** (`noise.py`)
   - Deterministic RNG seeded per slot/attempt.
   - Keyboard typo ops: neighbour substitution (~45%), deletion (~20%), insertion (~20%), transposition (~15%); includes pointer/small words (`it`, `this`, `that`).
   - Hinglish variant substitutions (e.g. `chahiye→chaiye`, `nahi→nhi`, `kyu→kyun`, `karo→kro`, `mujhe→muje`, `batao→btao`, `accha→acha`, `theek→thik`, `yaar→yr`) on Hinglish slots.
   - Style layer: lowercasing, terminal punctuation removal, apostrophe drop, chat abbreviations (`u`, `pls`, `thx`, `idk`, `btw`, `lol`), filler prefix (`hey`, `so`, `please`, `yaar`), emoji (skipped for serious categories `urgent`, `health`, `legal`, `personal_support`).
   - Record `noise_ops` per row; apply noise **before** blind labelling so the topic span is copied from the final noisy string.

4. **Blind labelling** (`pipeline.py`)
   - Use adapted `LABEL_PROMPT.md` rules (no `topic_inferred`) + pair-aware rules from `make_data.py` (adapted `topic` name).
   - Batches contain only `id`, `previous`, `message`; **no target labels** in the labelling prompt.
   - Request JSON objects with `id, category, kind, action, topic, chat_category, subject`; invalid or non-copied topic spans are retried within the label batch (up to 3 attempts).
   - Run `--votes` blind passes (default 2) per batch (default 50 rows), one sequential request at a time; parse; retry missing/invalid rows.
   - Validate raw labels: enum membership; greeting → `none` + empty topic; topic exact substring (case-insensitive slice from final message), 1–9 words; empty topic for `unclear`; follow-up can have empty or copied topic.

5. **Consensus, target gate, and dedupe**
   - Blind consensus requires all votes agree on `action` (strategy §7); the other fields are kept from the first valid blind vote. Per-field disagreements are stored in `blind_votes` and `blind_disagreement_fields` and flagged `needs_review=true`.
   - Target gate: computed for every accepted candidate as audit metadata (`target_gate` compares the blind label with the slot target). Per strategy §7, stable blind consensus is not forced to the target: target mismatches are re-bucketed, kept with the blind label, recorded as `target_match=false` + `target_gate_reasons`, and shown in the review table.
   - Reject and log attempts with reasons: missing/deformed writer output, invalid label, action non-consensus, Devanagari/PII/exam collision, duplicate/near-duplicate (normalized exact hash + char-4-gram Jaccard ≥ 0.75), duplicate against prior accepted rows.
   - Retry rejected slots in rounds (bounded) until 100 accepted; preserve rejected attempts in `pilot/rejected.jsonl`. A `.pilot_state.json` checkpoint is written after each round for resume and removed on completion.

6. **Export**
   - `pilot/synthetic_100.jsonl`: one accepted row per line.
   - `pilot/review.md`: summary tables + 100-row review table (labels, topic, language, noise, message, previous for follow-ups, flags).
   - `pilot/summary.json`: counts, quotas, retries, rejection reasons, model/rubric metadata, agreement stats.
   - No secrets in any artifact.

## 5. Row schema for review JSONL

Required training-compatible fields:
`id`, `text`, `previous` ("" for standalone), `category`, `kind`, `action`, `topic` (exact copied substring or ""), `chat_category`, `subject`, `source`, `language`, `hinglish_mode`, `persona`, `style`, `situation`, `noise_profile`, `noise_ops`, `target_category`, `target_action`, `target_kind`, `pair_subtype`, `blind_votes`, `vote_count`, `consensus`, `blind_unanimous`, `blind_disagreement_fields`, `target_match`, `target_gate_reasons`, `needs_review`, `rubric_version`, `teacher_model`.

Note: for `follow_up` rows `target_category` is the chat/context category, while the model’s `category` head uses the blind label from `LABEL_PROMPT.md` (typically `general`); `chat_category` carries the context category for the pair/look-back path.

## 6. Acceptance gates for the pilot

- [ ] Exactly 100 accepted rows, unique normalized texts, no near-duplicates.
- [ ] All 33 categories, all 10 actions, all 4 kinds present; planned quotas are slot targets and realized blind-label counts are reported separately (re-bucketing may shift counts).
- [ ] 70 English / 30 Hinglish; Hinglish modes 12/12/6; no Devanagari.
- [ ] Noise profiles 25/45/20/10; every `typo`/`heavy` row records at least one typo or Hinglish variant op.
- [ ] Every label passes enum/span/consistency validators.
- [ ] Blind action consensus achieved for every accepted row; re-bucketed rows are explicitly flagged and visible in the review.
- [ ] Exam leakage check: no normalized/near match to the six exam files (`EXAMS`).
- [ ] No email addresses/phone numbers; length limits respected.
- [ ] Review artifacts exist and match each other (JSONL count = Markdown rows = 100).
- [ ] Unit tests pass (`uvx pytest tests/test_v2_synthetic.py -q`) and package compiles.

## 7. Commands

```bash
# focused unit tests (stdlib package; pytest via uvx)
uvx pytest tests/test_v2_synthetic.py -q

# compile check
python3.14 -m compileall -q src/firstword/v2/synthetic

# run the pilot (endpoint/key supplied via environment, never committed)
SYNTHETIC_BASE_URL=http://<gateway>/v1 \
SYNTHETIC_API_KEY=<key> \
PYTHONPATH=src python3.14 -m firstword.v2.synthetic \
  --model openai/DeepSeek-V4.1-Flash-1214 \
  --out-dir v2/make_data/pilot \
  --limit 100 --votes 2 --workers 1 --batch-writer 50 --batch-label 50 \
  --reasoning-effort low --temperature 0.9 --max-rounds 8 --timeout 1200
```

The endpoint currently served by the environment is the Bifrost gateway with `openai/DeepSeek-V4.1-Flash-1214`; the client also sends `x-bf-vk` for Bifrost compatibility and works with any OpenAI-compatible `/chat/completions` endpoint via env/args.

Measured `reasoning_effort` tradeoff (2026-12-26, small gateway trials): default effort took ~36.6s for a 3-slot writer call and ~105s for a 3-row labeller call; `low` took ~15.2s and ~30.4s on the same task (~2.4–3.5× faster). After adding `ACTION_MANDATES`/category cues, an 8-slot writer call took 34.9s and an 8-row labeller call 98.1s at `low`; 10-slot trial calls took ~124s writer / ~161s labeller. Quality is enforced by the blind consensus and target gates, with rejected rows retried in later rounds.

Local-serving scheduling note: the served model is a local DGX Spark endpoint, so the generator's defaults are `--workers 1`, `--batch-writer 50`, `--batch-label 50`, per-request `--timeout 1200`, and `max_tokens=30000`. This avoids concurrent-request contention and makes a small number of big sequential calls. A first concurrent run (`--workers 3`, 10-row batches) completed 100 writer messages but two labeller batches timed out; it was stopped and rerun with sequential big requests.

Scale runner (`src/firstword/v2/synthetic/scale.py`) repeats the 100-row blueprint to an arbitrary total with large sequential waves (`--wave-size 200` writer slots, `--batch-label 100` labeller rows, `--workers 1`), appends rows incrementally to `work/synthetic/synthetic.jsonl`, writes `rejected.jsonl`/`summary.json`, and resumes automatically from existing JSONL. It reports target quotas vs realized blind-label counts and coverage gaps.

```bash
PYTHONPATH=src python3.14 -m firstword.v2.synthetic.scale \
  --model openai/DeepSeek-V4.1-Flash-1214 \
  --out-dir work/synthetic \
  --total 25000 --seed 13 \
  --wave-size 200 --batch-label 100 --workers 1 --votes 2 \
  --reasoning-effort low --timeout 1800 --max-waves 100000 --temperature 0.9
```

## 8. Strategy → implementation traceability (validate built vs strategy)

| Strategy section | Requirement | Implementation | Verification | Status |
|---|---|---|---|---|
| §1 action rubric | Frozen action definitions/precedence; reuse canonical ontology | `rubric.py` (`ACTION_RULES`, cues) + `LABEL_PROMPT.md` adaptation | planned tests assert rubric/ontology wiring; pilot labels reviewed | to verify |
| §2 quotas | 100-slot pilot spanning 33 cats, 10 actions, 4 kinds, 30% Hinglish, noise mix | `planner.py` max-flow + quota tables | `test_pilot_quotas`; summary counts | to verify |
| §3 meaning layer | Writer conditioned on category/action/kind/language/persona/style/situation; no labels returned as truth | `pipeline.py` writer prompt; `client.py` | `test_writer_prompt_conditioning`; run output | to verify |
| §4 Hinglish | 3 modes; Latin-only; lexicon/variants; no Devanagari | `rubric.py` lexicons/modes; `noise.py` variants; validation | `test_hinglish_modes_and_no_devanagari`; summary | to verify |
| §5 human-like layer | Keyboard typos, small-word typos, casing/punctuation, emoji, abbreviations, fillers; no heavy over-noise | `noise.py` + profiles | `test_noise_profiles_and_determinism`; pilot noise stats | to verify |
| §6 follow-ups | 15 follow-ups with previous, subtypes hidden/change/detail, pair-aware labels | `planner.py`, writer prompt, blind labeller pair rules | `test_follow_up_slots`; pilot review rows | to verify |
| §7 action QC | Blind labelling from noisy text; consensus; target gate; span & enum validation; human review artifacts | `pipeline.py` (`label_batches`, validators, consensus, export) | `test_label_validators`, `test_consensus_gate`; run report | to verify |
| §8 dedupe/leakage | Exact/near-dup filters; exam guard list; provenance metadata | `pipeline.py` normalizers/dup checks/EXAMS | tests + run summary | to verify |
| §9 integration | `data.py`/`pair.py` wiring into training | **not in pilot scope** (documented) | n/a | deferred |
| §10 rollout | Pilot first, audit before scale | pilot generator + review files | user review of 100 rows | pilot only |

Status update (2026-12-27): §1–§8 are verified by pilot artifacts and 14 passing unit tests; §9 remains deferred; §10 pilot is complete and the resumable scale run is in progress. Pilot rows with a stable blind action consensus but a target mismatch are re-bucketed and flagged per strategy §7; realized category/action counts are reported separately from target quotas.

Pilot limitations to compare against strategy:

- Only one teacher model is served in this environment (`openai/DeepSeek-V4.1-Flash-1214`), so blind consensus is two passes of the same model plus the target gate; the production plan calls for a second model family or human gold audit. User review of this pilot is the human gate.
- 100 rows cover all categories/actions globally, not every category×action cell (that is a phase-2 25k-row requirement).
- No model training or `data.py` integration yet; review first.
- Full-scale dedup/splits, sealed Hinglish test creation, and κ audit remain next phases.

## 9. Progress log

- [x] Investigated repo state, existing v2 pipeline, label contract, existing generator, tests, and gateway endpoint.
- [x] Froze strategy document in repo (`SYNTHETIC_DATA_STRATEGY.md`).
- [x] Wrote this implementation plan and quota design.
- [x] Implement synthetic package modules.
- [x] Add unit tests and run focused test suite (`14 passed` incl. scale runner tests).
- [x] Generate 100 accepted pilot rows (`summary.json`: 100 accepted, 15 rejected, 6 rounds).
- [x] Run validation/audit checks; 31 re-bucketed rows flagged (pilot category gaps documented).
- [x] Write review JSONL + Markdown + summary (`v2/make_data/pilot/`).
- [ ] Final verification and diff summary.
- [ ] Scale run to 25,000 rows in `work/synthetic/` (running; resumable sequential large waves).
