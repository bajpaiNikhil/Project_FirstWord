"""Build v2/data/train.jsonl, dev.jsonl and heldout.jsonl from these sources:
  1. TOPICS_V2.md        labelled messages, 1,200 topics (240 held out, never trained on)
  2. extra_topics.tsv    ideas the topic list lacks (computer science, science, history...)
  3. CLINC150 train      human-written requests, category only (no topic labels)
  4. a few vague follow-ups
  5. LABELLED_V2.md      optional: all labelled messages (grouped by category and kind, topic marked «like this»)
  6. Qwen's gap messages  work/v2/gen/gaps*/rows.jsonl, kept only when Qwen's blind second label agrees (relabel.py)
  7. work/v2/human_oasst.jsonl   real questions people typed (OpenAssistant OASST1, Apache 2.0), labelled by Opus. Never cut by the cap
  8. work/v2/human_wildchat.jsonl  real English chat messages (WildChat, ODC-BY), labelled by Opus. 300 of them are kept out of training as v2/data/fresh.jsonl
  9. work/v2/human_wild2_hard.jsonl  WildChat messages our model was unsure of, labelled by Opus
 10. work/v2/wild2_qwen.jsonl       easier WildChat messages: kept only when Qwen and our model gave the same category and kind
 11. work/v2/human_replies.jsonl    real replies from inside OASST1 conversations; Opus saw the message before when it chose the kind
Kind follow_up/unclear, actions and some missing topics come from those blind labels: work/v2/labelled_qwen*.jsonl
Run: python -m firstword.v2.data v2/data/TOPICS_V2.md v2/data/LABELLED_V2.md"""
import collections, hashlib, json, random, re, sys
from pathlib import Path
from firstword.v2.labels import CATEGORIES, CLINC_KIND, CLINC_TO_CATEGORY

D, G, SEED, PER_INTENT, CAP = Path("v2/data"), Path("work/v2"), 13, 40, 700

HINGLISH = re.compile(r"\b(hai|hain|kya|kaise|ka|ki|ke|mein|mujhe|karo|karna|batao|liye|nahi|bhai|mera|meri|mere|kar|chahiye|karein|ko|yaar|samjhao|kyu|kab|kahan)\b", re.I)
def hinglish(t): return len(HINGLISH.findall(t)) >= 2
def norm(t): return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", t.lower())).strip()
def cells(l): return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", l.strip())[1:-1]]

def parse_topics_doc(path):
    topics, rows, cat, part, topic = [], [], None, None, None
    for l in open(path):
        l = l.rstrip("\n")
        if m := re.match(r"## (\w+)$", l): cat, part, topic = m[1], None, None
        elif l.startswith("### "): part, topic = "topics" if l.startswith("### Topics") else "messages", None
        elif m := re.match(r"\*\*(.+?)\*\*(?: \*\(held out\)\*)?$", l): topic = m[1]
        elif l.startswith("|") and cat in CATEGORIES:
            c = cells(l)
            if c[0] in ("topic", "message") or not "".join(c).strip("-: "): continue
            if part == "topics": topics.append(dict(topic=c[0], category=cat, aliases=[] if c[1] == "—" else [c[1]], split=c[2]))
            elif len(c) == 4:
                kind = c[2] if c[2] != "—" else None
                rows.append(dict(text=c[0], category=c[1].split(" (")[0], kind=kind, topic=(c[3] if c[3] != "—" else "") if kind else None, source="topics_doc", from_topic=topic, group=cat))
    split = {(t["category"], t["topic"]): t["split"] for t in topics}
    for r in rows: r["heldout"] = split.get((r.pop("group"), r["from_topic"])) == "held_out"
    return topics, rows

