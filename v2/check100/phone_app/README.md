# firstword v2 check

The side app: a chat to try the v2 model with its running memory, and a check that compares the phone with Python.

The model is not in the repo. From the project root, make it first, then build with JDK 21 or newer:

    mkdir -p v2/check100/phone_app/app/src/main/assets
    HF_HUB_OFFLINE=1 PYTHONPATH=src .venv/bin/python v2/check100/export_v2.py v2/check100/phone_app/app/src/main/assets work/v2/python_answers.jsonl
    cd v2/check100/phone_app && ./gradlew :app:installRelease

The app opens in the chat. Start the check with `adb shell am start -n com.firstword.v2check/.CheckActivity`.
