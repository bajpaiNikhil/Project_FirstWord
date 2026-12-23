# firstword — lab log

## Stage 0 — Environment (2026-12-20)
**What/why.** Set up the venv, detected hardware, checked LM Studio, and tested structured output
and Qwen3.5's thinking mode, because thinking decides how long generation takes.

**Numbers.**
- Hardware: Apple M4 Pro, 24 GB, arm64 -> torch device `mps` (torch 2.16.0). No CUDA.
- Python 3.14.6 (no 3.12 and no uv on this Mac; user chose 3.14). The IDE's old 3.9 venv is kept at `.venv-py39-old`.
- LM Studio reachable; models loaded: `qwen/qwen3.5-9b`, `text-embedding-nomic-embed-text-v1.5`.
- Thinking is ON by default. Same prompt (5 short queries, temp 0.9), single calls:

| config | s/call | tokens | tok/s |
|---|---|---|---|
| unconstrained, default | 44.9 | 2124 | 47 |
| unconstrained, `/no_think` in system | 59.3 | 2825 | 48 |
| unconstrained, `chat_template_kwargs.enable_thinking=false` | 16.7 | 793 | 48 |
| **json_schema, default (median of 5, warm)** | **1.22** | **49** | **40** |
| json_schema, enable_thinking=false (median of 5) | 1.18 | 47 | 40 |

- First call after idle took 27.6 s (model load). Warm up before timing.

**Surprises.**
- `/no_think` does nothing. The model reasons *about* it ("Constraint: `/no_think` (This is a special instru...").
- `enable_thinking=false` shrinks thinking (2124 -> 793 tokens) but does not remove it.
- With `response_format=json_schema` thinking is skipped entirely, so this is our "off switch".
  But LM Studio then puts the JSON in `reasoning_content` and leaves `content` empty (0/10 calls had content).
  `common.message_text()` falls back to it. JSON parsed 10/10.
- Schema mode is ~15% lower tok/s (40 vs 47), presumably constrained-decoding overhead.

**Decisions / cost if wrong.**
- Generate only with json_schema; read via `message_text()`. If a future LM Studio update fixes the routing, the fallback is harmless. If it changes the schema-skips-thinking behaviour, calls get ~40x slower — check the s/call in the pilot.
- Python 3.14 instead of the 3.12 in the brief. Risk: A3 (MediaPipe Model Maker / TensorFlow) probably has no 3.14 wheels; if so we skip A3 or use a separate 3.12 env.
- Second teacher not set up; will ask before downloading anything.

## Stage 1 — CLINC150 download (2026-12-20)
**What/why.** Downloaded CLINC150 `plus` and saved JSONL under `data/clinc/` (train/val/test + intents.json).
**Numbers.** HF id is `clinc/clinc_oos` (bare `clinc_oos` fails: "Repository id must be 'namespace/name'").
Counts: train 15,250 (15,000 in-scope + 250 oos), val 3,100 (3,000 + 100 oos), test 5,500 (4,500 + 1,000 oos).
150 intents, exactly 100/20/30 per intent in train/val/test. Labels file has 151 names (150 + `oos`).
Note: `plus` has only 250 train oos and 100 val oos. Val oos recall will rest on 100 messages (±~5 pts noise); test has 1,000.
**Licence.** CC BY 3.0 Unported (HF card says `cc-by-3.0`; GitHub `clinc/oos-eval/LICENSE` is the CC BY 3.0 legal code).
Must credit in the article: Larson et al., "An Evaluation Dataset for Intent Classification and Out-of-Scope Prediction", EMNLP-IJCNLP 2019, https://www.aclweb.org/anthology/D19-1131. Derived/synthetic data should say "inspired by"/uses CLINC label names only.
**Decisions.** None risky.

