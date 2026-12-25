"""The sealed real messages (v2/data/fresh.jsonl): never trained on, never used to choose. Totals only. python -m firstword.v2.fresh_exam MODEL_DIR..."""
import json, sys
from math import comb
from firstword.v2.decode import load, predict
from firstword.v2.train import read, token_f1

def main():
    R = read("fresh"); T = [i for i, r in enumerate(R) if r["topic"]]; first = None; print(len(R), "messages,", len(T), "with a topic,", sum(r["kind"] == "follow_up" for r in R), "follow-ups")
    for d in sys.argv[1:]:
        m, tok = load(d); P = predict(m, tok, [r["text"] for r in R]); ok = {k: [r[k] == p[k] for r, p in zip(R, P)] for k in ("category", "kind", "action")}; ok["topic"] = [token_f1(R[i]["topic"], P[i]["topic"]) >= .6 for i in T]
        F = [i for i, r in enumerate(R) if r["kind"] == "follow_up"]; print(d, {k: f"{sum(v)}/{len(v)} = {sum(v) / len(v):.1%}" for k, v in ok.items()}, "follow-ups found", sum(P[i]["kind"] == "follow_up" for i in F), "false", sum(p["kind"] == "follow_up" for i, p in enumerate(P) if i not in F))
        if first:
            for k in ok: a, b = sum(x and not y for x, y in zip(first[k], ok[k])), sum(y and not x for x, y in zip(first[k], ok[k])); n = a + b; print(f"   {k}: gained {b}, lost {a}, chance of luck {min(1, 2 * sum(comb(n, i) for i in range(min(a, b) + 1)) / 2 ** n) if n else 1:.4f}")
        first = first or ok
if __name__ == "__main__": main()