def parse_labelled_doc(path):
    rows, cat, kind = [], None, None
    for l in open(path):
        l = l.rstrip("\n")
        if m := re.match(r"## (\w+) \(", l): cat, kind = m[1], None
        elif m := re.match(r"### (.+?) \(", l): kind = m[1] if m[1] in ("topic", "vague", "greeting") else None
        elif l.startswith("- ") and cat in CATEGORIES:
            m = re.search(r"«(.+?)»", l); text = l[2:].replace("«", "").replace("»", "").strip()
            topic = m[1].strip() if m else ""
            if kind == "topic" and not topic: k, topic = None, None
            elif kind is None: k, topic = None, None
            elif cat == "general" and kind == "topic": k, topic = None, None      # "«Nothing to work with»": these topic labels are mostly noise
            else: k = kind
            if text: rows.append(dict(text=text, category=cat, kind=k, topic=topic, source="labelled_doc", from_topic=None, heldout=False))
    return rows

def near_heldout(topics, held):
    """True for a message that is, names, or closely copies something held out."""
    names = [norm(n) for t in topics if t["split"] == "held_out" for n in [t["topic"], *t["aliases"]]]
    names = [n for n in names if len(n) > 3]; stem = lambda w: w[:-1] if len(w) > 3 and w.endswith("s") else w
    sets = [frozenset(map(stem, n.split())) for n in names]; texts = {norm(r["text"]) for r in held}; spans = {norm(r["topic"]) for r in held if r["topic"] and len(r["topic"].split()) > 1}
    def f(r):
        n = norm(r["text"]); w = set(map(stem, n.split()))
        return n in texts or any(s <= w for s in sets) or any(f" {x} " in f" {n} " for x in spans)
    return f

PATTERNS = {
 "concepts": ["explain {t}", "explain me {t}", "what is {t}", "what is {t}?", "how does {t} work", "can you explain {t} in simple words", "tell me about {t}", "what do you mean by {t}", "explain me what is {t}", "{t} kya hai", "{t} samjhao", "{t}", "teach me {t} with an example", "i dont understand {t}", "why is {t} important", "{t} explained simply", "give me an overview of {t}"],
 "coding": ["write code for {t}", "write a program for {t}", "how do i implement {t} in python", "{t} code in java", "my {t} code is not working", "fix my {t} code", "give me a function for {t}", "write a script for {t}", "why am i getting an error in {t}"],
 "society": ["why did {t} happen", "what caused {t}", "tell me about {t}", "was {t} justified", "explain {t}", "what is your opinion on {t}", "should we support {t}", "{t} kya hai", "history of {t}", "is {t} good or bad"],
 "math_reasoning": ["what is {t}", "calculate {t}", "solve {t}", "{t}", "find {t}", "how much is {t}"],
 "urgent": ["my {t} got hacked", "someone is using my {t}", "i lost my {t}", "someone got into my {t}", "there is a fraud on my {t}", "my {t} was stolen"],
}
VAGUE = ["make it longer", "shorter please", "make it better", "continue", "go on", "try again", "do it again", "can you change it", "what about that one", "and the second one?", "i dont like it", "explain more", "give me more", "one more", "say that again in simple words", "is that right?", "are you sure", "why", "how", "ok do it", "yes that one", "not this one", "make it simple", "add more details", "help me with this", "can you help me", "i have a question", "thoda chota karo", "aur batao", "phir se karo", "dusra wala", "change the tone", "fix it", "what does it mean", "explain the concept", "help me with my project"]

def near(a, b):
    a, b = a.lower().split(), b.lower().split(); c = sum((collections.Counter(a) & collections.Counter(b)).values()); return bool(a and b) and 2 * c / (len(a) + len(b)) >= .6

def second_labels():
    """What a second labeller said about a message without seeing the label it already had. Opus wins over Qwen."""
    return {norm(r["text"]): {**r, "by": by} for by in ("qwen", "opus") for f in sorted(G.glob(f"labelled_{by}*.jsonl")) for r in map(json.loads, open(f))}

def gap_rows(second):
    for f in sorted(G.glob("gen/gaps*/rows.jsonl")):
        for r in map(json.loads, open(f)):
            q = second.get(norm(r["text"]))
            if q and q["by"] == "opus":                        # Opus settles the cases where Qwen disagreed with itself
                if q["kind"] != "greeting": yield dict(text=r["text"], category=q["category"], kind=q["kind"], topic=q["topic"], source="gaps", from_topic=r["job"], heldout=False)
                continue
            if not q or (r["kind"] == "topic" and (q["category"] != r["category"] or q["kind"] != "topic")) or (r["kind"] != "topic" and q["kind"] != "follow_up"): continue
            topic = "" if r["kind"] != "topic" else r["topic"] if r["topic"] and q["topic"] and near(r["topic"], q["topic"]) else None
            yield dict(text=r["text"], category=r["category"], kind="topic" if r["kind"] == "topic" else "follow_up", topic=topic, source="gaps", from_topic=r["job"], heldout=False)

