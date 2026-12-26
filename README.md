# firstword

How fast and how safely can a ~22M-parameter model make a chat app feel instant?
Experiment code for Article 1: a tiny classifier picks an instant "opening response"
while the main LLM is still generating.

<p align="center">
  <img src="media/demo.gif" width="400" alt="The firstword app: a message is typed, its category appears on the pause, and an opening reply appears on send. Two messages match a category; the third gets No clear match.">
</p>

The Android app, fully offline. The category appears when you pause, and the opening reply when you send.
On the last message the model isn't sure enough, so it says so instead of guessing.
*Recorded on an emulator, so ignore the times on screen. On a real phone (Snapdragon 8+ Gen 1) the median is 10.7 ms while typing.*

## Setup
```
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
```
LM Studio must serve `qwen/qwen3.5-9b` at http://localhost:1234/v1 (override with `LM_URL`).

## Run stages
Each stage reads the previous stage's output and writes its own:
```
python -m firstword.env_check      # stage 0
```
Tests: `pytest` (fast), `pytest -m slow` (model-loading).

## Phone app (Article 2)
An offline Android chat screen: the model names your message when you pause, and an opener appears when you send.
Needs Android Studio and a connected arm64 phone (Android 8 or later).
```
.venv/bin/pip install -e '.[dev,phone]'
python -m firstword.export_phone        # model, openers and expected answers -> android/app/src/*/assets
cd android
export JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home"
./gradlew :app:installRelease           # the demo app
./gradlew :app:testDebugUnitTest        # fast tests, on the computer
./gradlew :app:connectedDebugAndroidTest  # phone tests, including "same answers as Python" (removes the demo app: reinstall after)
./bench.sh trial                        # two-minute check of the benchmark
./bench.sh                              # full benchmark, about 27 minutes -> results/phone/raw
```
Then `python -m firstword.phone_report` writes `results/phone/summary.csv`.
`python -m firstword.partial_study` measures guesses on half-typed messages -> `results/partial/`.

ONNX Runtime's official builds report usage to Microsoft by default. The app removes its network permissions and
reporting component, and both the app and `export_phone` set `ORT_DISABLE_TELEMETRY=1`.

## Version 2: what the message is about, and a memory for the chat
<p align="center">
  <img src="media/demo_v2.gif" width="400" alt="The firstword v2 app: after a question about making pasta, 'make it spicier' is answered about the pasta. After 'plan a trip to goa' the remembered subject changes, and 'make it cheaper' is answered about the trip.">
</p>

The v2 side app, fully offline. "Make it spicier" and "make it cheaper" don't say what "it" is, so the app uses the subject it remembers.
*Recorded on an emulator.*

Version 1 (the demo above) names one category. Version 2 reads four things from a message, in one pass of one small model:

| It reads | Choices | "fix my python code for sorting a list" |
|---|---|---|
| **Category** | 33, such as `coding`, `food`, `travel`, `urgent` | `coding` |
| **Kind** | `topic`, `follow_up`, `greeting`, `unclear` | `topic` |
| **Action** | 10, such as `explain`, `create`, `edit`, `fix` | `fix` |
| **Topic** | words copied from the message | python code for sorting a list |

The opening line is a fixed template filled with the topic: "Working on python code for sorting a list…". No LLM is involved.

**It follows the chat.** A small memory outside the model keeps the current subject, so a follow-up gets a sensible line:

| You type | Kind | Opening line |
|---|---|---|
| how do i make pasta at home | `topic` | Looking up pasta at home… |
| make it spicier | `follow_up` | Looking up pasta at home… |
| thanks | `greeting` | You're welcome! |

- When a message may not stand on its own, the model reads it again next to the previous one.
- When the category is unsure but the topic is clear, it says "Looking into {topic}…" instead of guessing a category.
- The memory lives only in RAM. It clears on "Forget", "New chat", closing the app, 30 quiet minutes, or an urgent message.

