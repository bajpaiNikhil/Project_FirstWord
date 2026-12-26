"""Makes practice chat messages with a local LLM, then labels them in a separate step. Needs only Python 3.9 or newer, nothing to install.

  python v2/make_data/make_data.py --url http://localhost:8000/v1 --trial        about 100 messages, to check the quality first
  python v2/make_data/make_data.py --url http://localhost:8000/v1                the full run: 3,000 pairs and 1,000 single messages

--url is any server with an OpenAI-style address: vLLM (port 8000), LM Studio (1234), Ollama (11434).
Stop it whenever you like: the same command carries on where it stopped.
Send back one file: work/synthetic/synthetic.jsonl   (the trial writes work/synthetic_trial/synthetic.jsonl)

The exam questions in this project are read only to throw away any new message that matches one. They are never sent to the LLM."""
import argparse, collections, json, random, re, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RULES = (ROOT / "v2/label/LABEL_PROMPT.md").read_text(encoding="utf-8").split("\nMESSAGES")[0]
CATEGORIES = dict(re.findall(r"^([a-z_]+): (.+)$", RULES.split("Close calls:")[0], re.M))
KINDS = {"greeting", "follow_up", "unclear", "topic"}
ACTIONS = {"find", "explain", "create", "edit", "summarize", "fix", "suggest", "solve", "do", "none"}
EXAMS = ["v2/label/reserved.jsonl", "v2/label/gold_test.jsonl", "v2/label/gold_check.jsonl", "v2/test3/queries.jsonl", "v2/exam_followup/gold.jsonl", "v2/check100/queries.jsonl"]

# What the second message of a pair should be: (how often, the kind it should get, how to write it)
PAIRS = {
    "hidden": (35, "follow_up", "looks like a complete question or remark, but only makes sense after the first message, because it never says what it is about. It must NOT name the subject. Like \"what if it rains\" after a question about a trip, or \"is it hard to learn\" after one about guitar"),
    "change": (15, "follow_up", "asks to change, redo, shorten, extend or correct the answer the assistant just gave, without naming the subject. Like \"make it cheaper\", \"no the other one\""),
    "detail": (15, "follow_up", "adds a new detail or limit to the first request, and makes no sense without it. Like \"i only have two days\", \"without onions\""),
    "near": (20, "topic", "is about something related, but is complete on its own and names its own subject, so a stranger who never saw the first message would understand it fully. Like \"what should i eat before a 10k run\" after \"how do i train for a 10k\". No it, that or this pointing back"),
    "new": (15, "topic", "has nothing to do with the first one. It is about {other}, and names its subject, so a stranger would understand it fully. Do not start with words like thanks, ok or now"),
}
WHO = ["a school student", "a college student", "an office worker", "a parent of small children", "a retired person", "a small shop owner", "a software developer", "a nurse", "a farmer", "a teacher", "someone looking for a job",
       "a driver", "a home cook", "a gym regular", "a new immigrant", "a freelancer", "a cricket fan", "a football fan", "a person planning a wedding", "a person who is new to phones"]
HOW = ["mostly lowercase, no punctuation", "short, like search keywords", "full polite sentences", "chatty, with a little background first", "quick, with a few natural typing mistakes", "plain simple English by someone who is not fluent",
       "normal casual English", "normal casual English", "blunt and very short", "with common chat short forms like u, pls, idk"]
