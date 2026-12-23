"""Stage 5: clean raw teacher output. Each rule logs before/after counts to work/clean/<tag>/report.json.
  python -m firstword.clean --gen-tag full1
Rules, in order:
  1 normalise     whitespace, curly quotes -> straight, strip list bullets / numbering / wrapping quotes
  2 bad shape     non-Latin letters, [placeholders]/{x}/<x>, no real word, email-body shaped, snake_case leak, >60 words
  3 val/test leak CLINC val/test query with char-3-gram Jaccard >= 0.80 (rule 3 of the leakage rules)
  4 conflicts     same normalised text under two different labels (intents) -> drop ALL copies
  5 exact dedup   same normalised text within an intent -> keep first
  6 near-dup      3-gram Jaccard >= 0.85 inside an intent -> keep first
  7 cap           per-intent cap (default 50), styles balanced round-robin, then top up short rows so each group has >=10% rows of <=3 words
  8 disagreement  5-fold out-of-fold TF-IDF(word 1-2 + char 3-5)+LR on GROUP labels; drop p(other group) >= 0.7. Dropped rows -> work/review.md"""
import argparse, collections, glob, json, re, unicodedata, warnings
warnings.filterwarnings("ignore", category=FutureWarning)  # sklearn: 'C' -> 'alpha' rename noise
from pathlib import Path
import numpy as np
from firstword.common import SEED, seed_all
from firstword.openers import INTENT_TO_GROUP, GROUPS, GROUP_INDEX
from firstword.text import norm, ngrams3, jaccard

def load_clinc(split): return [json.loads(l) for l in open(f"data/clinc/{split}.jsonl")]

def normalise(t):
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("\u00a0", " ")
    t = re.sub(r"^\s*(?:[-*•]+|\d+[.)])\s+", "", t)           # bullets / numbering
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > 1 and t[0] in "\"'" and t[-1] == t[0]: t = t[1:-1].strip()
    return t

PLACEHOLDER = re.compile(r"\[[^\]]*\]|\{[^}]*\}|<[^>]+>|\bx{3,}\b", re.I)
EMAIL = re.compile(r"(^|\s)(subject:|dear [a-z]+|best regards|kind regards|sincerely|yours faithfully|hi team)\b", re.I)
SNAKE = re.compile(r"\b[a-z]+_[a-z_]+\b")

def bad_reason(t):
    if not t: return "empty"
    if any(unicodedata.category(c).startswith("L") and not unicodedata.name(c, "").startswith("LATIN") for c in t): return "non-latin"
    if PLACEHOLDER.search(t): return "placeholder"
    if not re.search(r"[A-Za-z]{2,}|\b[aA]\b|\bI\b|\b\d+\b", t) or not re.search(r"[A-Za-z0-9]", t): return "no-word"
    if EMAIL.search(t) or t.count("\n") >= 2: return "email-shaped"
    if SNAKE.search(t): return "intent-name-leak"
    if len(t.split()) > 60: return "too-long"
    return None

def key(t): return re.sub(r"[^\w\s]", "", norm(t)).strip()
def wc(t): return len(t.split())

