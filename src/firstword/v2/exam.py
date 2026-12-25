"""Score the saved model on the 400 human-written test messages. Prints totals only: never tune on this set.
python -m firstword.v2.exam"""
import json
from firstword.v2.decode import load, predict
from firstword.v2.train import token_f1

def main():
    H = [json.loads(l) for l in open("v2/label/gold_test.jsonl")]; m, tok = load(); P = predict(m, tok, [r["text"] for r in H]); R = list(zip(H, P)); T = [(r, p) for r, p in R if r["kind"] == "topic"]
    show = lambda name, ok, n: print(f"{name:10s} {ok}/{n} = {ok / n:.1%}")
    show("category", sum(p["category"] in r["categories"] for r, p in R), len(R)); show("topic", sum(token_f1(r["topic_copied"], p["topic"]) >= .6 for r, p in T), len(T))
    for k in ("kind", "action"):
        if k in P[0]: show(k, sum(p[k] == r[k] for r, p in R), len(R))
    by = {}
    for r, p in R: by.setdefault(r["source"], []).append(p["category"] in r["categories"])
    print("category by source:", {k: f"{sum(v)}/{len(v)}" for k, v in by.items()})

if __name__ == "__main__": main()
