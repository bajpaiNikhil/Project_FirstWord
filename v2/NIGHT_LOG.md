# Night log, 25 December 2026

## Read this first
A better model is on the phone, in the "firstword v2 check" app. The demo app is untouched and nothing is committed.

| Test | Old model | New model |
|---|---|---|
| **300 sealed real messages** (never trained on, opened once): category | 57.3% | **69.0%** |
| kind | 86.3% | **92.3%** |
| action | 70.7% | **75.7%** |
| topic | 70.4% | **74.5%** |
| **Main exam (400)**: category | 75.8% | **78.0%** (could be luck) |
| topic | 73.4% | **77.3%** |
| action | 75.2% | **77.8%** |
| Follow-up exam, kind (60) | 43 | **50** |
| Your three-model test, all four right (100) | 57 | 58 |

The three-model test is scored a little more loosely here than on the day (57 instead of 55 for the old model): a topic now counts when it is close to your pick, for both models.

---

Newest step at the bottom. Scores are only written here after they are measured.

## Where we started
The model that was on the phone when the night began (kept safe in `work/v2/try/a1_h3`):

| Test | Category | Kind | Action | Topic |
|---|---|---|---|---|
| Main exam (400 real messages) | 75.8% | 97.2% | 75.2% | 73.4% |
| Three-model test (100, your final check) | 79 | 95 | 82 | 87 |

## The plan
1. Add more real English messages (English comes first, Hinglish is a bonus).
2. Retrain, and test for overtraining: is it learning the pattern, or copying?
3. Use Qwen only for gaps that real messages do not cover.
4. Keep the new model only if it beats the old one on messages it has never seen.
5. Put the winner in the side app and check it on the phone. The demo app is not touched, and nothing is committed.

## Step 1: a stricter `urgent`
On the 2,359 practice-check messages, 61 are truly urgent. The model catches 59 and raises 7 false alarms.
If the app needs 60% confidence before saying "urgent", it catches 57 and raises 3 false alarms.
Not switched on yet. The cutoff will be chosen again for the new model.

## Step 2: real English messages
Collected 2,200 from WildChat, a public set of real chatbot conversations: 1,500 first messages and 700 second messages.
Second messages are where natural follow-ups come from. Exam messages and close copies of them were left out.
Opus is labelling them.
2,191 were labelled. 300 of them are sealed in `v2/data/fresh.jsonl`: never trained on, and only used for the final score.
The rest gives 248 natural follow-ups (before sealing), like "rewrite again" and "create another 100".

## Step 3: is the model copying? Yes, partly
You asked for this check, and it found a real problem with the model that is on the phone now:

| Category score | |
|---|---|
| Real messages it trained on | 98.4% |
| Real messages it has never seen, same sources | 71.1% |
| Check set (300) | 75.3% |
| Check set, after one typo in each message | 67.3% |

It is not only copying: on the 150 check messages least like anything in training it still gets 107 right.
But the gap is too big. Counting each human message three times made it memorise them.
Fix being tested: change training messages a little each time they are shown (typos, "hey", lower case), and stop the model from becoming 100% sure.

## Step 4: running memory, written and tested outside the model
`src/firstword/v2/memory.py` holds the rules, and 8 small tests pass (`tests/test_v2_memory.py`).
It is only used when the model says "this is a follow-up". It is kept in RAM, and emptied by a new chat or after 30 quiet minutes.
Urgency is never carried forward.

First measurement, on 100 real second messages (Opus labelled them while seeing the message before; 43 need it):
with the model that is on the phone now, memory was used on only 5 of those 43. Category went from 11 to 15 right.
So the memory rules are fine, but the model does not notice enough follow-ups yet. The new data targets this.

## Step 5: three retrained models, compared
Not the exam: these are the practice sets used for choosing.

| | Check set (300) | Unseen WildChat (192) | Follow-up exam, kind (60) |
|---|---|---|---|
| Model on the phone | 226 | 108 | 43 |
| New data, old way of training | 215 | 120 | 50 |
| New data, messages varied, less certain | 214 | 119 | 48 |
| All four averaged into one | 220 | 118 | 47 |

