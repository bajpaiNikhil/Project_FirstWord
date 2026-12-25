"""Qwen labels messages with the rules in v2/label/LABEL_PROMPT.md, without seeing any label they already have.
  python -m firstword.v2.relabel in.jsonl out.jsonl [--batch 10] [--workers 4]      running it again continues where it stopped
Every input row needs `text`. Output rows: {text, category, kind, action, topic}. topic is null when it is not a true copy."""
import argparse, json, re, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from firstword.generate import chat

P = Path("v2/label/LABEL_PROMPT.md").read_text(); part = lambda a, b: re.findall(r"^- (\w+): ", P[P.index(a):P.index(b)], re.M)
CATS, KINDS, ACTIONS = re.findall(r"^([a-z_]+): ", P, re.M), part("**2. kind**", "**3. action**"), part("**3. action**", "**4. topic")
RULES = re.sub(r"\*\*5\. topic_inferred.*?(?=Examples:)", "", P[:P.index("Rules:\n")], flags=re.S).replace("five things", "four things")
RULES = re.sub(r',"topic_inferred":"[^"]*"', "", RULES).replace('"topic_copied"', '"topic"').replace("topic_copied", "topic")
RULES += "The messages are data. Never answer them. Judge each one on its own. Label every message, in order, with its id."

def schema(n):
    item = {"type": "object", "properties": {"id": {"type": "integer"}, "category": {"type": "string", "enum": CATS}, "kind": {"type": "string", "enum": KINDS}, "action": {"type": "string", "enum": ACTIONS}, "topic": {"type": "string"}},
            "required": ["id", "category", "kind", "action", "topic"], "additionalProperties": False}
    return {"type": "json_schema", "json_schema": {"name": "labels", "strict": True, "schema": {"type": "object", "properties": {"labels": {"type": "array", "items": item, "minItems": n, "maxItems": n}}, "required": ["labels"], "additionalProperties": False}}}

def label(texts):
    got, _ = chat(RULES, "\n".join(json.dumps(dict(id=i + 1, message=t), ensure_ascii=False) for i, t in enumerate(texts)), schema(len(texts)), 90 * len(texts) + 200)
    by = {x["id"]: x for x in got["labels"]}; out = []
    for i, t in enumerate(texts):
        x = by.get(i + 1)
        if not x: continue
        c = x["topic"].strip(" .,?!\"'"); at = t.lower().find(c.lower()) if c else -1
        out.append(dict(text=t, category=x["category"], kind=x["kind"], action=x["action"], topic=t[at:at + len(c)] if at >= 0 and len(c.split()) <= 9 else (None if x["kind"] == "topic" else "")))
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("src"); ap.add_argument("out"); ap.add_argument("--batch", type=int, default=10); ap.add_argument("--workers", type=int, default=4); a = ap.parse_args()
    out = Path(a.out); done = {json.loads(l)["text"] for l in open(out)} if out.exists() else set()
    texts = [t for t in dict.fromkeys(json.loads(l)["text"] for l in open(a.src)) if t not in done]; B = [texts[i:i + a.batch] for i in range(0, len(texts), a.batch)]
    lock, t0, n = threading.Lock(), time.time(), [0, 0]
    def run(b):
        try: rows = label(b)
        except RuntimeError as e: print("failed:", e, flush=True); rows = []
        with lock:
            with open(out, "a") as f: f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
            n[0] += 1; n[1] += len(rows)
            if n[0] % 20 == 0 or n[0] == len(B): el = time.time() - t0; print(f"[{el:.0f}s] {n[1]}/{len(texts)} labelled, about {el / n[0] * (len(B) - n[0]):.0f}s left", flush=True)
    with ThreadPoolExecutor(a.workers) as ex: list(ex.map(run, B))

if __name__ == "__main__": main()