## Stage 2 — Opener groups (self-reviewed; user away, said to continue)
**What/why.** `src/firstword/openers.py`: 151 labels -> 24 groups (index order = list order; `fallback` is last).
Labels follow responses: intents that would get the same opener share a group. Urgent groups: `urgent_security`
(report_fraud, report_lost_card, freeze_account) and `card_trouble` (card_declined, account_blocked). 3-5... in fact 4 openers per group.
Fallback holds `oos, yes, no, maybe, cancel, repeat`; reasons are in `FALLBACK_JUSTIFICATION`.
**Self-review.** Group sizes are lopsided (greeting/thanks/goodbye 1 intent; quick_lookup 15; food_info 12; account_lookup 12).
Doubtful placements, flagged for the user: `cancel_reservation` in `booking` (opener says "set that up", slightly off);
`travel_notification` in `travel_info` (it is really an action); `pto_request` in `leave` (opener says "look at your leave details");
`user_name` in `account_lookup`; `lost_luggage` is not urgent. `damaged_card` non-urgent. If wrong: a few wrongly-shaped openers; the
bad-opener metric counts these as wrong-specific only if the *group* is wrong, so group-level mistakes are what cost us.
A test asserts no opener contains digits or "your X is / you have" (fact assertions).
**Open question for the user.** Should "yes/no/maybe" get their own opener? Kept in fallback because they depend on the previous turn.

## Stage 3 — Definitions, seeds, leakage test (self-reviewed)
**What/why.** `src/firstword/prompts.py`: one-line definition + 3 seeds for all 151 labels (oos included), written from intent
names only. `tests/test_leakage.py` computes char 3-gram Jaccard of every definition/seed against all 8,600 val+test queries; must be < 0.4.
**Numbers.** First draft (short natural seeds): 231 of ~600 strings failed; 16 were exact matches with a CLINC query
("hey there", "yes please", "what's my salary", "raise my credit limit"...). Second draft (longer, specific seeds): 39 failed, max 0.64.
Third pass: 1 failed (0.71). Now all pass.
**Surprise / honesty note.** CLINC queries are so canonical that anything a person would naturally write for these intents collides.
Passing the test needed *longer, odder* seeds. That is a side effect: seed style is now less like real short chat. We rely on style rotation in generation for short queries.
**Contamination caveat.** The first run of the test printed the matching CLINC query next to my seed, so I (the author, not the teacher) saw ~25 CLINC val/test queries while fixing seeds. I then changed the test to print only scores and my own text. The teacher never saw CLINC text. If wrong: seeds might be a touch closer to val/test than a blind write would be; the 0.4 test and the 0.80 cleaning rule still bound it.
**Seed drift.** Rewriting for distance sometimes changed meaning slightly (e.g. `definition` seed asks about "sesquipedalian"; `spelling` seed is about "rhythm"). Fine for seeds, but watch the pilot.

## Stage 4 — Generation pilot (self-reviewed; user away, said to continue to the full run)
**What/why.** `src/firstword/generate.py`: per-intent jobs through LM Studio json_schema (thinking skipped, see Stage 0). Each job =
one style (short/casual/polite/long/command/indian) + one teacher-written sub-topic (8 per intent, cached in `work/subtopics.json`) + 5 queries.
12 jobs/intent -> 60 raw/intent. Tags: `--tag` is required; an existing tag is refused without `--resume`. `.done` per job, `RUN.done` per run.
Near-miss jobs (2 of 12 per intent, 55 intents have a look-alike): target described positively (`prompts.NEAR_MISS`), look-alike never named, look-alike stored only as metadata.
Sampling: temperature 0.9, not seeded (random); job order shuffled with seed 13.
**Pilot (pto_balance, bill_due, oil_change_when; 36 jobs).** Serial: 85 s, median 2.1 s/call, ~72 tokens/call, 174 rows. 4 workers: 48 s (1.8x). Full run estimate: 1,812 jobs ≈ 40-75 min.
**Bugs found in the pilot.** (1) Near-miss jobs sat on job indexes 1 and 7, which were both `casual` -> every near-miss row was casual and casual had no normal rows. Fixed with an explicit 12-job style plan (short x3, casual x2, polite x2, command x2, indian x2, long x1; near-miss on a short and a casual job).
(2) Short (<=3 word) share was only 10% - exactly the floor the cleaner needs - so the plan now has 3 short jobs: 15%.
**Weird outputs.** `oil_change_when` + `indian` style: "sir, my car engine oil is low, where can I get it checked near me" (wrong intent: it is about oil level). `command` style often returns questions ("What date is the electricity bill due? Please don't give an estimate.") - the model does not like pure imperatives. Some jobs return <5 rows (1 or 3).
**Full-run failures.** First launch died silently (I wrapped it in `nohup &` inside an already-backgrounded task). Second launch crashed on a sub-topic call: the model wrote one runaway string, hit max_tokens=600 and the JSON was truncated (`JSONDecodeError: Unterminated string`). Added retries (4 tries) + per-job failure log; sub-topic max_tokens 400 and each sub-topic cut to 80 chars.
**Decision / cost if wrong.** Skipped the "show me the pilot first" gate because the user said they would be away and told me to continue. If the style prompts are bad, we pay ~1 h of regeneration.

