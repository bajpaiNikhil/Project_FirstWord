"""Check and merge the model's answers. Save each reply as v2/label/answer_check_1.jsonl, answer_test_1.jsonl and so on, then:
    .venv/bin/python v2/label/check_answers.py"""
import json, re
from pathlib import Path

HERE = Path(__file__).parent
PROMPT = (HERE / "LABEL_PROMPT.md").read_text()
CATS = set(re.findall(r"^([a-z_]+): ", PROMPT, re.M))
KINDS, ACTIONS = [re.findall(r"^- (\w+): ", PROMPT[PROMPT.index(a):PROMPT.index(b)], re.M) for a, b in (("**2. kind**", "**3. action**"), ("**3. action**", "**4. topic"))]

def read(p):
    for n, l in enumerate(p.read_text().splitlines(), 1):
        l = l.strip()
        if not l or l.startswith("```"): continue
        try: yield json.loads(l)
        except json.JSONDecodeError: print(f"  {p.name} line {n}: not valid JSON")

def problems(r, text):
    k, t, i = r.get("kind"), r.get("topic_copied", ""), r.get("topic_inferred", "")
    if r.get("category") not in CATS: yield f"unknown category {r.get('category')!r}"
    if k not in KINDS: yield f"unknown kind {k!r}"
    if r.get("action") not in ACTIONS: yield f"unknown action {r.get('action')!r}"
    if k == "topic" and not (t and i): yield "topic is empty"
    if k in ("greeting", "unclear") and (t or i): yield f"has a topic but kind is {k}"
    if bool(t) != bool(i): yield "only one of the two topics is filled in"
    if t and t not in text: yield f"copied topic {t!r} is not in the message"
    if len(t.split()) > 9 or len(i.split()) > 4: yield "topic is too long"

def main():
    rows = {r["id"]: r for r in map(json.loads, open(HERE / "reserved.jsonl"))}; got, bad = {}, 0
    for p in sorted(HERE.glob("answer_*.jsonl")):
        for r in read(p):
            if r.get("id") not in rows: print("  unknown id", r.get("id")); bad += 1; continue
            for m in problems(r, rows[r["id"]]["text"]): print(f"  {r['id']}: {m}"); bad += 1
            got[r["id"]] = r
    picks = {r["id"]: r for r in read(HERE / "my_picks.jsonl") if r["pick"]} if (HERE / "my_picks.jsonl").exists() else {}
    for i, r in got.items():                                   # a person's pick is final; "both" means either category counts
        k = picks.get(i); r["categories"] = [r["category"]] if not k else k["options"] if k["pick"] == "both" else [k["pick"]]
        if r["category"] not in r["categories"]: r["category"] = r["categories"][0]
    if picks: print(f"{len(picks)} categories decided by hand")
    for s in ("check", "test"):
        ids = [i for i in rows if rows[i]["set"] == s]; have = [i for i in ids if i in got]
        print(f"{s}: {len(have)} of {len(ids)} labelled")
        with open(HERE / f"gold_{s}.jsonl", "w") as f:
            for i in have: f.write(json.dumps({**rows[i], **got[i]}, ensure_ascii=False) + "\n")
    print(bad, "problems to fix" if bad else "problems")
    mine = [r for r in read(HERE / "my_50.jsonl") if r["category"]] if (HERE / "my_50.jsonl").exists() else []
    both = [(m, got[m["id"]]) for m in mine if m["id"] in got]
    if both:
        for k in ("category", "kind", "action"): print(f"you and the model agree on {k}: {sum(a[k] == b[k] for a, b in both)} of {len(both)}")
        for a, b in both:
            if a["category"] != b["category"]: print(f"  {a['id']} you: {a['category']} / the model: {b['category']} | {a['message'][:80]}")

if __name__ == "__main__": main()