**How good is it?** On real messages that were kept out of training:

| Test | Result |
|---|---|
| Category, 400 messages | 80.8% |
| Kind | 96.8% |
| Action | 78.0% |
| Topic, on the 387 that have one | 77.0% |
| Follow-ups found, 500 pairs of messages from real chats | 172 of 240 (9 false alarms in the other 260) |
| Right category inside a chat, same 500 pairs | 68.6% |
| Phone and Python give the same answer | 531 of 531 |

These tests were also run on earlier versions during development, so expect slightly lower numbers on new messages.

**How fast is it?** Measured on the same phone and in the same way as version 1 (Snapdragon 8+ Gen 1):

| | Version 1 | Version 2 |
|---|---|---|
| While typing, message read alone, median | 10.7 ms | 12.4 ms |
| While typing in a chat, median | – | 26.2 ms |
| While typing in a chat, slowest 5% take longer than | – | 36.9 ms |
| Load the model | 252 ms | 206 ms |
| Memory added by the model, after 1,000 runs | 130 MB | 131 MB |
| Battery temperature change, 10 minutes of typing | -0.5 °C | 0.0 °C |

In that 10-minute test, version 2 became about 7 ms slower after the sixth minute. The phone reported no overheating, and the cause is not known yet.
All numbers: `results/phone_v2/summary.csv`.

**Where it still fails**
- It misses more than a quarter of follow-ups. After "plan a trip to goa", it takes "what if it rains" as a new topic.
- Some topics are too long, such as "laptop is good for video editing".
- It is tuned for English. Hinglish often works, but less reliably.
- The model file is 91 MB. An 8-bit version is 23 MB and twice as fast, but finds fewer follow-ups (163 instead of 172 of 240), so the app uses the full one.

**Try it.** The side app is in `v2/check100/phone_app/`, with its own README. It installs next to the demo app.
The code is in `src/firstword/v2/`, and `v2/NIGHT_LOG.md` tells the story of each training round.
The trained v2 model and its training messages are not in this repo, because they include real people's chat messages.
You can read the code and run its fast tests (`pytest tests/test_v2_memory.py`), but the exact model can't be rebuilt from here.

Layout: `data/` inputs, `work/` intermediates, `results/` final numbers + charts.

## Not in this repo
Trained models and raw teacher output stay out of git because of their size. The cleaned training data for version 1 is here, in `work/clean/`.
To rebuild the model the demo app uses, run these before the phone steps above:
```
python -m firstword.students.b_minilm --arms clinc   # -> work/models/b_minilm__clinc
python -m firstword.export_phone                     # -> android/app/src/*/assets
```
A retrained model can differ slightly from the one behind the published numbers.

## Credits
- **CLINC150** (`data/clinc/`, converted to JSONL; a few messages in `v2/label/`): Larson et al., "An Evaluation Dataset for Intent Classification and
  Out-of-Scope Prediction", EMNLP-IJCNLP 2019, https://www.aclweb.org/anthology/D19-1131.
  Licensed under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).
- **OpenAssistant OASST1** (messages in `v2/label/`, also used for training): https://huggingface.co/datasets/OpenAssistant/oasst1.
  Licensed under [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0).
- **Databricks Dolly 15k** (messages in `v2/label/` and `v2/test3/`, also used for training): https://huggingface.co/datasets/databricks/databricks-dolly-15k.
  Licensed under [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). Labels were added; the messages keep that licence.
- **WildChat-1M** (used for training and testing, messages not included here): https://huggingface.co/datasets/allenai/WildChat-1M.
  Licensed under [ODC-BY](https://opendatacommons.org/licenses/by/1-0/).
- **Base model:** [`sentence-transformers/all-MiniLM-L6-v2`](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2).
- **Roboto Flex** font: SIL Open Font License, see `android/licences/RobotoFlex-OFL.txt`.
