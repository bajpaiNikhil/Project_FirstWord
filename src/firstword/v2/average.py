"""Average the weights of models trained from the same start. Same size and speed as one model. python -m firstword.v2.average OUT MODEL_DIR MODEL_DIR..."""
import shutil, sys
from pathlib import Path
import torch

def average(out, dirs):
    W = [torch.load(Path(d) / "model.pt", map_location="cpu", weights_only=True) for d in dirs]; out = Path(out); shutil.copytree(dirs[0], out, dirs_exist_ok=True)
    torch.save({k: sum(w[k] for w in W) / len(W) if v.is_floating_point() else v for k, v in W[0].items()}, out / "model.pt")
if __name__ == "__main__": average(sys.argv[1], sys.argv[2:])
