"""Longer real chats (3 to 6 messages). Which earlier message should the model look back at?
  last      the one just before (a greeting does not count)
  subject   the one that set the remembered subject
  both      the one just before, then the one that set the subject
python -m firstword.v2.long_exam practice|sealed MODEL[:POLICY]...      the first one is what the others are compared with"""
import json, sys
from firstword.v2 import pair as P
from firstword.v2.memory import Memory
from firstword.v2.pair_exam import luck
from firstword.v2.train import token_f1

def play(m, tok, texts, policy):
    M, source = Memory(), None
    for i, t in enumerate(texts):
        last = M.previous; back = last if policy == "last" or not source or not last or source == last else source if policy == "subject" else f"{last} {source}"
        alone, a, looked = P.look(m, tok, t, back); r = {**M.apply(a, i * 20, t, looked), "looked": looked}
        if a["kind"] == "topic": source = t
        if M.previous is None: source = None
    return r

def main():
    R = [json.loads(l) for l in open(f"work/v2/long_{sys.argv[1]}.jsonl")]; F = [r["kind"] == "follow_up" for r in R]; S = [i for i, r in enumerate(R) if r["subject"]]; base = None; print(len(R), "chats,", sum(F), "end in a follow-up")
    for x in sys.argv[2:]:
        d, _, policy = x.partition(":"); policy = policy or "last"; m, tok = P.load(d); Q = [play(m, tok, r["history"] + [r["text"]], policy) for r in R]; said = [q["kind"] == "follow_up" for q in Q]
        now = dict(found=[s for f, s in zip(F, said) if f], alone=[not s for f, s in zip(F, said) if not f], category=[q["category"] == r["chat_category"] for q, r in zip(Q, R)], subject=[token_f1(Q[i]["about"] or "", R[i]["subject"]) >= .6 for i in S], kind=[q["kind"] == r["kind"] for q, r in zip(Q, R)])
        print(f"{d.split('/')[-1]:14s} {policy:8s} follow-ups {sum(now['found'])}/{len(now['found'])}, false {len(now['alone']) - sum(now['alone'])}, chat category {sum(now['category'])}, subject {sum(now['subject'])}/{len(S)}, looked back {sum(q['looked'] for q in Q)}" + ("" if not base else "   | " + "; ".join(f"{k} {luck(base[k], v)}" for k, v in now.items() if k != "kind"))); base = base or now
if __name__ == "__main__": main()
