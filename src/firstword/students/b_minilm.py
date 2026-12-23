"""B: full fine-tune of all-MiniLM-L6-v2 with a linear head on mean-pooled output. Max 64 tokens, best epoch by val macro-F1.
Uses AutoTokenizer (NOT BertTokenizerFast(vocab_file=...), which silently ignores the file in transformers 5);
vocab.txt is copied next to the saved model.   python -m firstword.students.b_minilm"""
import copy, shutil, time
from pathlib import Path
import torch, torch.nn as nn
from transformers import AutoModel, AutoTokenizer
from sklearn.metrics import f1_score
from firstword.common import seed_all, pick_device
from firstword.students.common import *

BASE = "sentence-transformers/all-MiniLM-L6-v2"
MAXLEN, BS, LR, EPOCHS = 64, 32, 5e-5, 12   # v1 always picked epoch 6 of 6, so v2 allows 12

class Clf(nn.Module):
    def __init__(self, n):
        super().__init__(); self.enc = AutoModel.from_pretrained(BASE); self.drop = nn.Dropout(0.1)
        self.head = nn.Linear(self.enc.config.hidden_size, n)
    def forward(self, ids, mask):
        h = self.enc(input_ids=ids, attention_mask=mask).last_hidden_state
        m = mask.unsqueeze(-1).float(); pooled = (h * m).sum(1) / m.sum(1).clamp(min=1)
        return self.head(self.drop(pooled))

def batches(tok, texts, bs, dev):
    for i in range(0, len(texts), bs):
        e = tok(texts[i:i + bs], padding=True, truncation=True, max_length=MAXLEN, return_tensors="pt")
        yield e["input_ids"].to(dev), e["attention_mask"].to(dev)

@torch.no_grad()
def predict(model, tok, texts, dev):
    model.eval(); out = []
    for ids, mask in batches(tok, texts, 128, dev): out.append(torch.softmax(model(ids, mask), -1).cpu())
    return torch.cat(out).numpy()

def main():
    a = parse_args(__doc__); dev = pick_device()
    tok = AutoTokenizer.from_pretrained(BASE)
    X, y, _ = eval_set(a.split)
    for arm in a.arms.split(","):
        seed_all(); t0 = time.time()
        t, yt = arm_data(arm); order = np.random.RandomState(13).permutation(len(t)); t = [t[i] for i in order]; yt = yt[order]
        model = Clf(len(GROUPS)).to(dev); opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=0.01)
        steps = EPOCHS * ((len(t) + BS - 1) // BS)
        sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=LR, total_steps=steps, pct_start=0.1, anneal_strategy="linear")
        best = (-1, None, None); lossf = nn.CrossEntropyLoss(label_smoothing=0.05)
        for ep in range(EPOCHS):
            model.train(); perm = np.random.RandomState(13 + ep).permutation(len(t))
            tt = [t[i] for i in perm]; yy = torch.tensor(yt[perm]).to(dev); tl = 0
            for bi, (ids, mask) in enumerate(batches(tok, tt, BS, dev)):
                loss = lossf(model(ids, mask), yy[bi * BS:(bi + 1) * BS]); opt.zero_grad(); loss.backward()
                nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step(); sched.step(); tl += loss.item()
            P = predict(model, tok, X, dev); f1 = f1_score(y, P.argmax(1), average="macro")
            print(f"  b_minilm {arm} epoch {ep+1}/{EPOCHS} loss={tl/(bi+1):.3f} val_acc={(P.argmax(1)==y).mean():.3f} val_macroF1={f1:.3f}", flush=True)
            if f1 > best[0]: best = (f1, ep + 1, copy.deepcopy({k: v.cpu() for k, v in model.state_dict().items()}), P)
        save_preds(a.split, "b_minilm", arm, best[3], dict(best_epoch=best[1]))
        d = Path("work/models") / f"b_minilm__{arm}"; d.mkdir(parents=True, exist_ok=True)
        torch.save(best[2], d / "model.pt"); tok.save_pretrained(d)
        from huggingface_hub import hf_hub_download
        shutil.copy(hf_hub_download(BASE, "vocab.txt"), d / "vocab.txt")   # explicit, per the brief
        model.enc.config.save_pretrained(d)
        print(f"b_minilm {arm:7s} train_n={len(t)} best_epoch={best[1]} val_macroF1={best[0]:.3f} time={time.time()-t0:.0f}s")

if __name__ == "__main__": main()