HINGLISH = "in Hinglish: Hindi written in English letters mixed with common English words, as people chat in India. Never Devanagari"
WRITER = "You write realistic messages that ordinary people type to a chat assistant. You never answer them. Reply with only the JSON asked for."
LABELLER = "You are a careful data labeller. Follow the instructions exactly. Reply with only the JSON lines asked for."
PAIR_RULES = """
IMPORTANT, for this batch each line has "previous" (what the same person asked just before; it may be empty) and "message". Label "message":
- kind: when "previous" is not empty, use it to decide. follow_up when "message" cannot be understood without what came before, even if it looks like a complete question ("Is it difficult to learn?"). A message that names its own subject is topic, even when the conversation goes on about the same thing. Opening words such as "thanks", "ok" or "now" do not make it a follow_up: "ok now how do i stop my music app from stuttering" is topic, because it names its own subject.
- category, action, topic_copied: judge them from "message" alone, by the rules above. topic_copied must be copied from "message".
- chat_category: the category of what the person wants now, read together with "previous"
- subject: what the conversation is about at "message". Copy it from "message" if it names a new subject, otherwise word for word from "previous"; "" if there is none
Return one JSON object per line with: id, category, kind, action, topic_copied, chat_category, subject. Nothing else.

MESSAGES
"""

def norm(t): return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", t.lower())).strip()
def clean(t): return re.sub(r"\s+", " ", str(t)).strip()
def read(path): return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()] if Path(path).exists() else []

class LLM:
    def __init__(self, url, model, extra):
        self.url, self.extra = url.rstrip("/"), json.loads(extra)
        if not model:
            try: names = [m["id"] for m in json.load(urllib.request.urlopen(self.url + "/models", timeout=20))["data"] if "embed" not in m["id"].lower()]
            except Exception as e: raise SystemExit(f"Can't reach the LLM at {self.url} ({e}). Is it running, and does the address end in /v1?")
            if not names: raise SystemExit("The server has no model loaded.")
            model = names[0]; print("using model:", model, *(["(others: " + ", ".join(names[1:]) + ". Choose with --model)"] if names[1:] else []))
        self.model = model

    def ask(self, system, user, temperature):
        body = {"model": self.model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}], "temperature": temperature, "max_tokens": 8000, **self.extra}
        for wait in (3, 10, 30, None):
            try:
                req = urllib.request.Request(self.url + "/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json", "Authorization": "Bearer local"})
                text = json.load(urllib.request.urlopen(req, timeout=900))["choices"][0]["message"].get("content") or ""
                return re.sub(r"(?s)^.*</think>", "", text)
            except (OSError, KeyError, ValueError) as e:
                detail = e.read().decode(errors="replace")[:300] if isinstance(e, urllib.error.HTTPError) else ""
                if wait is None or (isinstance(e, urllib.error.HTTPError) and e.code in (400, 401, 404)): raise RuntimeError(f"{e} {detail}")
                time.sleep(wait)

def array(text):
    a, b = text.find("["), text.rfind("]")
    try: return json.loads(text[a:b + 1]) if a >= 0 else []
    except ValueError: pass      # small models forget commas: pick the pieces out one by one
    got = []
    for piece in re.findall(r'\{[^{}]*\}', text) or re.findall(r'"(?:[^"\\]|\\.)*"', text):
        try: got.append(json.loads(piece))
        except ValueError: pass
    return got

def situations(llm, folder, count, pool):
    """Different everyday situations for every category, so the messages do not all sound the same."""
    f = folder / "situations.json"; S = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    def one(c):
        got = array(llm.ask(WRITER, f"Category: {c} ({CATEGORIES[c]}).\nList {count} very different, specific everyday situations in which a person would send a chat assistant a message of this category. Each is 3 to 10 words. Cover the whole category.\nReply with a JSON list of strings.", .9))
        return c, [clean(x) for x in got if isinstance(x, str)]
    for c, s in pool.map(one, [c for c in CATEGORIES if len(S.get(c, [])) < 3]):
        if s: S[c] = s
    f.write_text(json.dumps(S, ensure_ascii=False, indent=0), encoding="utf-8"); return S

