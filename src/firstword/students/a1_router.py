"""A1: frozen all-MiniLM-L6-v2 embeddings, no training. Route by similarity to per-group example sentences:
 centroid = softmax over cosine to group mean vectors (temperature tuned on val); knn = similarity-weighted vote of top-k.
python -m firstword.students.a1_router"""
import time
from firstword.common import seed_all, pick_device
from firstword.students.common import *

MODEL = "sentence-transformers/all-MiniLM-L6-v2"

def softmax(z, tau):
    z = z / tau; z = z - z.max(1, keepdims=True); e = np.exp(z); return e / e.sum(1, keepdims=True)

def main():
    from sentence_transformers import SentenceTransformer
    a = parse_args(__doc__); seed_all()
    enc = SentenceTransformer(MODEL, device=pick_device())
    X, y, _ = eval_set(a.split)
    EX = enc.encode(X, batch_size=128, normalize_embeddings=True, show_progress_bar=False)
    for arm in a.arms.split(","):
        t, yt = arm_data(arm)
        ET = enc.encode(t, batch_size=128, normalize_embeddings=True, show_progress_bar=False)
        C = np.stack([ET[yt == g].mean(0) for g in range(len(GROUPS))]); C /= np.linalg.norm(C, axis=1, keepdims=True)
        S = EX @ C.T
        Pc = softmax(S, 0.05)
        save_preds(a.split, "a1_centroid", arm, Pc)
        # kNN: top-k neighbours vote, weighted by exp(sim/tau)
        k = 15; sim = EX @ ET.T; idx = np.argpartition(-sim, k, axis=1)[:, :k]
        Pk = np.zeros((len(X), len(GROUPS)), dtype=np.float64)
        for i in range(len(X)):
            w = np.exp(sim[i, idx[i]] / 0.05); np.add.at(Pk[i], yt[idx[i]], w)
        Pk /= Pk.sum(1, keepdims=True)
        save_preds(a.split, "a1_knn", arm, Pk)
        print(f"a1 {arm:7s} train_n={len(t):6d}  centroid acc={(Pc.argmax(1)==y).mean():.3f}  knn acc={(Pk.argmax(1)==y).mean():.3f}")

if __name__ == "__main__": main()
