"""How soon can the model name a message that is still being typed?   python -m firstword.partial_study
Scores every word-by-word prefix of the 3,100 validation messages with B-real at cutoff 0.77 -> results/partial/:
  by_stage.csv  how often it is confident, and how often that confident guess differs from the full-message result
  by_rule.csv   show the category after 1, 2 or 3 matching confident guesses in a row: how often it is wrong
  examples.csv  confident guesses that later changed
Limits: the data does not record where people pause, so this says nothing about the app's 500 ms pause.
Prefixes end at whole words. The test split is not used."""
from pathlib import Path
import numpy as np, pandas as pd
from firstword.export_phone import CUTOFF
from firstword.openers import FALLBACK, GROUP_INDEX, GROUPS

OUT = Path("results/partial")
STAGES = [(0, .25), (.25, .5), (.5, .75), (.75, 1)]

def prefixes(text):
    w = text.split()
    return [" ".join(w[:i]) for i in range(1, len(w) + 1)]

def first_shown(groups, specific, run):
    """Index where a category is first shown: `run` confident guesses in a row for the same group. None if never."""
    n, prev = 0, None
    for i, (g, s) in enumerate(zip(groups, specific)):
        n = (n + 1 if g == prev else 1) if s else 0
        prev = g if s else None
        if n >= run: return i
    return None

def score(texts):
    """Each unique text once, longest first, so batches need little padding."""
    from firstword.common import pick_device
    from firstword.export_phone import load_model
    from firstword.students.b_minilm import predict
    model, tok, _ = load_model(); dev = pick_device(); u = sorted(set(texts), key=len, reverse=True)
    p = predict(model.to(dev), tok, u, dev); at = {t: i for i, t in enumerate(u)}
    return p[[at[t] for t in texts]]

def main():
    from firstword.students.common import eval_set
    X, y, _ = eval_set("val"); per = [prefixes(t) for t in X]
    P = score([p for ps in per for p in ps]); g = P.argmax(1); conf = P.max(1); s = (conf >= CUTOFF) & (g != GROUP_INDEX[FALLBACK])
    n = np.array([len(ps) for ps in per]); end = np.cumsum(n); start = end - n
    share = np.concatenate([np.arange(1, k + 1) / k for k in n]); own = np.repeat(np.arange(len(X)), n)
    last = (end - 1)[own]; full = share == 1; differs = ~(s[last] & (g == g[last]))
    stage = [dict(typed=f"{a:.0%}-{b:.0%}", prefixes=int(m.sum()), confident=s[m].mean(), confident_but_differs_from_full=differs[m & s].mean())
             for a, b in STAGES for m in [~full & (share > a) & (share <= b)]]
    rule = []
    for run in (1, 2, 3):
        hit = [(i, a + k) for i, (a, b) in enumerate(zip(start, end)) for k in [first_shown(g[a:b], s[a:b], run)] if k is not None]
        i, k = map(np.array, zip(*hit))
        rule.append(dict(rule=f"{run} in a row", shown_for=len(k), wrong=(g[k] != y[i]).mean(), before_last_word=(~full[k]).mean(), median_share_typed=np.median(share[k])))
    fs = s[end - 1]
    rule.append(dict(rule="full message", shown_for=int(fs.sum()), wrong=(g[end - 1] != y)[fs].mean(), before_last_word=0.0, median_share_typed=1.0))
    ex = np.where(~full & s & differs)[0]; flat = [p for ps in per for p in ps]
    E = pd.DataFrame(dict(typed=[flat[q] for q in ex], guess=[GROUPS[g[q]] for q in ex], confidence=conf[ex], full_message=[X[own[q]] for q in ex],
                          final=[GROUPS[g[last[q]]] if s[last[q]] else "generic" for q in ex]))
    OUT.mkdir(parents=True, exist_ok=True)
    for name, d in (("by_stage", pd.DataFrame(stage)), ("by_rule", pd.DataFrame(rule)), ("examples", E.sort_values("confidence", ascending=False))):
        d.round(4).to_csv(OUT / f"{name}.csv", index=False)
        if name != "examples": print(d.round(3).to_string(index=False), "\n")
    print(len(E), "confident guesses that later changed")

if __name__ == "__main__": main()
