"""Three ways to handle a message in a chat, on real pairs.
  rules    today: the model reads one message, the memory rules do the rest
  always   the two-message model always sees the previous message
  gated    it reads the message alone first, and looks back only when it is not sure the message stands on its own
python -m firstword.v2.pair_exam practice|sealed CURRENT PAIR... [--gate 0.9]"""
import argparse, json
from math import comb
from firstword.v2 import decode as D, pair as P
from firstword.v2.memory import Memory

L = lambda f: [json.loads(l) for l in open(f)]
def luck(a, b):
    lost, won = sum(x and not y for x, y in zip(a, b)), sum(y and not x for x, y in zip(a, b)); n = lost + won
    return f"+{won} -{lost}, luck {min(1, 2 * sum(comb(n, i) for i in range(min(lost, won) + 1)) / 2 ** n) if n else 1:.4f}"

def in_chat(first, second):
    """The category after the memory rules. The two-message model has already seen the chat, so its own category counts when it is sure enough."""
    out = []
    for a, b in zip(first, second): m = Memory(); m.apply(a, 0); out.append(m.apply(b, 20)["category"])
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("set"); ap.add_argument("current"); ap.add_argument("pair", nargs="+"); ap.add_argument("--gate", type=float, nargs="+", default=[.9]); ap.add_argument("--cutoff", type=float, default=D.FOLLOW_UP_CUTOFF, help="how sure the second run must be to call a follow-up"); a = ap.parse_args()
    if a.set == "sealed": S = {"sealed": [dict(r, chat=r["chat_category"]) for r in L("work/v2/sealed3.jsonl")]}
    else: S = {"replies": [dict(r, before=r["prev"], chat=r["category"]) for r in P.pairs("dev")], "wildchat": [dict(r, chat=r["category"]) for r in L("work/v2/pairs_key.jsonl") + L("work/v2/rule_key.jsonl")]}
    cur, tok = D.load(a.current)
    for n, R in S.items():
        T, B = [r["text"] for r in R], [r["before"] for r in R]; F = [r["kind"] == "follow_up" for r in R]; print(f"\n{n}: {len(R)} messages, {sum(F)} follow-ups"); base = None
        def show(name, Q, cat, looked):
            nonlocal base
            said = [q["kind"] == "follow_up" for q in Q]; found = [s for f, s in zip(F, said) if f]; alone = [not s for f, s in zip(F, said) if not f]; right = [c == r["chat"] for c, r in zip(cat, R)]
            print(f"  {name:26s} follow-ups {sum(found)}/{len(found)}, false {len(alone) - sum(alone)}, chat category {sum(right)}/{len(right)}, looked back {looked:.0%}" + (f"\n{'':29s}found {luck(base[0], found)} | alone {luck(base[1], alone)} | category {luck(base[2], right)}" if base else "")); base = base or (found, alone, right)
        A = D.predict(cur, tok, B); C = D.predict(cur, tok, T); show("rules, today's model", C, in_chat(A, C), 0)
        for d in a.pair:
            m, t = P.load(d); X = P.predict(m, t, B); one = P.predict(m, t, T); keep = D.FOLLOW_UP_CUTOFF; D.FOLLOW_UP_CUTOFF = a.cutoff; two = P.predict(m, t, T, B); D.FOLLOW_UP_CUTOFF = keep; direct = lambda Q, seen: [q["category"] if s and q["confidence"] >= D.CATEGORY_CUTOFF else c for q, c, s in zip(Q, in_chat(X, Q), seen)]; k = d.split("/")[-1]
            a.set == "sealed" or show(k + " alone + rules", one, in_chat(X, one), 0); a.set == "sealed" or show(k + " always", two, direct(two, [1] * len(R)), 1)
            for g in a.gate: need = [max(q["kind_p"]["topic"], q["kind_p"]["greeting"]) < g for q in one]; Q = [w if x else o for o, w, x in zip(one, two, need)]; show(f"{k} gated {g}", Q, direct(Q, need), sum(need) / len(need))
if __name__ == "__main__": main()
