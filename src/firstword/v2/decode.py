"""Turn the model's outputs into category, kind, action, topic and the first line. The app must follow the same rules."""
import json, re, sys
import torch
from pathlib import Path
from firstword.v2.labels import ACTIONS, CATEGORIES, GREETING_LINE, KINDS, LINES, UNCLEAR_LINE, UNSURE_LINE

MODEL_DIR, MAXLEN, MAX_PIECES = Path("work/v2/model"), 64, 12
CATEGORY_CUTOFF, SURE_CUTOFF, TOPIC_CUTOFF = 0.50, 0.80, 0.10          # topic: set on dev, 2026-12-24. The other two are still starting values
FOLLOW_UP_CUTOFF = 0.70                                                  # set on the practice sets, 2026-12-25: fewer false follow-ups
FLIP = {"my": "your", "i": "you", "me": "you", "mine": "yours", "am": "are"}

def spoken(topic):                                   # "my leave balance" -> "your leave balance"
    return " ".join(FLIP.get(w.lower(), w) for w in topic.split())

def fits(topic): return bool(topic) and len(topic.split()) <= 6 and not re.match(r"(who|what|how|why|when|where|which)\b", topic, re.I)

def fill(category, topic):                           # long or question-like topics read badly inside a line, so use the plain one
    if not fits(topic): return LINES[category][1]
    if category == "email_messages" and re.match(r"(email|e-mail|mail|letter|message|reply|text)\b", topic, re.I): return f"Drafting your {spoken(topic)}…"
    return LINES[category][0].format(t=spoken(topic))

def best_span(start, end, offsets, text):
    n, best = len(offsets), (float(start[0] * end[0]), None)
    for i in range(1, n - 1):
        for j in range(i, min(n - 1, i + MAX_PIECES)):
            s = float(start[i] * end[j])
            if s > best[0]: best = (s, (i, j))
    if best[1] is None or best[0] < TOPIC_CUTOFF: return ""
    a, b = offsets[best[1][0]][0], offsets[best[1][1]][1]
    while a > 0 and text[a - 1].isalnum(): a -= 1     # whole words only
    while b < len(text) and text[b].isalnum(): b += 1
    return text[a:b].strip()

def pick_kind(p, cutoff=None):                                    # follow_up opens the memory, so it needs more certainty. Otherwise the next best kind wins
    k = int(p.argmax()); f = KINDS.index("follow_up")
    return KINDS[k] if k != f or float(p[f]) >= (FOLLOW_UP_CUTOFF if cutoff is None else cutoff) else KINDS[max((i for i in range(len(KINDS)) if i != f), key=lambda i: float(p[i]))]

def decide(cat_p, kind_p, act_p, start_p, end_p, offsets, text, follow_up_cutoff=None):
    c, i = cat_p.max(0); kind = pick_kind(kind_p, follow_up_cutoff); category = CATEGORIES[int(i)]; sure = float(c) >= CATEGORY_CUTOFF
    topic = best_span(start_p, end_p, offsets, text) if kind in ("topic", "follow_up") else ""
    if category == "urgent" and sure: line = LINES["urgent"][0]
    elif kind == "greeting": line = "You're welcome!" if re.search(r"\b(thank|thanks|thx|shukriya|dhanyavaad)", text, re.I) else "Take care!" if re.search(r"\b(bye|goodbye|good night|see you)\b", text, re.I) else GREETING_LINE
    elif kind == "unclear": line = UNCLEAR_LINE
    elif not sure and kind == "topic" and fits(topic): line = UNSURE_LINE.format(t=spoken(topic))      # the topic is right as often when the category is unsure (169 of 218)
    elif not sure or category == "general" or (kind == "follow_up" and c < SURE_CUTOFF): line = LINES["general"][0]
    else: line = fill(category, topic)
    return dict(category=category, confidence=round(float(c), 3), kind=kind, action=ACTIONS[int(act_p.argmax())], topic=topic, line=line)

def load(d=MODEL_DIR):
    from transformers import AutoConfig, AutoModel, AutoTokenizer
    from firstword.v2.model import FirstwordV2
    m = FirstwordV2(AutoModel.from_config(AutoConfig.from_pretrained(d)), len(CATEGORIES), len(KINDS), len(ACTIONS))
    m.load_state_dict(torch.load(Path(d) / "model.pt", map_location="cpu", weights_only=True)); return m.eval(), AutoTokenizer.from_pretrained(d)

@torch.no_grad()
def predict(model, tok, texts, bs=64):
    out, dev = [], next(model.parameters()).device; model.eval()
    for b in range(0, len(texts), bs):
        T = texts[b:b + bs]; e = tok(T, padding=True, truncation=True, max_length=MAXLEN, return_tensors="pt", return_offsets_mapping=True)
        c, k, a, s, z = [x.softmax(-1).cpu() for x in model(e["input_ids"].to(dev), e["attention_mask"].to(dev))]
        for r, t in enumerate(T):
            n = int(e["attention_mask"][r].sum()); out.append(decide(c[r], k[r], a[r], s[r], z[r], e["offset_mapping"][r][:n].tolist(), t))
    return out

if __name__ == "__main__":                            # python -m firstword.v2.decode "explain me what is dynamic programming?"
    m, tok = load()
    for r in predict(m, tok, sys.argv[1:] or ["explain me what is dynamic programming?"]): print(json.dumps(r, ensure_ascii=False, indent=1))