## Stage 4b — Full generation (2026-12-20)
1,812 jobs, 8,819 raw rows (~4.9/job), 2,443 s with 4 workers (~41 min), 0 failed jobs. Fans were loud the whole time (LM Studio at full GPU).
Process mishap: the first launch (`nohup ... &` inside a background task) did NOT die; it kept running while I launched a second copy, so two generators shared the tag for ~2 min and halved throughput until I killed the older one. Duplicates are harmless (job files are overwritten, `.done` is checked at run time).
`calls.jsonl` can therefore hold duplicate stems; the cleaner reads `jobs/*.jsonl`, not calls.jsonl.

## Stage 5 — Cleaning (self-reviewed)
Funnel (rows): raw 8,819 -> bad shape 8,792 (-27: 14 too long, 9 placeholder, 3 email-shaped, 1 intent-name leak) -> not near-copy of CLINC val/test 8,719 (**-73**)
-> text under two intents 8,675 (-44; 18 texts, 10 of them across *groups*) -> exact dedup 8,550 (-125) -> near-dup 8,546 (-4)
-> cap 50/intent 7,538 (-1,008) -> TF-IDF+LR disagreement 7,394 (-144). Final 7,394 rows, min 38 per intent, short (<=3 words) share 14.4%.
**Surprises.**
- 73 rows were >=0.80 Jaccard to a CLINC val/test query even though the teacher never saw CLINC. They are generic phrases: "what should i call you", "Talk faster.", "go faster". Short canonical requests converge by themselves. This is why the leakage rule needs to be a *similarity* rule, not just "didn't show the teacher the data".
- Cleaning is gentle: only ~16% of rows go. Biggest single cut is the per-intent cap (1,008), not quality filters.
- Group sizes are lopsided: quick_lookup 731 ... goodbye 46, greeting 44, thanks 48 (one intent each). Small-talk groups are tiny in the synthetic arm.
- `card_trouble` (urgent) has only 97 rows; `urgent_security` 148. Watch urgent recall in the synthetic arm.
**Disagreement filter (`work/review.md`, 144 rows).** Mix of real teacher mistakes ("My account is frozen, what did I owe? Tell me the outstanding balance." labelled account_blocked, baseline says account_lookup p=0.94) and genuinely ambiguous short rows ("reserve now", "table reservation" labelled accept_reservations). Short near-miss rows are the weakest: with 1-3 words nothing separates the pair.
**Near-miss mislabel rate (classifier trained on REAL CLINC train, intent level).** 7.3% of near-miss rows predicted as the look-alike. 50.4% predicted as something other than the target vs 46.6% for normal rows. So near-miss prompts at 9B cost only ~4 points more disagreement than normal prompts, and the look-alike confusion is rare. But the 47% baseline is large: a CLINC-trained classifier disagrees with ~half of ALL synthetic rows at 150-way level (many are valid, just phrased differently; part is intent-level confusion inside a group). This is a domain-shift number, not a quality verdict. Not yet compared to the previous 1.5B experience (user to supply that number).
**Open.** Check that near-miss rate at group level (more relevant) once students run.

