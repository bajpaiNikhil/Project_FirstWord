"""Stage 0: hardware, LM Studio reachability, structured output, thinking-mode timing.
Run: python -m firstword.env_check"""
import json, time, platform
from firstword.common import *

SCHEMA = {"type": "json_schema", "json_schema": {"name": "queries", "strict": True, "schema": {
    "type": "object", "properties": {"queries": {"type": "array", "items": {"type": "string"}}},
    "required": ["queries"], "additionalProperties": False}}}
PROMPT = ("Write 5 different short messages a user might type to a company chat assistant "
          "to ask about their remaining vacation days. Return JSON.")

def call(extra=None, system=None):
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": PROMPT}]
    t = time.time()
    r = client().chat.completions.create(model=TEACHER, messages=msgs, temperature=TEMPERATURE,
        response_format=SCHEMA, max_tokens=2000, extra_body=extra or {})
    dt = time.time() - t
    m = r.choices[0].message
    reasoning = (m.model_extra or {}).get("reasoning_content") or (m.model_extra or {}).get("reasoning")
    return dict(secs=round(dt, 2), completion_tokens=r.usage.completion_tokens,
                tok_per_s=round(r.usage.completion_tokens / dt, 1), content=m.content,
                reasoning=reasoning, finish=r.choices[0].finish_reason)

def median(xs):
    xs = sorted(xs); return xs[len(xs)//2]

if __name__ == "__main__":
    seed_all()
    print("python", platform.python_version(), "| machine", platform.machine(), "| device:", pick_device())
    print("models:", [m.id for m in client().models.list().data])
    call()  # warm-up so model load time is not counted
    rows = []
    for name, kw in [("schema, default", {}),
                     ("schema, enable_thinking=false", {"extra": {"chat_template_kwargs": {"enable_thinking": False}}})]:
        rs = [call(**kw) for _ in range(5)]
        ok = 0
        for r in rs:
            try: json.loads(r["content"] or r["reasoning"]); ok += 1
            except Exception: pass
        rows.append((name, median([r["secs"] for r in rs]), median([r["completion_tokens"] for r in rs]),
                     median([r["tok_per_s"] for r in rs]), f"{ok}/5", sum(1 for r in rs if r["content"]) ))
    print("\n%-32s %8s %8s %8s %8s %s" % ("config", "s/call", "tokens", "tok/s", "parses", "calls with content"))
    for r in rows: print("%-32s %8s %8s %8s %8s %s" % r)
