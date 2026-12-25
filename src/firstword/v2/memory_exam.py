"""Does the running memory help? Real two-message conversations, with and without it. PYTHONPATH=src python -m firstword.v2.memory_exam MODEL_DIR... [--show]"""
import json, sys
from firstword.v2.decode import load, predict
from firstword.v2.memory import Memory
from firstword.v2.train import token_f1

def main():
    R = [json.loads(l) for l in open("work/v2/pairs_key.jsonl")]; show = "--show" in sys.argv
    for d in [a for a in sys.argv[1:] if a != "--show"]:
        m, tok = load(d); A, B = predict(m, tok, [r["before"] for r in R]), predict(m, tok, [r["text"] for r in R]); C = []
        for a, b in zip(A, B): mem = Memory(); mem.apply(a, 0); C.append(mem.apply(b, 20))
        print(d); groups = {"need the message before": [i for i, r in enumerate(R) if r["needs_previous"]], "stand on their own": [i for i, r in enumerate(R) if not r["needs_previous"]]}
        for n, I in groups.items():
            S = [i for i in I if R[i]["subject"]]; cat = lambda P: sum(P[i]["category"] == R[i]["category"] for i in I); sub = lambda P, k: sum(token_f1(P[i][k] or "", R[i]["subject"]) >= .6 for i in S)
            print(f"  {n} ({len(I)}): memory used on {sum(C[i]['from_memory'] for i in I)} | category {cat(B)} -> {cat(C)} | subject {sub(B, 'topic')} -> {sub(C, 'about')} of {len(S)}")
        if show:
            for r, a, b, c in zip(R, A, B, C):
                if r["needs_previous"] and (c["category"] != r["category"]): print("   ", r["before"][:60], "||", r["text"][:60], "| key", r["category"], "| first", a["category"], a["confidence"], "| second", b["category"], b["confidence"], b["kind"], "->", c["category"])
if __name__ == "__main__": main()