- Follow-ups are recognised much better: on unseen WildChat follow-ups, 11 of 18 instead of 3.
- Varying the messages closed part of the copying gap (98.6% to 93.4% on trained messages, about the same on unseen) and made the model steadier when a message has a typo.
- Category is a trade so far, not a clear win.

## Step 6: more real messages, labelled mostly by Qwen
5,500 more real English messages were collected. Qwen labels all of them for free.
Where Qwen and our model agree, the label is kept. Opus sees only a limited number of the disagreements.

## Where the night stopped: the Claude usage limit was reached
**The phone still has the old model.** No new model was good enough to replace it yet. The demo app is untouched and nothing is committed.
The sealed messages have not been scored with any model for category, kind, action or topic. The 100 second messages in them were used to measure the memory in step 4.

Done:
- Opus labelled 450 of the 1,500 hardest new messages (`work/v2/human_wild2_hard.jsonl`). Our model had only 161 of these 450 right, so they should be useful to learn from.
- Qwen is still labelling the 3,674 easier ones on this Mac. It is free and does not need Claude (`work/v2/wild2_qwen.jsonl`).
- Memory rules are ported to the side app. The app compiles, but this has not been run on the phone.

Left, in this order:
1. Finish the other 1,050 Opus labels. It continues where it stopped:
   `PYTHONPATH=src .venv/bin/python -m firstword.v2.label_opus work/v2/wild2_hard.jsonl work/v2/human_wild2_hard.jsonl`
2. Opus checks a sample of labels where Qwen and our model agree (`work/v2/wild2_agree_sample.jsonl`; draw it again when Qwen is done).
3. Add both sets to `data.py`, check for leaks, retrain with `--human 3 --vary 0.6 --smooth 0.1`, and average the best runs.
4. Choose on the practice sets (`work/v2/compare_all.py`), then score once on `v2/data/fresh.jsonl` and the main exam.
5. Put the winner on the phone and compare with Python, including the memory conversations.

## Step 7: carried on after the limit reset (02:11)
Opus resumed the remaining hard messages. Qwen kept going on the easier ones.
**Check of the free labels:** on 150 messages where Qwen and our model agree, Opus gives the same category on 138 (92%), kind on 145, and action on 103 of the 115 where they also agree on action. Qwen alone matched Opus on about 68% of categories. So the agreed ones are good enough to train on.

## Step 8: bigger set of real messages
Qwen finished all 3,696 easier messages; 2,296 were kept because our model agreed. Opus finished all 1,500 hard ones.
Real messages in training: **6,727, up from 1,483** for the model on the phone. Leak check against all six test sets: 0 found.
Three models are training on it.

## Step 9: choosing, then the final tests
Chosen on the practice sets only: `x_h3_vary` (messages varied, less certain, human messages counted three times). Category 443 of 650 against 396.
Then the sealed messages and the main exam were opened once. Results are in the table at the top.
On the sealed messages the category gain (43 gained, 8 lost) is far beyond luck. On the main exam (24 gained, 15 lost) it could still be luck.

**Copying:** category on trained messages is 94.0% (was 98.4%). A gap to unseen messages remains, but the big gain on sealed messages shows the model learned something general.

## Step 10: the phone
- Phone and Python gave the same answers on all 381 messages, including 221 messages inside conversations with memory.
- Speed: 31.5 ms for the new model and 32.0 ms for the old one, both with the phone locked. Earlier measurements were 13 ms. It has not been timed again with the phone unlocked.

## Step 11: memory with the new model
Of 43 real messages that need the one before, memory is now used on 20 (was 5). Category right on 22 (was 15). It was never used on the 57 that stand on their own.
The remembered subject matched the answer key on only 11 of 43. Part of this is a choice to make: for "what is the reason for that sample size?", should the subject be the sample size, or the dissertation it belongs to?

