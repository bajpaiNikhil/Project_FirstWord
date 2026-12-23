"""Charts from results/<split>/sweep_all.csv + summary.csv. Each PNG gets its CSV next to it.
  python -m firstword.plots            (validation)
Colour = student (first 4 validated categorical slots, fixed order), line style = data arm."""
import argparse
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

STUDENTS = [("a1_centroid", "A1 centroid router", "#257de0"), ("a1_knn", "A1 kNN router", "#f47230"),
            ("a2_tfidf", "A2 TF-IDF + LR", "#00b894"), ("b_minilm", "B fine-tuned MiniLM-L6", "#f2a600")]
ARMS = [("qwen9b_v1", "Qwen synthetic v1 (before)", "-"), ("qwen9b_v2", "Qwen synthetic v2 (improved)", (0, (6, 2, 1, 2))), ("clinc", "CLINC real train", "--"), ("mixed", "real + Qwen v2", ":")]
INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"

def style(ax, title):
    ax.set_facecolor("white"); ax.grid(color=GRID, lw=0.8); ax.set_axisbelow(True)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    for s in ("left", "bottom"): ax.spines[s].set_color("#bbbbbb")
    ax.tick_params(colors=MUTED, labelsize=9); ax.set_title(title, loc="left", fontsize=11, color=INK)
    ax.set_xlabel("coverage: in-scope messages that get a specific opener", color=MUTED, fontsize=9)
    ax.set_ylabel("bad-opener rate (wrong specific / all messages)", color=MUTED, fontsize=9)
    ax.axhline(2, color="#ec4647", lw=1, ls=(0, (1, 2))); ax.set_ylim(0, 10); ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0%}"); ax.yaxis.set_major_formatter(lambda v, _: f"{v:g}%")

def lines(ax, sw, arms):
    for sid, sname, col in STUDENTS:
        for aid, aname, ls in arms:
            d = sw[(sw.student == sid) & (sw.arm == aid)].sort_values("cutoff")
            if len(d): ax.plot(d.coverage, d.bad_rate * 100, color=col, ls=ls, lw=2, label=f"{sname} | {aname}")

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--split", default="val"); a = ap.parse_args()
    rd = Path("results") / a.split; cd = rd / "charts"; cd.mkdir(parents=True, exist_ok=True)
    sw = pd.read_csv(rd / "sweep_all.csv"); sm = pd.read_csv(rd / "summary.csv")
    cols = ["student", "arm", "cutoff", "coverage", "bad_rate", "right_specific_inscope", "oos_recall"]

    # 1. main chart: all student x arm lines
    fig, ax = plt.subplots(figsize=(9, 6.2)); style(ax, f"Coverage vs bad-opener rate, sweeping the cutoff ({a.split})")
    lines(ax, sw, ARMS)
    h1 = [plt.Line2D([], [], color=c, lw=2) for _, _, c in STUDENTS]; h2 = [plt.Line2D([], [], color="#444444", lw=2, ls=l) for _, _, l in ARMS]
    l1 = ax.legend(h1, [n for _, n, _ in STUDENTS], loc="upper left", fontsize=8, frameon=False, title="student (colour)", title_fontsize=8)
    ax.add_artist(l1); ax.legend(h2, [n for _, n, _ in ARMS], loc="upper left", bbox_to_anchor=(0, 0.72), fontsize=8, frameon=False, title="training data (line style)", title_fontsize=8)
    ax.text(0.99, 2.15, "2% target", color="#ec4647", fontsize=8, ha="right")
    fig.tight_layout(); fig.savefig(cd / "coverage_vs_bad.png", dpi=160); plt.close(fig)
    sw[cols].round(4).to_csv(cd / "coverage_vs_bad.csv", index=False)

    # 2. one panel per data arm
    fig, axs = plt.subplots(1, 4, figsize=(19, 4.8), sharey=True)
    for ax, arm in zip(axs, ARMS):
        style(ax, arm[1]); lines(ax, sw, [arm])
        if ax is not axs[0]: ax.set_ylabel("")
    axs[0].legend([plt.Line2D([], [], color=c, lw=2) for _, _, c in STUDENTS], [n for _, n, _ in STUDENTS], fontsize=8, frameon=False, loc="upper left")
    fig.tight_layout(); fig.savefig(cd / "coverage_vs_bad_by_arm.png", dpi=160); plt.close(fig)
    sw[cols].round(4).to_csv(cd / "coverage_vs_bad_by_arm.csv", index=False)

    # 3. coverage reached at the <=2% bad-opener cutoff
    fig, ax = plt.subplots(figsize=(9, 4.8)); w = 0.2
    piv = sm.assign(coverage=sm.coverage.fillna(0)).pivot(index="student", columns="arm", values="coverage").reindex([s for s, _, _ in STUDENTS])
    for i, (aid, aname, _) in enumerate(ARMS):
        if aid not in piv: continue
        xs = [j + (i - 1.5) * w for j in range(len(piv))]
        bars = ax.bar(xs, piv[aid] * 100, w - 0.03, color=["#257de0", "#f47230", "#00b894", "#f2a600"][i] if False else ["#b9cdea", "#7aa4dc", "#3f78c4", "#1f4f94"][i], label=aname)
        for x, v in zip(xs, piv[aid]): ax.text(x, v * 100 + 1, f"{v:.0%}", ha="center", fontsize=8, color=INK)
    ax.set_xticks(range(len(piv))); ax.set_xticklabels([n for s, n, _ in STUDENTS if s in piv.index], fontsize=9, color=INK)
    ax.set_ylabel("coverage at the cutoff where bad-opener rate <= 2%", color=MUTED, fontsize=9); ax.set_ylim(0, 105)
    ax.grid(axis="y", color=GRID); ax.set_axisbelow(True)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    ax.legend(frameon=False, fontsize=8, loc="upper left"); ax.set_title(f"Coverage at the 2% bad-opener target ({a.split})", loc="left", fontsize=11, color=INK)
    fig.tight_layout(); fig.savefig(cd / "coverage_at_2pct.png", dpi=160); plt.close(fig)
    sm.to_csv(cd / "coverage_at_2pct.csv", index=False)
    print("wrote", sorted(p.name for p in cd.iterdir()))

if __name__ == "__main__": main()