## Stages 6-8 (validation only) — students, data arms, charts. TEST SPLIT NOT TOUCHED.
**What we did.** Trained or built 4 student types on 3 data sets, scored all 12 on the same 3,100 validation messages.
Students: A1 centroid router and A1 kNN router (frozen all-MiniLM-L6-v2, no training), A2 TF-IDF + logistic regression, B fine-tuned MiniLM-L6 (6 epochs, 64 tokens).
Data: qwen9b (7,394 synthetic rows), clinc (15,250 real rows), mixed (22,644). Small-teacher arm skipped (no download approved). A3 skipped (no install on Python 3.14).
Cutoff grid 0.00 to 1.00 step 0.01. "Cutoff at 2%" = smallest cutoff where wrong-specific / all messages <= 2%. Cutoff chosen ON validation and measured on validation, so these numbers are a little optimistic.

**Group accuracy / coverage at the 2% bad-opener cutoff (validation).**
| student | data | group acc | cutoff | coverage | oos recall | urgent recall (any) |
|---|---|---|---|---|---|---|
| B MiniLM | clinc | 0.964 | 0.76 | 0.942 | 0.79 | 0.94 |
| B MiniLM | mixed | 0.960 | 0.79 | 0.946 | 0.81 | 0.97 |
| B MiniLM | qwen9b | 0.874 | 0.95 | 0.631 | 0.94 | 0.41 |
| A2 TF-IDF | clinc | 0.934 | 0.59 | 0.896 | 0.85 | 0.91 |
| A2 TF-IDF | mixed | 0.935 | 0.67 | 0.891 | 0.84 | 0.91 |
| A2 TF-IDF | qwen9b | 0.823 | 0.82 | 0.508 | 0.91 | 0.34 |
| A1 kNN | clinc | 0.927 | 0.82 | 0.867 | 0.78 | 0.90 |
| A1 kNN | mixed | 0.930 | 0.83 | 0.864 | 0.76 | 0.89 |
| A1 kNN | qwen9b | 0.867 | 0.89 | 0.624 | 0.88 | 0.57 |
| A1 centroid | clinc | 0.803 | 0.77 | 0.538 | 0.95 | 0.59 |
| A1 centroid | mixed | 0.805 | 0.78 | 0.520 | 0.96 | 0.60 |
| A1 centroid | qwen9b | 0.768 | 0.77 | 0.436 | 0.95 | 0.30 |

**Speed and size (laptop CPU, one message at a time, after warm-up, 8 threads, no quantisation).**
A2: p50 0.48 ms, p95 0.52 ms, 14-25 MB. B: p50 2.74 ms, p95 about 3.0 ms, 91.9 MB. A1: p50 3.2 ms, p95 3.5 ms, 91.6 MB (embedding model, same size as B).
Training time for B on mps: 68 s (synthetic), 80 s (real), 164 s (mixed). Much faster than expected. Fans were not loud for long.