## Open questions
1. The subject question above.
2. (Done, see step 12) A chat screen in the side app.
3. Still weak: messages that are unclear, and half of the follow-ups.
4. `urgent` cutoff: left as it is. With the new model it catches 53 of 55 with 3 false alarms; asking for 60% would catch 51 with 1 false alarm.

## Step 12: the chat screen, and a rule that was not added
- The side app now opens in a chat with memory (sketch: `v2/sketch/chat_memory.html`, source: `v2/check100/phone_app`).
- Tested idea: when the model is under 50% sure of a new message's category, keep the old subject. On 57 real conversations where it would apply, the right subject was remembered 36 times without the rule and 14 times with it. Not added.

## Step 13: real replies, to teach follow-ups (25 December)
- A Kaggle "ChatGPT style dialogue" set was checked and not used: 3,000 rows, but only 5 different follow-ups.
- Can Qwen label follow-ups when it sees the message before? No: on 175 real pairs it found 23 of the 56 follow-ups. So Opus labels these.
- 2,000 real replies from inside OASST1 conversations go to training. 500 more, from other conversations, are the new sealed test. Conversations that touch an exam were left out.

### What counts as better (written before any result)
The new model replaces the one on the phone only if, on the new sealed test (500):
1. it finds clearly more follow-ups, and does not raise many more false ones, and
2. category and topic do not get worse by more than luck.
The model is chosen on the practice sets first. The sealed test is opened once, for the old model and the chosen one only.

Chosen on the practice sets before opening the sealed test: `y_h3_vary_s2`, and a message is only called a follow-up when the model is at least 70% sure.

### Result: it passed, and it is on the phone
| Second sealed test (500 real replies) | Before | Now |
|---|---|---|
| Follow-ups found (268) | 44.4% | **70.1%** |
| Kind | 67.4% | **79.8%** |
| Other messages wrongly called follow-ups (232) | 9 | 19 |
| Category | 64.6% | 66.6% (could be luck) |
| Topic | 66.7% | 68.9% (could be luck) |
| Action | 73.8% | 73.2% (could be luck) |
| Category in the chat, with memory | 63.6% | 66.2% (could be luck) |

Older tests, already opened, used only to see if something broke: main exam category 78.0 -> 78.8%, first sealed set category 69.0 -> 74.0%, three-model test all four right 58 -> 56, Hinglish in it 12 -> 9 of 20.
Previous model: `work/v2/try/x_h3_vary`. Both sealed sets are now opened, so the next round needs a new one.

## Step 14: letting the model see the previous message (experiment on the Mac)
Same model size, with the previous message as an optional second input. It reads the message alone first, and looks back only when it is not sure the message stands on its own.
Practice sets (365 real pairs): follow-ups found 99 -> 117 of 156, false ones 10 -> 12, category in the chat 230 -> 239.
Chosen before opening the third sealed test (500 pairs, half WildChat): `p1_more`, look back when under 95% sure, 60% certainty to call a follow-up.

### Result on the third sealed test (500 real pairs, opened once)
| | Today's model + memory rules | Looks back when needed |
|---|---|---|
| Follow-ups found (240) | 147 (61.3%) | **171 (71.3%)** |
| WildChat only (104) | 61 | **73** |
| New messages wrongly called follow-ups (260) | 6 | 10 |
| Right category in the chat (500) | 316 (63.2%) | **344 (68.8%)** |
| Kind (500) | 396 | **418** |
| Topic (396), action (500) | 290, 353 | 292, 361 (could be luck) |

It looked back on 46% of messages. Not in the app. Speed on the phone with the second run has not been measured. All three sealed tests are now opened.