def write_job(llm, job, S):
    r = random.Random(job["id"]); c = job["category"]; place = "; ".join(r.sample(S[c], min(5, len(S[c])))); lang = HINGLISH if job["hinglish"] else "in English"
    base = f"The person is {r.choice(WHO)}. Style: {r.choice(HOW)}. Write {lang}.\nCategory: {c} ({CATEGORIES[c]}).\nUse a different situation for each, such as: {place}.\n"
    end = "Vary the length between 2 and 25 words. Never copy my examples. No names of real private people, no phone numbers, no email addresses.\n"
    if job["what"] == "single":
        return [("", clean(x)) for x in array(llm.ask(WRITER, base + "Write 10 messages, each one the first message of a new chat.\n" + end + "Reply with a JSON list of 10 strings.", 1.0)) if isinstance(x, str)]
    o = r.choice([x for x in CATEGORIES if x != c]); other = f"{o} ({CATEGORIES[o]})"
    if job["what"] == "near": how = ("Write 8 pairs of messages from two SEPARATE chats about the same theme. \"first\" opens one chat and \"second\" opens another, so each is complete on its own and names its own subject in full. "
                                     "Like \"how do i train for a 10k\" and \"what should i eat before a 10k run\". Never use it, that, this, them, also, instead or \"the\" thing from the other message.\n")
    else: how = None
    got = array(llm.ask(WRITER, base + (how or f"Write 8 pairs. \"first\" is the person's first message, in this category, and it names its subject. \"second\" is what the same person types next, after the assistant has answered. Both are typed by the person who wants help, never by the assistant. The second message {PAIRS[job['what']][2].replace('{other}', other)}.\n") + end + 'Reply with a JSON list of 8 objects: [{"first": "...", "second": "..."}]', 1.0))
    return [(clean(x["first"]), clean(x["second"])) for x in got if isinstance(x, dict) and x.get("first") and x.get("second")]

