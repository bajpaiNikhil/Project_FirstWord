"""Build the message lists to be labelled. Run once from the project root:
    .venv/bin/python v2/label/make_batches.py
Needs internet (downloads OASST1 and Dolly from Hugging Face the first time).

Makes two separate sets of human-written messages:
  check  300 messages: compare Qwen's labels with these before trusting it
  test   400 messages: the new sealed test. Never show these to Qwen, never tune on them
and v2/label/reserved.jsonl, the messages that must be kept out of training."""
import json, random, re, sys
from pathlib import Path

HERE = Path(__file__).parent
SEED, PER_FILE = 13, 100
PLAN = {"check": {"oasst1": 170, "dolly": 90, "clinc": 40}, "test": {"oasst1": 230, "dolly": 120, "clinc": 50}}

def norm(t): return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", t.lower())).strip()
def usable(t): return 1 <= len(t.split()) <= 40 and len(t) <= 300

def load_sources():
    from datasets import load_dataset
    oa = []
    for r in load_dataset("OpenAssistant/oasst1", split="train+validation"):
        if r["parent_id"] is None and r["role"] == "prompter" and r["lang"] == "en" and not r["deleted"] and not r["synthetic"]:
            d = r.get("detoxify") or {}
            if max(d.get("toxicity") or 0, d.get("sexual_explicit") or 0) < .5: oa.append(r["text"])
    do = [r["instruction"] for r in load_dataset("databricks/databricks-dolly-15k", split="train") if not r["context"].strip()]
    cl = [json.loads(l)["text"] for l in open("data/clinc/train.jsonl")]      # train split only: val and test are already used
    return {"oasst1": oa, "dolly": do, "clinc": cl}

def pick(sources):
    rng, seen, sets = random.Random(SEED), set(), {k: [] for k in PLAN}
    for name in ("oasst1", "dolly", "clinc"):
        pool = []
        for t in sources[name]:
            t = re.sub(r"\s+", " ", t).strip()
            if usable(t) and norm(t) and norm(t) not in seen: seen.add(norm(t)); pool.append(t)
        rng.shuffle(pool)
        need = sum(p[name] for p in PLAN.values())
        if len(pool) < need: sys.exit(f"{name}: only {len(pool)} usable messages, need {need}")
        for s, p in PLAN.items(): sets[s] += [(name, pool.pop()) for _ in range(p[name])]
    for s in sets: rng.shuffle(sets[s])
    return sets

def write_asks(rows):
    prompt = (HERE / "LABEL_PROMPT.md").read_text()
    for s in PLAN:
        R = [r for r in rows if r["set"] == s]
        for b in range(0, len(R), PER_FILE):
            out = HERE / f"ask_{s}_{b // PER_FILE + 1}.md"
            out.write_text(prompt + "\n" + "\n".join(json.dumps(dict(id=r["id"], message=r["text"]), ensure_ascii=False) for r in R[b:b + PER_FILE]) + "\n"); print("wrote", out)

def main():
    """If the messages were already picked, only the instructions in the ask files are refreshed. The messages never change."""
    f = HERE / "reserved.jsonl"
    if not f.exists():
        sets = pick(load_sources())
        f.write_text("".join(json.dumps(dict(id=f"{s}{i + 1:03d}", set=s, source=src, text=t), ensure_ascii=False) + "\n" for s, rows in sets.items() for i, (src, t) in enumerate(rows)))
    rows = [json.loads(l) for l in open(f)]; write_asks(rows); mine = HERE / "my_50.jsonl"
    if not mine.exists():
        check = [r for r in rows if r["set"] == "check"]; keep = sorted(random.Random(SEED + 1).sample(range(len(check)), 50))
        mine.write_text("".join(json.dumps(dict(id=check[i]["id"], message=check[i]["text"], category="", kind="", action="", topic_copied="", topic_inferred=""), ensure_ascii=False) + "\n" for i in keep)); print("wrote", mine, "(label these yourself, before you look at the model's answers)")

if __name__ == "__main__": main()