**Main findings.**
1. Real CLINC data beats Qwen synthetic data by a wide margin: B coverage 94% vs 63% at the same 2% bad-opener limit; A2 90% vs 51%. About 11 points of group accuracy for B and A2.
2. Mixing real + synthetic adds almost nothing over real alone (B 0.964 -> 0.960 acc, +0.4 pt coverage; A2 +0 pt).
3. With synthetic data only, the no-training kNN router (62% coverage) matches the fine-tuned model (63%). Fine-tuning does not rescue weak data.
4. The synthetic-trained students are SAFE but cautious on urgent messages: 0 casual/wrong urgent openers, but 59 of ~100 urgent val messages get the generic "One moment…" (B qwen9b). With real data: B has 1-2 casual/wrong and 2-4 generic.
5. Only urgent mistake with real-trained B: "i need you to act swiftly and freeze all activity on my capital one checking" got a money_action opener (conf 0.92). And "need help with frozen bank account" (true card_trouble) got the urgent_security opener: wrong group but still an urgent tone, so not a casual error.
6. OOS recall behaves the other way: synthetic arms 0.88-0.94 (the synthetic set contains explicit oos rows), real arms 0.76-0.85 (CLINC train has only 250 oos rows). Validation has only 100 oos rows, so +-4 pts is noise.
**Surprises.** B always picked epoch 6 (the last one) in every arm, so 6 epochs is probably too few; we did not tune this. A1 centroid is poor (80% acc) but very safe on oos. kNN beats centroid by 10-14 points: a group has several different shapes of request, so one average vector loses them.
**Why synthetic loses (guesses, NOT tested).** (a) The teacher phrases things differently from CLINC crowd workers (the 47% baseline disagreement in Stage 5 pointed at this). (b) Small-talk groups are tiny (greeting 44 rows). (c) We cap at 50 rows per intent. (d) Short near-miss rows are ambiguous. We have not tried more rows, a different style mix or a longer training run.
**Decisions waiting for the user.** Which student and cutoff go to the single test run; whether to try improving the synthetic arm first (more rows per intent, retune styles, more epochs); whether to approve a small-teacher download.
**Cost if wrong.** Cutoffs are tuned on validation, so test numbers will probably show a bad-opener rate slightly above 2%. The article must say so.

## Round 2: improving the Qwen data, then rerunning all students (validation) — 2026-12-20/21
**Diagnosis (counts only, no val text copied into prompts).** Real requests: median 8 words, 74% are 4-10 words, 100% lowercase, 0% punctuation. Our synthetic v1: median 11 words, only 12% are 4-6 words, 49% over 10 words, 44% lowercase, 46% end with punctuation. Weakest groups (B trained on v1): goodbye 0.45, fallback 0.49, greeting 0.55; out-of-scope only 16/100 correct (spread over chitchat, food, about_assistant); schedule_maintenance 2/20 (18 sent to car_help).
**Changes.** (1) New style `spoken` (4-10 words, lowercase, no punctuation) - this is informed by aggregate length/case statistics of CLINC TRAIN, not by its text. Disclose in article. (2) Out-of-scope topics hand-written (32), because the teacher's own oos topics were secretly in-scope ("my car won't start", "how do i make sourdough starter"). (3) Extra jobs: oos 64, greeting/thanks/goodbye 24, yes/no/maybe/cancel/repeat 18. (4) 4 extra near-miss lines (schedule_maintenance, insurance, pin_change, damaged_card). (5) `simple_form` text clean-up (lowercase, no punctuation) for ALL students, data sets and inputs. (6) B epochs 6 -> 12.
**full2 run.** 1,930 jobs, 9,418 rows, 2,356 s, 0 failures. Merged with full1 -> 18,237 raw -> cleaned 13,332 rows (cap 90/intent; min 74/intent; short share 12%). Dropped: bad shape 63, near-copy of val/test 152, conflicts 95, exact dups 327, near-dups 21, cap 3,980, disagreement 267. Near-miss rows now predicted as look-alike 7.2%; disagreement 45.9% vs 45.7% for normal rows (no extra confusion).
**Normalisation alone** (old data, TF-IDF): 82.3% -> 82.1%. It did nothing. The gain is from data and epochs.
**Validation results, after.** (coverage at the cutoff where bad-opener rate <= 2%)
| student | qwen v1 | qwen v2 | real | real+v2 |
|---|---|---|---|---|
| B MiniLM acc / coverage | 0.878 / 64.0% | 0.895 / 69.3% | 0.961 / 94.4% | 0.962 / 94.1% |
| A2 TF-IDF | 0.821 / 50.6% | 0.844 / 62.1% | 0.937 / 89.7% | 0.935 / 88.3% |
| A1 kNN router | 0.866 / 62.5% | 0.875 / 63.6% | 0.927 / 86.7% | 0.930 / 86.6% |
| A1 centroid router | 0.770 / 43.2% | 0.769 / 42.4% | 0.803 / 53.4% | 0.803 / 51.0% |
Note: v1 numbers for B differ from the first run (0.874 acc / 63.1% coverage before) because B now trains 12 epochs and uses simple_form.
**Findings.** The data fix helped: B +5.3 points coverage (64.0 -> 69.3), A2 +11.5. But the gap to real data is still 25 points for B. Out-of-scope recall for Qwen-trained B 0.92; urgent recall (any urgent group) 0.64 vs 0.93 for real. B real-trained still wins every row. More epochs helped B on v1 data (best epoch 9-10 of 12).
**Still true: mixing adds nothing.** Real vs real+v2: B 94.4 vs 94.1, A2 89.7 vs 88.3.
**What I did NOT do.** MiniLM architecture changes (layer mixing, frozen word table): user said skip. Second teacher: user said skip.
**Pre-registered test run (written BEFORE touching test).** See results/test/preregistration.json: B-real @0.77, B-Qwen-v2 @0.96, kNN-router-Qwen-v2 @0.92. Cutoffs = smallest cutoff meeting <=2% bad on VALIDATION. Run once. Test has 18% out-of-scope (1,000 of 5,500) vs 3% in validation, so bad-opener rate over all messages will look worse on test: wrong-specific includes oos messages that get a specific opener.