def agreed():
    """Real messages where Qwen and our own model, asked separately, gave the same category and kind. Action and topic are kept only where they agree too."""
    if not (G / "wild2_qwen.jsonl").exists(): return []
    ours, out = {r["text"]: r for r in map(json.loads, open(G / "wild2_ours.jsonl"))}, []
    for q in map(json.loads, open(G / "wild2_qwen.jsonl")):
        o = ours[q["text"]]
        if o["confidence"] < .6 or (q["category"], q["kind"]) != (o["category"], o["kind"]): continue
        topic = "" if q["kind"] in ("greeting", "unclear") else q["topic"] if q["topic"] and o["topic"] and near(q["topic"], o["topic"]) else None
        out.append(dict(text=q["text"], category=q["category"], kind=q["kind"], action=q["action"] if q["action"] == o["action"] else None, topic=topic, source="agreed", from_topic=None, heldout=False))
    return out

def improve(r, second):
    """Split the old kind `vague`, add the action, and fill a missing topic. Anything the two labels disagree on is left unlabelled, not guessed."""
    if r["source"] in ("human", "agreed"): return r
    q = second.get(norm(r["text"])); r["action"] = None
    if q and q["by"] == "opus" and r["source"] != "gaps": return {**r, **{k: q[k] for k in ("category", "kind", "action", "topic")}}      # an old `vague` row, labelled again in full
    if r["kind"] == "vague":
        r["kind"] = q["kind"] if q and q["kind"] in ("follow_up", "unclear") else None; r["topic"] = "" if r["kind"] else None
        if r["kind"]: r["action"] = q["action"]
    elif r["kind"] == "greeting": r["action"] = "none"
    elif q and q["category"] == r["category"]:
        r["action"] = q["action"]
        if r["topic"] is None and q["kind"] == "topic" and q["topic"]: r["kind"], r["topic"] = "topic", q["topic"]
    return r

