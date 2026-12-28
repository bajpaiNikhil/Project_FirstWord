# Synthetic data strategy for Firstword v2

Status: strategy v1, 2026-12-26. Canonical companion docs: `SYNTHETIC_IMPLEMENTATION_PLAN.md` (implementation plan + traceability) and `pilot/review.md` (pilot review).

This document records the strategy used to generate synthetic training data for the firstword v2 model (33 categories, 4 kinds, 10 actions, copied topic span). It is the reference for validating implementation and diffs.

## TL;DR

Use a **two-layer synthetic data factory**:

1. **Meaning layer** — generate messages conditioned on `(category × action × kind × language × persona × tone)`, reusing the existing v2 rubric and prompt patterns.
2. **Surface layer** — apply realistic typing noise (typos, casing, punctuation, emoji, abbreviations, Hinglish variants) *after* generation, then label the final noisy text blindly.

Every retained row must pass: schema/enum validation, exact copied topic span, blind-labeller consensus on **action**, deduplication, leakage checks, and quota checks. Synthetic data augments real data; it does not replace it.

```mermaid
flowchart LR
  A["Quota matrix<br/>category × action × kind<br/>× language × style"] --> B["Meaning layer<br/>LLM writer + seed exemplars"]
  B --> C["Surface layer<br/>typos, tone, casing,<br/>Hinglish variants"]
  C --> D["Blind rubric labelling<br/>2 teachers / votes"]
  D --> E{"QC gates<br/>validators, consensus,<br/>dedupe, leak check"}
  E -->|pass| F["Accepted row + metadata"]
  E -->|fail| G["Drop or human review"]
  F --> H["Grouped split<br/>topic / job / conversation"]
  H --> I["Train + evaluate<br/>error-mined next round"]
  I -.-> A
```

## What the model needs

From the repo survey:

- **Outputs**: 33 categories, 4 kinds (`topic`, `follow_up`, `unclear`, `greeting`), 10 actions (`find`, `explain`, `create`, `edit`, `summarize`, `fix`, `suggest`, `solve`, `do`, `none`), plus a copied topic span. Input is 64 tokens (`src/firstword/v2/decode.py:7`).
- **Canonical label contract**: `v2/label/LABEL_PROMPT.md` — do not invent a parallel taxonomy.
- **Existing synthetic assets**:
  - `v2/make_data/make_data.py`: generates 3,000 pairs + 1,000 singles using personas/styles/Hinglish prompts, then labels with `LABEL_PROMPT.md` + `PAIR_RULES`. Hinglish is only ~10% (`number % 10 == 7`).
  - `src/firstword/v2/generate.py`: gap-topic generator covering 18 of 33 categories; **15 categories have no gap generator**.
  - `src/firstword/v2/data.py`: gap rows are kept only when a blind second label agrees; actions come from second labels, not direct generation.
  - `src/firstword/v2/train.py`: train-time `vary()`/`slip_pointer()` already creates typos, lowercase variants, prefixes and small-word typos.
- **Known gaps this strategy must close**: missing category coverage, rare action classes, low Hinglish coverage, limited typo/tone variety in raw generated data, and synthetic rows not yet wired into `data.py`/`pair.py`.

## 1. Freeze the action rubric first

Action tagging is the most fragile label. Make it explicit before generating anything.

Reuse `LABEL_PROMPT.md`, and add a frozen `ACTION_RUBRIC` with definitions, precedence, and bilingual boundary examples:

| Confusing pair | Decision rule |
|---|---|
| broken/error/pain vs. goal how-to | **fix** vs. **suggest** |
| exact process/tool steps vs. general goal | **explain** vs. **suggest** |
| fact/price/date/meaning/own record vs. concept | **find** vs. **explain** |
| new artifact vs. changing existing text | **create** vs. **edit** |
| given text/file vs. general concept | **summarize** vs. **explain** |
| calculation/conversion/puzzle vs. teaching | **solve** vs. **explain** |
| phone/real-world action vs. making an artifact | **do** vs. **create** |
| greeting/thanks/venting/no request | **none** |
| compound request (“fix and explain”) | primary requested action; log secondary in metadata only |

