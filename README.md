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

Layout: `data/` inputs, `work/` intermediates, `results/` final numbers + charts.

## Not in this repo
Trained models and raw teacher output stay out of git because of their size. The cleaned training data is here, in `work/clean/`.
To rebuild the model the phone app uses, run these before the phone steps above:
```
python -m firstword.students.b_minilm --arms clinc   # -> work/models/b_minilm__clinc
python -m firstword.export_phone                     # -> android/app/src/*/assets
```
A retrained model can differ slightly from the one behind the published numbers.

## Credits
- **CLINC150** (`data/clinc/`, converted to JSONL): Larson et al., "An Evaluation Dataset for Intent Classification and
  Out-of-Scope Prediction", EMNLP-IJCNLP 2019, https://www.aclweb.org/anthology/D19-1131.
  Licensed under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).
- **Base model:** [`sentence-transformers/all-MiniLM-L6-v2`](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2).
- **Roboto Flex** font: SIL Open Font License, see `android/licences/RobotoFlex-OFL.txt`.