## Stage 8 — THE test-split run (done once, 2026-12-21; results/test/RUN.done exists, script refuses a second run)
Pre-registered in results/test/preregistration.json before the run. Models loaded from disk, nothing retrained. Test = 5,500 messages (4,500 in-scope, 1,000 out-of-scope = 18%).
| run | cutoff | group acc | macro-F1 | coverage | bad rate (all) | oos recall | urgent recall (any) |
|---|---|---|---|---|---|---|---|
| B on real CLINC | 0.77 | 0.877 | 0.913 | 94.5% | 7.1% | 67.4% | 92.7% |
| B on Qwen v2 only | 0.96 | 0.787 | 0.831 | 69.8% | 4.4% | 84.1% | 52.0% |
| kNN router on Qwen v2 | 0.92 | 0.749 | 0.803 | 64.3% | 3.7% | 87.1% | 41.3% |
**The 2% target was NOT met on test by any of the three.** Do not hide this in the article.
**Why (computed from the saved numbers; no retuning done).** Split of wrong-specific openers: B real 391 total = 326 from oos + 65 in-scope; B Qwen v2 243 = 159 + 84; kNN 204 = 129 + 75. In-scope wrong-specific rate = 1.4%, 1.9%, 1.7% of in-scope messages: close to the validation 2%. The oos part is the problem: test has 18% oos (validation 3%), so each oos message that gets a specific opener hurts. B on real data had only 250 oos training rows and lets 32.6% of oos through.
**Sign flip vs validation.** On test the Qwen-trained students have the LOWER bad-opener rate (3.7-4.4% vs 7.1%) because their data includes hand-written, varied oos topics; but they cover 25-30 points less in-scope traffic and miss about half of the urgent messages (generic opener: 68-88 of ~180).
**Urgent on test.** B real: recall 92.7%, 1 urgent message got a casual/wrong opener, 10 got the generic one. B Qwen v2: 4 casual/wrong, 68 generic. kNN Qwen v2: 0 casual/wrong, 88 generic.
**Cost if wrong.** The validation cutoff does not transfer when the share of oos messages changes. A real product must pick the cutoff against the oos share it expects in live traffic. We did NOT re-pick the cutoff on test (that would use the test split twice).