def tfidf_lr():
    from sklearn.pipeline import make_pipeline, make_union
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    return make_pipeline(make_union(TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, lowercase=True),
                                    TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)),
                         LogisticRegression(C=10, max_iter=2000))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gen-tag", required=True)
    ap.add_argument("--cap", type=int, default=50)
    ap.add_argument("--p-disagree", type=float, default=0.7)
    a = ap.parse_args()
    seed_all()
    tags = a.gen_tag.split(","); name = "+".join(tags)       # e.g. full1,full2 -> work/clean/full1+full2
    out = Path("work/clean") / name; out.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(l) for t in tags for f in sorted(glob.glob(f"work/gen/{t}/jobs/*.jsonl")) for l in open(f)]
    for r in rows: r["group"] = INTENT_TO_GROUP[r["intent"]]; r["raw"] = r["text"]
    log = []
    def step(name, before, after, extra=None):
        log.append(dict(rule=name, before=before, after=after, dropped=before - after, **(extra or {})))
        print(f"{name:34s} {before:6d} -> {after:6d}  (dropped {before-after})" + (f"  {extra}" if extra else ""))
    step("0 raw rows", len(rows), len(rows))

    # 1 normalise
    changed = 0
    for r in rows:
        n = normalise(r["text"]); changed += n != r["text"]; r["text"] = n
    step("1 normalise (rows changed)", len(rows), len(rows), dict(rows_changed=changed))

    # 2 bad shape
    reasons = collections.Counter(); keep = []
    for r in rows:
        b = bad_reason(r["text"])
        if b: reasons[b] += 1
        else: keep.append(r)
    step("2 bad shape", len(rows), len(keep), dict(by_reason=dict(reasons))); rows = keep

    # 3 leak vs CLINC val/test
    ref = [ngrams3(q["text"]) for q in load_clinc("val") + load_clinc("test")]
    keep = []; leaked = []
    for r in rows:
        g = ngrams3(r["text"]); m = max(jaccard(g, x) for x in ref)
        (leaked if m >= 0.80 else keep).append(r)
    step("3 near-copy of CLINC val/test (>=.80)", len(rows), len(keep)); rows = keep
    (out / "dropped_leak.jsonl").write_text("".join(json.dumps(dict(intent=r["intent"], text=r["text"])) + "\n" for r in leaked))

    # 4 same text under two labels -> drop all
    labs = collections.defaultdict(set)
    for r in rows: labs[key(r["text"])].add(r["intent"])
    conflict = {k for k, v in labs.items() if len(v) > 1}
    cross_group = sum(1 for k in conflict if len({INTENT_TO_GROUP[i] for i in labs[k]}) > 1)
    keep = [r for r in rows if key(r["text"]) not in conflict]
    step("4 text under >1 intent (drop all)", len(rows), len(keep), dict(conflicting_texts=len(conflict), of_which_across_groups=cross_group)); rows = keep

    # 5 exact dedup
    seen = set(); keep = []
    for r in rows:
        k = (r["intent"], key(r["text"]))
        if k not in seen: seen.add(k); keep.append(r)
    step("5 exact dedup", len(rows), len(keep)); rows = keep

    # 6 near-dup within intent
    by_int = collections.defaultdict(list)
    for r in rows: by_int[r["intent"]].append(r)
    keep = []
    for it, rs in by_int.items():
        kept = []
        for r in rs:
            g = ngrams3(r["text"])
            if all(jaccard(g, k[1]) < 0.85 for k in kept): kept.append((r, g))
        keep += [k[0] for k in kept]
    step("6 near-dup in intent (>=.85)", len(rows), len(keep)); rows = keep

    # 7 cap with style mix; then short-row top-up per group
    by_int = collections.defaultdict(list)
    for r in rows: by_int[r["intent"]].append(r)
    keep = []; pool = {}
    for it, rs in by_int.items():
        bs = collections.defaultdict(list)
        for r in rs: bs[r["style"]].append(r)
        chosen = []
        while len(chosen) < min(a.cap, len(rs)):
            for s in list(bs):
                if bs[s] and len(chosen) < a.cap: chosen.append(bs[s].pop(0))
            if not any(bs.values()): break
        keep += chosen; pool[it] = [r for v in bs.values() for r in v]
    added = 0
    for g in GROUPS:
        gi = [r for r in keep if r["group"] == g]
        if not gi: continue
        need = int(np.ceil(0.10 * len(gi))) - sum(wc(r["text"]) <= 3 for r in gi)
        cand = [r for it, rs in pool.items() if INTENT_TO_GROUP[it] == g for r in rs if wc(r["text"]) <= 3]
        for r in cand[:max(need, 0)]: keep.append(r); added += 1
    step(f"7 cap {a.cap}/intent + short top-up", len(rows), len(keep), dict(short_rows_added=added)); rows = keep

    # 8 disagreement filter (5-fold OOF on group labels)
    from sklearn.model_selection import StratifiedKFold, cross_val_predict
    X = [r["text"] for r in rows]; y = np.array([GROUP_INDEX[r["group"]] for r in rows])
    minc = min(collections.Counter(y).values()); nf = 5 if minc >= 5 else max(2, minc)
    P = cross_val_predict(tfidf_lr(), X, y, cv=StratifiedKFold(nf, shuffle=True, random_state=SEED), method="predict_proba")
    classes = np.unique(y)
    pred = classes[P.argmax(1)]; pmax = P.max(1)
    bad = (pred != y) & (pmax >= a.p_disagree)
    keep = [r for r, b in zip(rows, bad) if not b]
    step("8 TF-IDF+LR disagreement (p>=%.1f)" % a.p_disagree, len(rows), len(keep)); 
    with open(f"work/review_{name}.md", "w") as f:
        f.write(f"# Rows dropped by the disagreement filter (tag {name})\n\n"
                "Each row: baseline (out-of-fold TF-IDF+LR, group level) is >=%.0f%% sure the group is different from the label.\n"
                "Read these: some are real teacher mistakes, some are legitimate ambiguity (the filter is not an oracle).\n\n" % (a.p_disagree * 100))
        for it in sorted({r["intent"] for r, b in zip(rows, bad) if b}):
            f.write(f"## {it}  (group: {INTENT_TO_GROUP[it]})\n")
            for r, b, pr, pm in zip(rows, bad, pred, pmax):
                if b and r["intent"] == it:
                    f.write(f"- p={pm:.2f} -> `{GROUPS[pr]}` | [{r['style']}/{r['job_type']}] {r['text']}\n")
            f.write("\n")
    rows = keep

    # near-miss mislabel rate, measured with a classifier trained on REAL CLINC train (not on teacher data)
    tr = [q for q in load_clinc("train") if q["intent"] in set(r["intent"] for r in rows)]
    clf = tfidf_lr().fit([q["text"] for q in tr], [q["intent"] for q in tr])
    nm = [r for r in rows if r["job_type"] == "near_miss"]; nr = [r for r in rows if r["job_type"] == "normal"]
    def lookalike_rate(rs):
        p = clf.predict([r["text"] for r in rs]); return float(np.mean([pp == r["look_alike"] for pp, r in zip(p, rs)])) if rs else None
    def wrong_rate(rs):
        p = clf.predict([r["text"] for r in rs]); return float(np.mean([pp != r["intent"] for pp, r in zip(p, rs)])) if rs else None
    nm_stats = dict(near_miss_rows=len(nm), near_miss_pred_as_lookalike=lookalike_rate(nm),
                    near_miss_pred_not_target=wrong_rate(nm), normal_rows_pred_not_target=wrong_rate(nr))
    print("near-miss check (CLINC-train classifier):", nm_stats)

    (out / "clean.jsonl").write_text("".join(json.dumps({k: v for k, v in r.items() if k != "raw"}, ensure_ascii=False) + "\n" for r in rows))
    final = dict(rows=len(rows), per_group=collections.Counter(r["group"] for r in rows),
                 per_style=collections.Counter(r["style"] for r in rows),
                 short_share=float(np.mean([wc(r["text"]) <= 3 for r in rows])),
                 per_intent_min=min(collections.Counter(r["intent"] for r in rows).values()))
    (out / "report.json").write_text(json.dumps(dict(steps=log, near_miss=nm_stats, final=final), indent=1, default=dict))
    print(json.dumps(final, default=dict)[:900])

if __name__ == "__main__":
    main()