def label(llm, rows):
    lines = "\n".join(json.dumps(dict(id=str(i), previous=r["previous"], message=r["text"]), ensure_ascii=False) for i, r in enumerate(rows)); out = {}
    for l in llm.ask(LABELLER, RULES + "\n" + PAIR_RULES + lines, 0).splitlines():
        try: j = json.loads(l.strip().rstrip(",")); r = rows[int(j["id"])]
        except (ValueError, KeyError, IndexError, TypeError): continue
        t = clean(j.get("topic_copied") or ""); at = r["text"].lower().find(t.lower())
        if j.get("category") not in CATEGORIES or j.get("chat_category") not in CATEGORIES or j.get("kind") not in KINDS or j.get("action") not in ACTIONS: continue
        out[int(j["id"])] = {**r, **{k: j[k] for k in ("category", "kind", "action", "chat_category")}, "topic": r["text"][at:at + len(t)] if at >= 0 else None, "subject": clean(j.get("subject") or "")}      # topic null: it was not copied exactly
    return list(out.values())

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="http://localhost:8000/v1"); ap.add_argument("--model", default="", help="default: the one the server has loaded"); ap.add_argument("--trial", action="store_true")
    ap.add_argument("--pairs", type=int, default=3000); ap.add_argument("--single", type=int, default=1000); ap.add_argument("--workers", type=int, default=8, help="requests at the same time"); ap.add_argument("--extra", default="{}", help='more request settings as JSON, e.g. \'{"reasoning_effort": "none"}\''); a = ap.parse_args()
    if a.trial: a.pairs, a.single = 75, 25
    folder = ROOT / ("work/synthetic_trial" if a.trial else "work/synthetic"); folder.mkdir(parents=True, exist_ok=True); mf, final = folder / "messages.jsonl", folder / "synthetic.jsonl"
    exam = {norm(r[k]) for f in EXAMS for r in read(ROOT / f) for k in ("text", "message", "before", "previous") if r.get(k)}; llm = LLM(a.url, a.model, a.extra); lock = threading.Lock(); t0 = time.time(); dropped = collections.Counter()
    say = lambda s: print(f"[{(time.time() - t0) / 60:.1f} min] {s}", flush=True); pool = ThreadPoolExecutor(a.workers); names = list(CATEGORIES)
    try: S = situations(llm, folder, 8 if a.trial else 40, pool)
    except RuntimeError as e: raise SystemExit(f"The LLM refused the request: {e}")
    names = [c for c in names if S.get(c)]; say(f"situations ready for {len(names)} of {len(CATEGORIES)} categories")
    M = read(mf); seen = {(norm(r["previous"]), norm(r["text"])) for r in M}; alone = {norm(r["text"]) for r in M if not r["previous"]}; number = max([r["job"] for r in M], default=-1) + 1; have = collections.Counter(bool(r["previous"]) for r in M); failed = 0

    def keep(job, got):
        for before, text in got:
            n = norm(text); why = None
            if not n or len(text) > 300 or len(before) > 300 or re.search(r"[\u0900-\u097f]", text + before): why = "empty, too long or Devanagari"
            elif n in exam and (not before or len(n.split()) > 3) or norm(before) in exam and before: why = "matches an exam question"
            elif re.search(r"\S+@\S+\.\w|\d{9,}", text + " " + before): why = "email or phone number"
            elif (norm(before), n) in seen or (not before and n in alone): why = "said before"
            if why: dropped[why] += 1; continue
            seen.add((norm(before), n)); before or alone.add(n); have[bool(before)] += 1
            row = dict(previous=before, text=text, asked_category=job["category"], asked=job["what"], hinglish=job["hinglish"], job=job["n"]); M.append(row)
            with open(mf, "a", encoding="utf-8") as h: h.write(json.dumps(row, ensure_ascii=False) + "\n")

    kinds = [k for k, v in PAIRS.items() for _ in range(v[0] // 5)]; order = random.Random(3)
    while (have[True] < a.pairs or have[False] < a.single) and failed < 20:
        jobs = []
        for pair, target, size in ((True, a.pairs, 8), (False, a.single, 10)):
            for _ in range(min(a.workers * 2, -(-max(0, target - have[pair]) // size))):
                c = order.choice(names) if a.trial else names[number % len(names)]; w = random.Random(number).choice(kinds) if pair else "single"; jobs.append(dict(id=f"{number}|{c}|{w}", n=number, category=c, what=w, hinglish=number % 10 == 7)); number += 1
        new = 0
        for f in as_completed(F := {pool.submit(write_job, llm, j, S): j for j in jobs}):
            try: got = f.result()
            except RuntimeError as e: got = []; say(f"a request failed: {e}")
            before = len(M); keep(F[f], got); new += len(M) - before
        failed = 0 if new else failed + 1; say(f"written: {have[True]} pairs, {have[False]} single")
    if failed: say("the LLM stopped giving usable messages. Labelling what there is")

    key = lambda r: (r["previous"], r["text"])
    for _ in range(4):
        done = {key(r) for r in read(final)}; todo = [r for r in M if key(r) not in done]
        if not todo: break
        random.Random(len(todo)).shuffle(todo); n = 0
        for f in as_completed([pool.submit(label, llm, todo[i:i + 20]) for i in range(0, len(todo), 20)]):
            try: got = f.result()
            except RuntimeError as e: got = []; say(f"a request failed: {e}")
            n += len(got)
            with open(final, "a", encoding="utf-8") as h: h.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in got))
            if got: say(f"labelled: {len(done) + n} of {len(M)}")
    R = read(final); P = [r for r in R if r["previous"]]; W = lambda r: PAIRS[r["asked"]][1]
    print(f"\nDone: {len(R)} labelled messages ({len(P)} pairs, {len(R) - len(P)} single), {len(M) - len(R)} could not be labelled.   thrown away: {dict(dropped)}")
    if P: print("The label agrees with what was asked for:", ", ".join(f"{k} {sum(r['kind'] == W(r) for r in P if r['asked'] == k)}/{sum(r['asked'] == k for r in P)}" for k in PAIRS), f"| category of single messages {sum(r['category'] == r['asked_category'] for r in R if not r['previous'])}/{len(R) - len(P)}")
    print("Please send back:", final)

if __name__ == "__main__": main()