## Article 1 written (2026-12-21)
`articles/article1.md` (source), `articles/article1.html` (built, 10 Mermaid diagrams, all render), `articles/README_publish.md` (Medium notes). Artifact page created (private).
Facts fixed during self-review: removed a validation example that was only true for round 1; fixed the group-count table; stated that the 4/68 urgent numbers are for B only.
Not done: Article 2 (phone). An Android phone (CPH2413, Android 15, arm64) is visible to adb at ~/Library/Android/sdk/platform-tools/adb. No NDK installed; the measurement route needs a large download (about 1 GB NDK, or Python 3.12 + TensorFlow), so I did not start it without the user's OK. Also not done: the style linter, the architecture ideas (user said skip), the second teacher (user said skip).

# Article 2: the phone (2026-12-23)
Design: `docs/superpowers/specs/2026-12-23-phone-chat-demo-design.md`. Plan: `docs/superpowers/plans/2026-12-23-phone-chat-demo.md`.
Student everywhere below: B on real CLINC, cutoff 0.77. Validation split only. No git, no NDK.

## Phone stage 1 — Export
**What/why.** `export_phone.py` converts B to ONNX and writes the app's assets plus `parity.jsonl`: expected answers from the original PyTorch model for 3,100 validation messages and 55 hand-written awkward texts (accents, emoji, Hindi, CJK, 5,000 characters, empty).
**Numbers.** Full model 91.0 MB, 8-bit 23.3 MB. ONNX vs PyTorch on the Mac: same group and decision on every row, largest confidence difference 0.0000048.
**Surprise.** Our text clean-up breaks Hindi: vowel signs are not `\w` in Python, so "नमस्ते" becomes "नमस त". The phone copies this to match. Expect weak results on Hindi script; say so in the article.

## Phone stage 2 — Same answers on the phone (the gate)
**What/why.** Rewrote the clean-up and WordPiece tokenizer in Kotlin, ran the model with ONNX Runtime Android 1.32.0 on the CPH2413 (Snapdragon 8+ Gen 1, Android 15).
**Numbers.** 3,155 texts: 0 mismatches in cleaned text, token ids, group or decision. Largest confidence difference 0.0000045 (3,148 scored; 7 are empty after cleaning).
**Decision.** No regular expressions in the Kotlin clean-up: `\w` means different things in Python, desktop Java and Android.

## Phone stage 3 — The chat screen
**What/why.** Look C, "weight is confidence". The model runs on every text change; the category shows after 500 ms without typing; the opener shows on send. No LLM: the model is the point.
**Bugs found on the real phone, not by the first tests.** (1) Once the chat filled the screen, new messages landed out of sight. (2) The text box was only 21 dp tall to touch. Both now have tests that fail without the fix.
**Surprise worth telling readers.** ONNX Runtime's official Android build adds INTERNET permission and a component that reports usage to Microsoft, ON by default (its `docs/Privacy.md`). We only found it by listing the finished app's permissions. Removed, with a test. The Mac Python package does the same; `export_phone` now switches it off.
**Honesty note.** Builds before that fix had the permission: early test installs on this phone, and Stage 1 runs on this Mac, may have sent usage events. We did not capture traffic, so we do not know.
**Time on screen** is one model run (clean, tokenize, model, decision). It is not the time since send, because the model starts while the user types.

## Half-typed messages (`partial_study.py`)
**What/why.** Can the category show before the message is finished? Scored all 25,720 word-by-word prefixes of the validation messages.
**Numbers.** Show at the first confident guess: wrong 51.4% of the time (a category shows for 2,967 of 3,100 messages). After 2 matching confident guesses in a row: 23.9% (2,684). After 3: 12.6%, but it now shows nothing for 30% of messages (2,169). On the full message: 2.1% of the categories shown (2,858). In the first quarter of a message, 74% of confident guesses differ from the final result.
**Surprise.** "how" alone is `greeting` at 0.93. High confidence does not mean the message is finished.
**Decision / limit.** Use a typing pause instead. This data has no typing times, so it cannot say how often a 500 ms pause shows a wrong category.

