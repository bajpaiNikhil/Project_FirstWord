"""The second sealed test: 500 real replies from inside conversations. Opened once, for the old model and the chosen one. python -m firstword.v2.sealed_exam OLD NEW"""
import json, sys
from math import comb
from firstword.v2 import decode
from firstword.v2.decode import load, predict
from firstword.v2.memory import Memory
from firstword.v2.train import token_f1

def luck(a, b):
    lost, won = sum(x and not y for x, y in zip(a, b)), sum(y and not x for x, y in zip(a, b)); n = lost + won
    return f"gained {won}, lost {lost}, chance of luck {min(1, 2 * sum(comb(n, i) for i in range(min(lost, won) + 1)) / 2 ** n) if n else 1:.4f}"

def main():
    R = [json.loads(l) for l in open("work/v2/sealed2.jsonl")]; F = [r["kind"] == "follow_up" for r in R]; T = [i for i, r in enumerate(R) if r["topic"]]; first = None; print(len(R), "messages,", sum(F), "follow-ups,", len(T), "with a topic")
    for d, cutoff in zip(sys.argv[1:], (0, decode.FOLLOW_UP_CUTOFF)):      # the old model keeps the rule it was used with
        decode.FOLLOW_UP_CUTOFF = cutoff; m, tok = load(d); P = predict(m, tok, [r["text"] for r in R]); B = predict(m, tok, [r["before"] for r in R]); C = []
        for b, p in zip(B, P): mem = Memory(); mem.apply(b, 0); C.append(mem.apply(p, 20))
        said = [p["kind"] == "follow_up" for p in P]; hit = sum(a and b for a, b in zip(F, said)); ok = {k: [r[k] == p[k] for r, p in zip(R, P)] for k in ("category", "kind", "action")}; ok["topic"] = [token_f1(R[i]["topic"], P[i]["topic"]) >= .6 for i in T]
        ok["follow-ups found"] = [s for f, s in zip(F, said) if f]; ok["others left alone"] = [not s for f, s in zip(F, said) if not f]
        ok["category in the chat, no memory"] = [r["chat_category"] == p["category"] for r, p in zip(R, P)]; ok["category in the chat, with memory"] = [r["chat_category"] == c["category"] for r, c in zip(R, C)]
        print(f"\n{d}\n  of the messages it calls follow-up, {hit}/{sum(said)} are")
        for k, v in ok.items(): print(f"  {k}: {sum(v)}/{len(v)} = {sum(v) / len(v):.1%}" + (f"   ({luck(first[k], v)})" if first else ""))
        first = first or ok
if __name__ == "__main__": main()
