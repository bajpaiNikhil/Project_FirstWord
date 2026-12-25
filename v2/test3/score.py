"""Score the three models with the person's final check. python v2/test3/score.py"""
import collections, json
from pathlib import Path
D = Path("v2/test3"); L = lambda f: [json.loads(l) for l in open(D / f)]; F = ("category", "kind", "action", "topic"); M = ("v2", "opus", "helium")
def f1(a, b):
    a, b = a.lower().split(), b.lower().split(); c = sum((collections.Counter(a) & collections.Counter(b)).values()); return 2 * c / (len(a) + len(b)) if a and b else float(a == b)
Q, A, K = L("queries.jsonl"), json.loads((D / "answers.json").read_text()), {(r["id"], r["field"]): r for r in L("final_check.jsonl")}
blank = [k for k, r in K.items() if not r["right"] and not r["own"]]; print("answered", len(K) - len(blank), "of", len(K), "blank:", blank)
print("ticked more than one:", sum(len(r["right"]) > 1 for r in K.values()), "own answer:", [(k, r["own"]) for k, r in K.items() if r["own"]])
def ok(m, i, f):
    r = K.get((i, f)); x = A[i][m][f] or ""
    return True if not r else x in r["right"] or bool(r["own"]) and (f1(x, r["own"]) >= .6 if f == "topic" else x == r["own"])
G = {q["id"]: q["group"] for q in Q}; S = {(m, i, f): ok(m, i, f) for m in M for i in A for f in F}
for m in M: print(f"{m:7s}", {f: sum(S[m, i, f] for i in A) for f in F}, "all four:", sum(all(S[m, i, f] for f in F) for i in A), "| category+kind+topic:", sum(all(S[m, i, f] for f in ("category", "kind", "topic")) for i in A))
for g in dict.fromkeys(G.values()): I = [i for i in A if G[i] == g]; print(f"{g:10s} {len(I):3d}", {m: {**{f: sum(S[m, i, f] for i in I) for f in F}, "all": sum(all(S[m, i, f] for f in F) for i in I)} for m in M})
if __name__ == "__main__":
    text = {q["id"]: q["text"] for q in Q}; print()
    for i in A:
        w = [f for f in F if not S["v2", i, f]]
        if w: print(i, G[i], "|", text[i][:90], "|", "; ".join(f"{f}: {A[i]['v2'][f] or '(none)'} -> {' / '.join(x or '(none)' for x in K[i, f]['right']) or K[i, f]['own']}" for f in w), "| conf", A[i]["v2"]["confidence"] if "category" in w else "")