Also define:

- **Kind**: `follow_up` requires context; `unclear` is a new chat with the subject missing; `topic` stands alone; `greeting` is social.
- **Topic**: shortest exact substring copied from the message, typos included, 1–9 words (typically 1–5); no request verb/question word. Must be re-read from the **final noisy text**.
- **Follow-up actions**: explicitly resolve cases like “make it shorter”, “try again”, “give me more”, “explain more” so every action has a deterministic answer.
- **Rubric version** stored on every row so changes are traceable.

## 2. Quotas and target mix

Proposed starting targets for a ~25,000-row synthetic supplement (tune on pilot):

| Dimension | Proposed mix |
|---|---|
| Language | ~70% English; **~30% Hinglish** (Hindi written in Latin script only) |
| Hinglish modes | Hindi-matrix Hinglish ~12%; English-matrix with Hindi words ~12%; Roman-Hindi-dominant with English loans ~6% |
| Kind | ~65% `topic`, ~15% `follow_up`, ~10% `unclear`, ~10% `greeting` |
| Action | Upweight rare actions: `edit`, `summarize`, `fix`, `solve`, `do`, `none` — each ≥ ~8%; balance common `find`/`explain`/`create`/`suggest` |
| Coverage | Every category gets ≥ 250–300 rows; every *plausible* `(category × action)` cell gets ≥ 20–30 rows |
| Seed grounding | ~60–70% seed/situation-guided; ~30–40% free generation for long-tail phrasing |

Support for the skew: on the 400-message `gold_test.jsonl`, `find` (111) + `explain` (108) + `suggest` (70) + `create` (66) dominate, while `edit`/`summarize`/`fix`/`solve`/`do`/`none` are very rare. Synthetic data should target those rare classes rather than amplifying the majority.

## 3. Meaning-layer generation

For each sampled cell, prompt a strong teacher (the repo already supports local Qwen/LM Studio and Claude for hard labels) to write **messages, not labels**:

- **Conditioning**: category, target action, kind, language mode, persona, style, length band, directness, and situation/topic.
- **Reuse existing assets**: `WHO` personas and `HOW` styles from `make_data.py`; `GAPS`/`VAGUE`/`UNCLEAR` situations from `generate.py`; extend situations to the 15 missing categories.
- **Action cue bank**: for each action, provide both explicit and implicit speech acts.
  - `fix`: “my phone gets so hot”, “wifi keeps dropping”, “app crashes on login”
  - `suggest`: “best laptop under 50000”, “should I take this offer”, “ideas for a shop name”
  - `edit`: “make this shorter”, “rewrite this email politely”, “make it sound friendlier”
  - `summarize`: “summarize this report”, “what does this screenshot say”
  - `find`: “gold price today”, “where is my order”, “what does this word mean”
  - `solve`: “convert 2 km to miles”, “solve 3x + 7 = 22”
  - `do`: “remind me at 6”, “book a cab”, “play music”
  - `none`: “thanks, that helped”, “I feel really down today”
  - `explain`: “why does the sky look red”, “how does recursion work”
  - `create`: “write a leave email”, “make a poster for my shop”
- **Diversity constraints**: 2–25 words, vary between question/request/statement/keywords; mostly lowercase; do not copy examples; no real names/phones/emails; no Devanagari.
- **Batch structure**: request 8–15 messages per call in strict JSON; validate and retry malformed items.

**Important:** the writer’s intended action is used only for quota control. The final label comes from the blind labelling pass.

## 4. Hinglish strategy

Treat Hinglish as a first-class language mode, not an afterthought:

- **Three realistic modes**:
  1. Hindi-matrix + English content words: `mera order kab aayega`, `is code me kya error hai`
  2. English-matrix + Hindi discourse/function words: `can you explain yeh concept simply`
  3. Roman-Hindi-dominant + English loans: `iska matlab kya hai samjhao`