def main():
    rng = random.Random(SEED); D.mkdir(parents=True, exist_ok=True)
    topics, rows = parse_topics_doc(sys.argv[1])
    (D / "topics.jsonl").write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in topics))
    held = [r for r in rows if r["heldout"]]; assert len(held) > 300, "held-out topics were not found, so they would leak into training"
    train = [r for r in rows if not r["heldout"]]
    if len(sys.argv) > 2:
        full = parse_labelled_doc(sys.argv[2]); bad = near_heldout(topics, held); have = {norm(r["text"]) for r in train}
        new = [r for r in full if norm(r["text"]) not in have]; keep = [r for r in new if not bad(r)]
        print(f"labelled doc: {len(full)} messages, {len(full) - len(new)} already had, {len(new) - len(keep)} dropped as too close to a held-out topic, {len(keep)} added"); train += keep
    for l in open(D / "extra_topics.tsv"):
        cat, names = l.rstrip("\n").split("\t")
        for t in names.split("; "):
            n = 5 if cat == "concepts" else 4
            for p in rng.sample(PATTERNS[cat], n): train.append(dict(text=p.format(t=t), category=cat, kind="topic", topic=re.sub(r"^(my|i|there is a) ", "", p.format(t=t)) if cat == "urgent" else t, source="extra", from_topic=t))
    by = collections.defaultdict(list)
    for r in map(json.loads, open("data/clinc/train.jsonl")): by[r["intent"]].append(r["text"])
    for i, texts in sorted(by.items()):
        if i in CLINC_TO_CATEGORY:
            k = CLINC_KIND.get(i)
            for t in rng.sample(texts, min(PER_INTENT, len(texts))):
                train.append(dict(text=t, category=CLINC_TO_CATEGORY[i], kind=k or ("topic" if CLINC_TO_CATEGORY[i] != "general" else None), topic="" if k else None, source="clinc", from_topic=i))
    train += [dict(text=t, category="general", kind="vague", topic="", source="vague", from_topic=None) for t in VAGUE for _ in range(3)]
    second = second_labels(); bad = near_heldout(topics, held); new = [r for r in gap_rows(second) if not bad(r)]; print("gap messages kept:", len(new), dict(collections.Counter(r["kind"] for r in new))); train += new
    human = [json.loads(l) for l in open(G / "human_oasst.jsonl")]
    if (G / "human_wildchat.jsonl").exists():
        turn = {r["text"]: r["turn"] for r in map(json.loads, open(G / "wildchat_pool.jsonl"))}; wild = sorted(map(json.loads, open(G / "human_wildchat.jsonl")), key=lambda r: hashlib.md5(r["text"].encode()).hexdigest())   # a fixed order, so the same 300 stay out every time
        fresh = [r for r in wild if turn[r["text"]] == 1][:200] + [r for r in wild if turn[r["text"]] == 2][:100]; out = {r["text"] for r in fresh}
        (D / "fresh.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in fresh)); human += [r for r in wild if r["text"] not in out]
    if (G / "human_wild2_hard.jsonl").exists(): human += [json.loads(l) for l in open(G / "human_wild2_hard.jsonl")]
    if (G / "human_replies.jsonl").exists(): human += [{k: r[k] for k in ("text", "category", "kind", "action", "topic")} for r in map(json.loads, open(G / "human_replies.jsonl"))]
    train += [dict(r, source="human", from_topic=None, heldout=False) for r in human]; easy = agreed(); train += easy; print("easy messages both agree on:", len(easy))
    banned = {norm(l.split("\t")[0]) for l in open(D / "first_look.tsv")} | {norm(r["text"]) for r in held}     # test text never enters training
    reserved = Path("v2/label/reserved.jsonl")
    if reserved.exists(): banned |= {norm(json.loads(l)["text"]) for l in open(reserved)}
    for f in ("v2/check100/queries.jsonl", "v2/exam_followup/gold.jsonl", "v2/test3/queries.jsonl", *(f for f in (D / "fresh.jsonl", G / "sealed2_pool.jsonl") if f.exists())): banned |= {norm(json.loads(l)["text"]) for l in open(f)}
    train = [r for r in train if norm(r["text"]) not in banned]; train = [improve(r, second) for r in train]; rng.shuffle(train)
    seen, kept = collections.Counter(), []
    for r in sorted(train, key=lambda r: (r["source"] == "clinc", not (r["source"] in ("extra", "vague", "gaps") or r["kind"] in ("greeting", "follow_up", "unclear") or hinglish(r["text"])))):   # rare kinds, new and Hinglish rows first, CLINC fills what is left
        if r["source"] in ("human", "agreed"): kept.append(r)
        elif seen[r["category"]] < CAP * (2 if r["category"] == "general" else 1): seen[r["category"]] += 1; kept.append(r)
    rng.shuffle(kept); jobs = sorted({r["from_topic"] for r in kept if r["source"] == "gaps"}); aside = set(rng.sample(jobs, len(jobs) // 10))    # messages written together stay together
    gaps, rest = [r for r in kept if r["source"] == "gaps"], [r for r in kept if r["source"] != "gaps"]; n = len(rest) // 10
    dev, tr = rest[:n] + [r for r in gaps if r["from_topic"] in aside], rest[n:] + [r for r in gaps if r["from_topic"] not in aside]
    for name, rs in (("train", tr), ("dev", dev), ("heldout", held)):
        (D / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rs)); print(name, len(rs), dict(collections.Counter(r["source"] for r in rs)))
    print("kinds:", dict(collections.Counter(r["kind"] for r in tr)), "\nactions:", dict(collections.Counter(r["action"] for r in tr)))
    c = collections.Counter(r["category"] for r in kept); print(f"Hinglish: {sum(hinglish(r['text']) for r in kept) / len(kept):.0%} of rows"); print("per category:", dict(sorted(c.items(), key=lambda x: x[1])))

if __name__ == "__main__": main()
