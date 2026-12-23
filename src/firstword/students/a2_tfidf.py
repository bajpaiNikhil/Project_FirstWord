"""A2: TF-IDF (word 1-2 + char 3-5) + logistic regression. python -m firstword.students.a2_tfidf"""
import time, warnings, pickle
from pathlib import Path
warnings.filterwarnings("ignore")
from firstword.common import seed_all
from firstword.clean import tfidf_lr
from firstword.students.common import *

def main():
    a = parse_args(__doc__); seed_all()
    X, y, _ = eval_set(a.split)
    for arm in a.arms.split(","):
        t, yt = arm_data(arm)
        t0 = time.time(); m = tfidf_lr().fit(t, yt)
        P = np.zeros((len(X), len(GROUPS)), dtype=np.float32); P[:, m.classes_] = m.predict_proba(X)
        save_preds(a.split, "a2_tfidf", arm, P)
        Path("work/models").mkdir(parents=True, exist_ok=True)
        pickle.dump(m, open(f"work/models/a2_tfidf__{arm}.pkl", "wb"))
        print(f"a2_tfidf {arm:7s} train_n={len(t):6d} fit={time.time()-t0:.1f}s  val_acc={(P.argmax(1)==y).mean():.3f}")

if __name__ == "__main__": main()