- **Lexicon anchors**: `kya, kyu/kyun, kaise/kese, kab, kahan, mujhe/muje, mera/meri, yeh, iska, kuch, koi, karo/kro, karna, chahiye/chaiye/chahie, batao/btao/bata do, samjhao, dikhao, bhejo, likho, bana do, hai/hain, nahi/nahin/nhi, abhi, phir, thoda, yaar/yr, bhai, matlab, accha/acha/achcha, theek/thik`.
- **Realism rules**: keep domain nouns in English when real speakers do (`email`, `excel`, `code`, `UPI`, `order`, `report`); avoid 50/50 word salad; avoid stale meme slang; no forced filler in every message.
- **Hinglish variation channel**: apply romanization variants (vowel dropping, long-vowel collapse, consonant doubling, phonetic spellings) to mirror how real users type—not just keyboard slips.
- **Personas**: Indian students, shopkeepers, office workers, farmers, homemakers, drivers, etc., with local situations (UPI, exams, agriculture, cricket, local travel, festivals).
- **Calibration**: draw spelling-variant frequencies and length distributions from Hinglish corpora such as [L3Cube-HingCorpus](https://github.com/l3cube-pune/code-mixed-nlp), [COMI-LINGUA](https://aclanthology.org/2025.findings-emnlp.422/), [LinCE](https://ritual.uh.edu/lince/home), and [Parikh & Solorio](https://aclanthology.org/2021.calcs-1.15.pdf). **Do not train directly on those corpora without license review and PII stripping**—use them to calibrate.
- **Evaluation gap**: current Hinglish test coverage is tiny (e.g., 20 messages in `test3`). Before scaling, create a small human-written sealed Hinglish test set.

## 5. Human-like surface layer

Use **two sources of realism**, in this order:

1. **LLM style prompting**: persona, tone, chatty fragments, Indian English phrasing, short forms, occasional typing mistakes.
2. **Deterministic perturbation** for calibration and reproducibility.

Starting targets (to be tuned against 200–500 real anonymized examples):

| Signal | Proposed rate / method |
|---|---|
| Typo-bearing messages | ~20–30% |
| Keyboard ops | replace ~40–50%, delete ~20%, insert ~20%, transpose ~10–20%; horizontal neighbours weighted ~2× vertical |
| Error rate reference | touchscreen substitution ~1.65%, omission ~0.80%, insertion ~0.67% per token |
| Small-word typos | include `it`, `this`, `that`, `the` — Step 16 showed missing these hurt follow-ups |
| Autocorrect artifacts | occasionally run SymSpell/hunspell/Enchant after injecting a typo; keep real-word, wrong-word errors |
| Hinglish phonetic variants | vowel-drop, vowel-length, double-consonant, spelling variants |
| Casing/punctuation | ~50–60% lack terminal punctuation; ~20–30% all-lowercase; dropped apostrophes |
| Emoji | ~15–25% of messages; sparse and context-appropriate |
| Abbreviations/slang | ~10–15%: `u`, `ur`, `pls`, `plz`, `thx`, `idk`, `tbh`, `btw`, `lol`, `dm` |
| Fillers/Indian English | `hey`, `yaar`, `bhai`, `na`, `actually`, `kindly`, `do the needful`, `prepone`, `only` |
| Heavy noise | ≤5–10%; never mangle names, negations, or key entities |

Useful references: [MulTypo](https://github.com/cisnlp/multypo), [Shah & de Melo 2020](https://aclanthology.org/2020.lrec-1.856.pdf), [NLPAug KeyboardAug](https://nlpaug.readthedocs.io/en/latest/augmenter/char/keyboard.html), [TextAttack](https://github.com/QData/TextAttack), [SymSpell](https://github.com/wolfgarbe/SymSpell).

**Critical rule:** noise is applied **before** final labelling, or topic spans are aligned programmatically. The topic span must remain an exact substring of the final text, typos included.

## 6. Follow-up / chat-pair generation

Reuse and extend the existing `PAIRS` mix from `make_data.py`:

- `hidden` 35% — follow-up that never names the subject
- `change` 15% — “make it shorter/cheaper/nicer”
- `detail` 15% — adds a constraint (“without onions”, “I only have two days”)
- `near` 20% — related but standalone `topic` (hard negative)
- `new` 15% — unrelated fresh topic

Improvements:

- Condition pair generation on **target follow-up action** as well as category.
- Add follow-up action subtypes: `edit` (shorten/expand/tone/translate/simplify), `create` (“another one”), `suggest` (“cheaper”, “other options”), `explain` (“simpler”, “more detail”), `fix` (“still not working”), `solve` (“what if…”), `do` (“go ahead, book it”).
- Include **hard negatives**: standalone messages starting with `ok`, `thanks`, `now` that must still be `topic`.
- Store `previous`, `subject`, `chat_category` alongside message labels using `PAIR_RULES` in `make_data.py:37-47`.
- Use strong labels here: the repo found Qwen identified only 23 of 56 follow-ups even when seeing the previous message, so use Opus/human adjudication for follow-up labels.
- Split by conversation, not by message.

## 7. Action labelling and QC protocol

For each generated message:

1. **Writer passes** the intended target action (used only for quotas).
2. **Blind labellers** (two independent passes, ideally different model families or two rubric prompts) label category, kind, action, and topic from the final noisy text only.
3. **Accept** when blind consensus agrees with the target stratum:
   - if blind labels disagree with each other → route to human review or drop;
   - if blind consensus is stable but differs from the target → do not force the target label; either re-bucket or drop;
   - use 3-vote majority for borderline cases.
4. **Mechanically validate**:
   - enum membership for category/kind/action;
   - `topic` is an exact copied substring, 1–9 words;
   - no Devanagari;
   - length ≤ ~55 tokens;
   - `greeting` → `action: none` and empty topic;
   - no emails/phone numbers/PII;
   - no exact/near match to any exam file.
5. **Human audit**: 200–300 stratified rows covering English/Hinglish, clean/noisy, rare actions, and pair follow-ups; two native bilingual annotators.
   - Target starting bars: action κ ≥ 0.65–0.70, category κ ≥ 0.70, kind κ ≥ 0.75, topic exact-match ≥ 0.70.
   - Iterate the rubric until those bars pass, then scale.
6. **Record provenance** on every row: `teacher_model`, `rubric_version`, `target_action`, `label_votes`, `agreement`, `language`, `noise_profile`, `generation_job`.

This matters because prior checks showed label noise: only 133 of 200 random training rows matched a blind Opus label on category/kind/topic, and Qwen agreed with Opus on only ~68% of categories when used alone. Existing consensus rows (Qwen + model agreement) matched Opus 92% on category and 103/115 on action where checked—so consensus filtering works, but needs stronger coverage on action and follow-ups.

## 8. Deduplication, leakage, and splits

- **Exact + near-dup**: normalize lowercase/punctuation/whitespace; drop exact duplicates; near-duplicate filter via ROUGE-L/char n-gram Jaccard ≥ ~0.7 or embedding cosine ≥ ~0.9.
- **Run dedup before and after noise injection** (typo variants of one seed are still semantic duplicates).
- **Group splits** by topic seed, generation job, and conversation; keep holdouts separate for follow-ups.
- **Leak guard**: reuse `EXAMS` from `make_data.py:19` and `near_heldout()`/banned lists in `data.py`; add any new Hinglish test set.
- **Stratified dev split** (~10%) by `(category × action × kind × language × noise)`.
- Track diversity metrics: top-10 opening share, distinct n-grams, length distribution, Hinglish token variety, per-cell counts.

## 9. Integration, training and evaluation loop

- Wire synthetic data into `src/firstword/v2/data.py` as `source: "synthetic"`; add a loader for `work/synthetic/synthetic.jsonl` and the pair schema (currently absent).
- Keep synthetic as a **supplement**, e.g., lower source weight or ≤ 1× real anchors; avoid repeating synthetic rows every epoch.
- Run ablations on real held-out sets:
  - real-only baseline vs real + synthetic;
  - synthetic weight / Hinglish share / noise share;
  - action metrics per class, especially `edit`, `summarize`, `fix`, `solve`, `do`, `none`;
  - Hinglish slice, typo-injected slice, follow-up recall/false-alarm rate, and copying gap (seen vs unseen).
- Use error mining from real dev sets to generate **targeted next batches**. Existing examples worth covering: `neet ki taiyari kaise karu ghar se` (farming vs study), `mann nahi lag raha kisi kaam me` (health vs personal_support), `make a ppt on water conservation` (business_tax vs document_generation), `make flashcards for periodic table` (document_generation vs study), `is the ipad worth buying for note taking` (tech_help vs shopping).

## 10. Phased rollout

| Phase | Work | Gate |
|---|---|---|
| 0. Freeze | Action rubric, categories/kind rules, cue banks, personas, Hinglish lexicon; build 300 human gold examples | Human κ thresholds pass |
| 1. Pilot | ~1,000 rows across all categories, rare actions, EN + Hinglish, noise profiles | Validators 100%; action/category consensus ≥ target; audit passes |
| 2. Scale | ~25k synthetic rows including pairs; apply noise layer; dedupe and leak-check | Per-cell quotas, diversity metrics, no leaks |
| 3. Integrate | Add `synthetic` source loader; train and compare against real-only baseline | Real held-out metrics improve or stay flat; rare-action recall improves |
| 4. Iterate | Error-mined targeted generation, new sealed Hinglish/typo test | No regression |

## Risks and guards

- **Do not accept the writer’s own action label** — it encourages label leakage and templated wording.
- **Do not trust one teacher** on action or follow-ups — use blind consensus + human gold.
- **Do not over-noise** — most messages should remain semantically recoverable; cap heavy noise.
- **Do not train on synthetic alone or multiple recursive teacher rounds** — keep real data as the anchor to avoid model collapse.
- **Do not publish raw Hinglish corpora without license/PII review** — use them for calibration only.
- **Do not break topic spans** — re-extract topic after noise, or adjust offsets before training.

## Key evidence used

- [Self-Instruct](https://aclanthology.org/2023.acl-long.754/) — seed-grounded generation, dedup thresholds.
- [Shah & de Melo 2020, *Correcting the Autocorrect*](https://aclanthology.org/2020.lrec-1.856.pdf) — realistic typo/autocorrect augmentation.
- [MulTypo](https://aclanthology.org/2026.acl-long.729) / [github](https://github.com/cisnlp/multypo) — keyboard-aware multilingual typo generation.
- [Parikh & Solorio 2021](https://aclanthology.org/2021.calcs-1.15.pdf) — Hinglish romanization variation and normalization.
- [L3Cube-HingCorpus](https://github.com/l3cube-pune/code-mixed-nlp), [COMI-LINGUA](https://aclanthology.org/2025.findings-emnlp.422/) — Hinglish corpus statistics.
- [Intent augmentation lessons](https://aclanthology.org/2022.nlp4convai-1.5/) — LLM-generated utterances need label-consistency filtering for close intents.
- [Noisy instructions robustness](https://aclanthology.org/2024.findings-emnlp.697) — typo/noise proportions and effects.
- [TnT-LLM](https://arxiv.org/abs/2403.12173) — taxonomy induction and LLM labelling frameworks.
- Repo grounding: `v2/label/LABEL_PROMPT.md`, `src/firstword/v2/labels.py`, `v2/make_data/make_data.py`, `src/firstword/v2/generate.py`, `src/firstword/v2/data.py`, `src/firstword/v2/train.py`, `v2/NIGHT_LOG.md`.