## Step 15: looking back is in the side app
- One model does both jobs (`work/v2/try/p1_more`, now also `work/v2/model`). The steps are in `src/firstword/v2/pair.py` (`send`) and `memory.py`. The model before it is `work/v2/try/y_h3_vary_s2`.
- Phone and Python: 531 of 531 messages the same, including 371 inside conversations.
- Speed, median / slowest 5% start at: one message alone 14.1 / 27.8 ms; when it looks back, both runs together 21.9 / 36.5 ms. The look-back time is a little flattering, because the check had just read the same message once.
- An urgent message, Forget, New chat and 30 quiet minutes all clear the previous message. A greeting does not replace it.
- Seen in the check: after "fix my python code", "explain the second line" keeps the subject but gets the neutral line. The version before gave a coding line.

## Step 16: a typo in a small word ("within tit?")
Found while using the app: after "Explain me what is dynamic programming" and "Go in detail", the message "How recursion is helpful within tit?" was read as a new subject.
Cause: training typos were only ever put in longer words, never in "it", "this" or "that".
1. Small words are now mistyped in training too (`--short 0.3`). Practice pairs with a mistyped small word: follow-ups found 217 -> 262 of 369, false ones 17 -> 27 of 273.
2. When the category is unsure but a topic was found, the line is "Looking into {topic}…". The topic is right in 169 of 218 such cases (78%), as often as when the category is sure (76%).
3. Looking back at the message that set the subject, instead of the last one: no gain on 198 longer chats (category 129 against 128, follow-ups 61 against 62). Not used.
Chosen before opening the sealed long chats: `p2_short`. It passes if it is better on mistyped messages and not worse than luck on messages as they were typed.

Sealed long chats (199, opened once with `p2_short`): mistyped follow-ups found 40 -> 46 of 65 (luck 0.07); as typed, follow-ups 59 -> 61 of 86, but category in the chat 126 -> 122 of 199 (luck 0.22). The first sealed set also slipped, 221 -> 215 of 300 (luck 0.15). Each could be luck, but both point down, so `p2_short` was not used as it is.
Instead: `avg_p2`, the average of the weights of `p1_more` and `p2_short`, chosen on the practice sets only. Mistyped follow-ups found 246 of 369 (was 217), false 19 (was 17), category on the check set 216 (was 218), WildChat pairs 111 (was 104).
This choice came after the sealed long chats were opened, so `avg_p2` has no untouched test of its own.

`avg_p2` on tests that were already opened (only to see if something broke):
| | Before (`p1_more`) | `avg_p2` |
|---|---|---|
| Main exam (400): category | 320 | 323 |
| First sealed set (300): category / action | 221 / 232 | 219 / 226 (action: luck 0.03) |
| Third sealed set (500 pairs): follow-ups found, false, category | 171, 10, 344 | 172, 9, 343 |
| Long chats (199): category in the chat | 126 | 127 |
| Long chats with a small word mistyped: follow-ups found (65) | 40 | 42 (could be luck) |

So the typo gain is clear on the practice messages (+29 of 369) but small on the long chats. Installed in the side app: phone and Python agree on 531 of 531; 14.5 ms alone, about 23 ms when it looks back.

## Step 17: the full phone benchmark
Same method as version 1, plus typing in a real chat and the 8-bit model. Table: `results/phone_v2/summary.csv`.
- Typing, message alone: 12.4 ms (version 1: 10.7). In a chat: 26.2 ms, because half-typed messages make it look back 86% of the time. The 23 ms in step 16 was a quick check and too low.
- Load 206 ms. Memory added by the model 131 MB. Battery 31.6 °C before and after 10 minutes of typing.
- Open question: after minute 6 of that test, runs on messages of the same length took about 7 ms longer. Battery temperature and the phone's thermal status did not move. Seen once. Version 1 did not show it.
- 8-bit: 23 MB, 3.3 ms instead of 6.7. Main exam category 323 -> 316 of 400 (luck 0.21), category in the chat 343 -> 330 of 500 (luck 0.04), follow-ups 172 -> 163 of 240 (luck 0.06). Not used.

## Step 18: a script to make data on another computer
`v2/make_data/make_data.py` asks any local LLM for pairs and single messages, then labels them in a separate step. Tried here with Qwen only.