## Phone stage 4 — Benchmark (2026-12-23)
**What/why.** `android/bench.sh` on the CPH2413, release build, validation messages only. Everything after the thread comparison uses 2 threads. Raw files in `results/phone/raw`, table in `results/phone/summary.csv`.
**Numbers.**
| measure | result |
|---|---|
| Speed while typing (one run per 200 ms), 1 / 2 / 4 threads, p50 | 17.7 / **10.7** / 12.1 ms |
| same, p95 | 23.6 / **14.9** / 20.6 ms |
| Speed back to back, 1 / 2 / 4 threads, p50 | 7.2 / 5.1 / 3.8 ms |
| Model load in a fresh process, median of 10 | 252 ms (slowest 300) |
| First launch, which also unpacks the model (one measurement) | 628 ms |
| Memory added by the model, bare process | 175 MB after load, 130 MB after 1,000 runs |
| 10 min of typing, p50 first / last minute | 10.5 / 10.6 ms, thermal status 0 throughout |
| Battery temperature: 10 min idle, then 10 min typing | -0.7 °C, then -0.5 °C |

| model | size | group acc | coverage at 0.77 | bad openers at 0.77 | back to back p50 |
|---|---|---|---|---|---|
| full | 91.0 MB | 96.1% | 94.4% | 1.94% | 4.9 ms |
| 8-bit | 23.3 MB | 95.7% | 93.6% | 1.90% | 2.1 ms |

**Surprises.**
- Back-to-back speed is about twice as fast as real use (2 threads: 5.1 vs 10.7 ms). Likely cause: the processor slows down between keystrokes. Not tested. Quote the typing number.
- Two threads beat four at typing pace, although four wins back to back. The app now uses 2.
- No sign that the model warms the phone. It cooled in both runs, so this only says that any effect is too small to see here (USB charging, screen on, one run).
- The 8-bit model is a quarter of the size and loses 0.4 points of accuracy. Its speed was not measured at typing pace. It is not in the app.
**Limits.** One phone, one night, one run of each mode. Do not compare with Article 1's 2.7 ms without saying that was a laptop, 8 threads, back to back. Load time may include files Android had cached.
**How the method changed.** The first version only measured back to back and had no idle run. An independent review caught both before any number was used.

## Phone stage 5 — Final checks
Tests: 30 Python, 35 Kotlin on the Mac, 14 on the phone, all passing. Phone vs Python after the switch to 2 threads: still 0 mismatches on 3,155 texts.
Demo app: 135.7 MB, no Android permissions requested, no benchmark or test files inside. Category animation: 0 janky frames of 20.
**Left open.** Full disk shows "Reinstall the app", which would not help. A power cut right after first launch could leave a broken model file until reinstall. Rotating while scrolled up jumps to the newest message. Animations-off, TalkBack and rotation with a half-typed draft have no automated tests.
**Still to do before publishing Article 2.** Nikhil tries the app in airplane mode and judges the 500 ms pause. The cutoff-versus-traffic question promised in Article 1 needs new out-of-scope data and its own design.

## Phone stage 6 — First trial by Nikhil (2026-12-23)
**What happened.** He asked "What is binary search?" and "Explain about solar system" and expected answers. Both got "No clear match" (best guesses: fallback 0.73, chitchat_fun 0.67). The model was right to hold back; the screen did not explain itself.
**Changes.** Unsure replies now read "72%, needs 77%". The first screen says what it can sort and offers four tappable examples, one of them outside the categories.
**Found by a test.** The empty conversation list lay over the examples and swallowed taps.
**Seen while checking (Mac, same model).** "explain gravity" gets `chitchat_fun` at 0.81: confidently wrong on an out-of-scope request, above the cutoff. One example, not a rate. This is what the cutoff study needs to measure.
**Tests now.** 30 Python, 36 Kotlin on the Mac, 18 on the phone, all passing.
