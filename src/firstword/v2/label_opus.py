"""Label messages with Claude Opus through the Claude Code command line, without showing any earlier label. Uses your Claude plan.
python -m firstword.v2.label_opus in.jsonl out.jsonl      running it again continues where it stopped"""
import json, subprocess, sys, tempfile, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

def main():
    src, out, size = sys.argv[1], Path(sys.argv[2]), 75; prompt = Path("v2/label/LABEL_PROMPT.md").read_text(); lock = threading.Lock()
    done = {json.loads(l)["text"] for l in open(out)} if out.exists() else set(); T = [t for t in dict.fromkeys(json.loads(l)["text"] for l in open(src)) if t not in done]
    def ask(part):
        msg = prompt + "\n" + "\n".join(json.dumps(dict(id=f"m{i}", message=t), ensure_ascii=False) for i, t in enumerate(part))
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run(["claude", "-p", "--model", "claude-opus-5-6", "--tools", "", "--setting-sources", "", "--no-session-persistence", "--system-prompt", "You are a careful data labeller. Follow the instructions exactly.", "--output-format", "json"], input=msg, capture_output=True, text=True, cwd=d)
        rows = []
        try:
            for l in json.loads(r.stdout)["result"].splitlines():
                if not l.strip().startswith("{"): continue
                x = json.loads(l); t = part[int(x["id"][1:])]; c = x["topic_copied"]
                rows.append(dict(text=t, category=x["category"], kind=x["kind"], action=x["action"], topic=c if c in t else None if x["kind"] == "topic" else ""))
        except Exception as e: print("stopped:", repr(e)[:150], r.stdout[:150], flush=True)
        if rows or len(part) <= 10: return rows                 # one message can make a whole batch come back empty: split it and try again
        h = len(part) // 2; return ask(part[:h]) + ask(part[h:])
    def run(b):
        part = T[b:b + size]; rows = ask(part)
        with lock:
            with open(out, "a") as f: f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        print(f"batch {b // size}: {len(rows)} of {len(part)}", flush=True)
    with ThreadPoolExecutor(7) as ex: list(ex.map(run, range(0, len(T), size)))

if __name__ == "__main__": main()
