"""Fill measured gaps in the training data with Qwen (LM Studio). The category comes first, the message second:
Qwen lists situations for a gap, writes messages for each one, and copies the topic out of every message (checked word for word).
  python -m firstword.v2.generate --tag gaps1 [--pilot] [--workers 4]        running it again continues where it stopped
Output: work/v2/gen/<tag>/topics.json, rows.jsonl, dropped.jsonl"""
import argparse, json, random, re, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from firstword.generate import chat
from firstword.v2.data import hinglish, norm

PER_TOPIC, SEED = 4, 13
# gap: (category, number of topics, what the person wants, example topics, what to avoid)
GAPS = {
 "my_account": ("my_account", 60, "asks to see or check their OWN record at a company, bank or employer: orders, refunds, bookings, points, payslips, attendance, subscriptions, bills", ["refund status", "remaining casual leaves", "loyalty points", "last month payslip"], "general advice, or losing money or access"),
 "urgent": ("urgent", 60, "is losing money or access RIGHT NOW: fraud, hacked or locked accounts, stolen cards or phones, shared OTP, money sent to a scammer", ["upi pin was shared with a stranger", "gmail got hacked", "sim card stopped working after a scam call", "money was debited twice"], "general questions about safety, medical problems, sadness"),
 "support": ("personal_support", 45, "shares a sad, lonely, stressed or hurt feeling or a relationship problem. It is emotional but NOT an emergency", ["feeling left out by my cousins", "breakup with my girlfriend", "parents keep comparing me", "scared of failing again"], "self-harm, stolen money, hacked accounts"),
 "tech_problem": ("tech_help", 35, "has a phone, laptop, app or Wi-Fi PROBLEM", ["screen keeps flickering", "bluetooth won't connect", "storage is full", "camera app keeps closing"], "programming problems"),
 "legal_problem": ("legal", 35, "has a problem about rights, contracts, landlords, employers, police or consumer complaints", ["builder is delaying possession", "company refused my refund", "neighbour built on my land"], "tax questions"),
 "code_problem": ("coding", 35, "has a programming PROBLEM: an error, a bug, a crash, wrong output", ["app crashes on rotation", "css grid is overlapping", "query returns duplicate rows"], "phone or Wi-Fi problems of ordinary users"),
 "document": ("document_generation", 60, "wants a NEW file made: a PDF, Word, PowerPoint or Excel file, a certificate, a form, a brochure. The subject can be anything: farming, health, tax, school", ["pdf brochure for a yoga studio", "ppt on road safety", "word file of the society rules", "excel sheet for shop stock"], "reading or summarising an existing file"),
 "image": ("image_generation", 35, "wants a picture, logo, poster or wallpaper made, or a photo edited", ["poster for a food festival", "wallpaper of a foggy forest", "blur the people behind me"], "describing or reading an image"),
 "file": ("file_analysis", 35, "wants something they uploaded or pasted to be summarised, read or checked, whatever its subject: legal, medical, financial", ["uploaded lab report", "scanned bill", "pasted meeting transcript"], "making a new file"),
 "study": ("study", 40, "is a student who wants help to learn, revise, prepare or make study material", ["revision notes on trigonometry", "upsc prelims preparation", "mock test for class 10 biology"], "job interviews, or solving one sum"),
 "career": ("career", 30, "asks about jobs, switching fields, resumes, interviews, promotion or salary talks", ["moving from sales to data analytics", "salary negotiation", "career break after a baby"], "school exams"),
 "planning": ("planning", 35, "wants a schedule, a checklist, a to-do list, a routine or a reminder", ["reminder to pay the electricity bill", "checklist for moving house", "morning routine"], "choosing places to visit, or exam syllabus"),
 "creative": ("creative", 35, "wants a NEW poem, shayari, story, caption, joke or song written", ["shayari on monsoon", "story about a lazy robot", "caption for my gym selfie"], "rewriting text that already exists"),
 "latest": ("latest_info", 45, "wants something that changes daily or was released recently: news, weather, live scores, prices today, new releases, results", ["petrol price today", "weather in shimla this weekend", "live score of the final", "news about the metro strike"], "history or rules"),
 "shopping": ("shopping", 45, "wants to choose or compare products to BUY, including gadgets", ["washing machine under 20000", "noise cancelling earbuds or headphones", "trolley bag for a family trip"], "fixing a device they already own, gift ideas"),
 "concepts": ("concepts", 40, "wants to understand how or why something in science, technology, economics or nature works", ["tides", "how vaccines train the body", "why metals rust", "stock market crash"], "asking for code, a health symptom of their own, history"),
 "email": ("email_messages", 25, "asks the assistant to WRITE an email, letter, text or wish that they will send to somebody. Every message says what should be written", ["email to the school about bus timings", "farewell message for a colleague", "apology letter to a customer"], "rewriting existing text"),
 "about_assistant": ("general", 30, "asks the assistant about ITSELF: its abilities, memory, privacy, maker, languages, mistakes, limits", ["languages you speak", "store my chats", "answers wrong sometimes"], "any real task"),
}
VAGUE = {   # category: what the earlier chat was about. These messages have no topic of their own.
 "general": "anything at all", "writing": "a text the assistant just rewrote", "coding": "code the assistant just wrote", "email_messages": "an email the assistant just drafted",
 "data_sheets": "a table the assistant just made", "image_generation": "an image the assistant just made", "document_generation": "a document the assistant just made", "file_analysis": "a file they already uploaded",
}
UNCLEAR = {   # the start of a NEW chat, but the person forgot to say what it is about
 "general": "wants help, has a question or a problem", "study": "wants help with homework, an exam or an assignment", "shopping": "wants to buy something or choose between things", "writing": "wants something written or checked",
 "coding": "has a problem with their code or project", "planning": "wants a plan or a reminder", "career": "wants advice about a job matter", "health": "does not feel well or wants health advice", "personal_finance": "has a money question", "tech_help": "has a device or app that does not work",
}
VAGUE_JOBS = {"general": 20}; VAGUE_DEFAULT = 7
SYSTEM = "You write realistic messages that ordinary people type to a chat assistant on their phone. Most write simple English, many are from India. Return only the JSON asked for."
S = lambda key: {"type": "json_schema", "json_schema": {"name": key, "strict": True, "schema": {"type": "object", "properties": {key: {"type": "array", "items": {"type": "string"}}}, "required": [key], "additionalProperties": False}}}
HINDI = "Hinglish: Hindi written in English letters, mixed with common English words, the way people chat on WhatsApp in India (never Devanagari)"
PAIRS = {"type": "json_schema", "json_schema": {"name": "messages", "strict": True, "schema": {"type": "object", "properties": {"messages": {"type": "array", "items": {
    "type": "object", "properties": {"message": {"type": "string"}, "topic": {"type": "string"}}, "required": ["message", "topic"], "additionalProperties": False}}}, "required": ["messages"], "additionalProperties": False}}}
ASK = re.compile(r"^(?:(?:please|pls|plz|kindly|can (?:you|u)|could you|help me(?: to| with)?|i (?:need|want)|need|want|show me|show|tell me(?: about)?|give me|give|get me|find me|find|check|see|create|make|generate|design|draw|write|draft|explain|describe|summari[sz]e|suggest|recommend|prepare|compare|set|plan|read|sum up|edit|buy|looking for|help|how to|how do i|how can i|what is|what are|what's|why is|why does|why do|me)\s+)+(?:(?:a|an|the|some)\s+)?", re.I)

EMPTY = set("you your yourself me my i it its this that what who how are is do does can about of the a an".split())

def topic_prompt(gap, hindi, n, have):
    cat, _, want, ex, avoid = GAPS[gap]
    return (f"The person {want}.\nGive {n} different topics such a message could be about. A topic is a phrase of 1 to 7 words that could be copied straight out of the message.\n"
            f"Examples of the form (do not repeat them): {'; '.join(ex)}\nInclude the problem, state or thing to be made, not only the object. Never start with a request verb such as create, explain, find or show.\n"
            f"Avoid: {avoid}.\n" + (f"Write the topics in {HINDI}, for example \"bijli ka bill\".\n" if hindi else "Write them in lowercase English.\n") + (f"Already used: {'; '.join(have[-40:])}\n" if have else "") + "Make them as different from each other as possible.")

def message_prompt(gap, topic, hindi):
    cat, _, want, _, avoid = GAPS[gap]
    return (f"The person {want}.\nSituation: {topic}\n\nWrite {PER_TOPIC} messages from {PER_TOPIC} different people in roughly this situation. Change the details and the words each time, so no two messages share a phrase. "
            f"Vary the form: a question, a request, a plain statement, a few keywords. Lengths: about 4, 7, 10 and 16 words. Write like real people type: mostly lowercase, simple words. Do not end messages with fillers like pls, thx or help.\n"
            + (f"IMPORTANT: every message must be in {HINDI}. Not one message in plain English. The form: \"yaar mera parcel abhi tak kyu nahi aaya\", \"gym jaane ka mann hi nahi karta aajkal\", \"iska ek accha sa poster bana do\". The topic is copied in Hinglish too.\n" if hindi else "") + f"The messages must not be about: {avoid}.\n\n"
            "For each message also give its topic: the 1 to 7 words that say what it is about, copied exactly from that message, letter for letter. Include the problem, the state or the thing to be made, not only the object. Leave out request and question words.\n"
            'Examples: "my geyser is leaking since morning" -> "geyser is leaking"; "can you make a one page flyer for my tuition class" -> "one page flyer for my tuition class"; "mera parcel abhi tak nahi aaya" -> "parcel abhi tak nahi aaya"')

def vague_prompt(cat, hindi, k):
    return (f"Earlier in the chat: {VAGUE[cat]}. Write {PER_TOPIC} short follow-up messages (2 to 9 words) that make no sense without that earlier chat. They must NOT say what the subject is. "
            f"Examples of the form: \"a bit longer please\", \"no the other one\", \"same thing but friendlier\". " + (f"Write them in {HINDI}. " if hindi else "") + f"Make them different from the usual ones (variation {k + 1}).")

def unclear_prompt(cat, hindi, k):
    return (f"A person opens a NEW chat. They {UNCLEAR[cat]}, but they do NOT say which one or what exactly, so the assistant must ask before it can help. Write {PER_TOPIC} such messages, 2 to 9 words each. "
            f"Never name the actual subject, product, exam, illness, app or place. Never point back to an earlier message. Examples of the form: \"can you help me choose one\", \"there is an issue with my project\", \"i need suggestions\". "
            + (f"Write them in {HINDI}. " if hindi else "") + f"Make them different from the usual ones (variation {k + 1}).")

def topics_for(gap, share, log):
    want = max(2, round(GAPS[gap][1] * share)); out = []
    for hindi, n in ((False, want - want // 3), (True, want // 3)):
        have = []
        for _ in range(8):
            if len(have) >= n: break
            got, _m = chat(SYSTEM, topic_prompt(gap, hindi, min(20, n - len(have) + 4), have), S("topics"), 900)
            for t in got["topics"]:
                t = re.sub(r"\s+", " ", t).strip(" .\"'")
                if t and len(t.split()) <= 9 and t.isascii() and norm(t) not in map(norm, have) and norm(t) not in map(norm, GAPS[gap][3]): have.append(t)
        out += [dict(gap=gap, topic=t, hindi=hindi) for t in have[:n]]
    log(f"topics {gap}: {len(out)} of {want}"); return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tag", required=True); ap.add_argument("--pilot", action="store_true"); ap.add_argument("--workers", type=int, default=4); ap.add_argument("--gaps", default="", help="only these, separated by commas"); a = ap.parse_args(); only = set(filter(None, a.gaps.split(",")))
    out = Path("work/v2/gen") / a.tag; out.mkdir(parents=True, exist_ok=True); lock = threading.Lock(); t0 = time.time()
    log = lambda s: print(f"[{time.time() - t0:.0f}s] {s}", flush=True)
    with ThreadPoolExecutor(a.workers) as ex:
        tf = out / "topics.json"
        if tf.exists(): topics = json.loads(tf.read_text())
        else:
            topics = [t for ts in ex.map(lambda g: topics_for(g, .1 if a.pilot else 1, log), [g for g in GAPS if not only or g in only]) for t in ts]; tf.write_text(json.dumps(topics, ensure_ascii=False, indent=0))
        jobs = [dict(id=f"{t['gap']}|{t['topic']}", **t) for t in topics] + [dict(id=f"vague|{c}|{k}", gap="vague", cat=c, k=k, hindi=k % 3 == 2) for c in VAGUE if not only or "vague" in only for k in range(1 if a.pilot else VAGUE_JOBS.get(c, VAGUE_DEFAULT))]
        rf, df = out / "rows.jsonl", out / "dropped.jsonl"; done = {json.loads(l)["job"] for f in (rf, df) if f.exists() for l in open(f)}
        jobs += [dict(id=f"unclear|{c}|{k}", gap="unclear", cat=c, k=k, hindi=k % 3 == 2) for c in UNCLEAR if not only or "unclear" in only for k in range(1 if a.pilot else 7)]
        jobs = [j for j in jobs if j["id"] not in done]; random.Random(SEED).shuffle(jobs); log(f"{len(jobs)} jobs to do, {len(done)} already done"); count = [0, 0, 0]
        def run(j):
            v = j["gap"] in ("vague", "unclear")
            try: got, _m = chat(SYSTEM, (vague_prompt if j["gap"] == "vague" else unclear_prompt)(j["cat"], j["hindi"], j["k"]), S("messages"), 500) if v else chat(SYSTEM, message_prompt(j["gap"], j["topic"], j["hindi"]), PAIRS, 700)
            except RuntimeError as e: log(f"failed {j['id']}: {e}"); return
            good, bad = [], []
            for m, t in ((x, "") if v else (x["message"], x["topic"]) for x in got["messages"]):
                m = re.sub(r"\s+", " ", m).strip(); t = re.sub(r"\s+", " ", t).strip(" .,?!\"'"); at = m.lower().find(t.lower()); t = m[at:at + len(t)] if at >= 0 else t
                t = ASK.sub("", t).strip() or t; why = None
                if not m or len(m) > 300 or re.search(r"[\u0900-\u097f]", m): why = "empty, too long or Devanagari"
                elif not v and (not t or t not in m): why = "topic is not in the message"
                elif not v and len(t.split()) > 9: why = "topic is too long"
                elif not v and set(t.lower().split()) <= EMPTY: why = "topic says nothing"
                elif v and len(m.split()) > 12: why = "vague message is too long"
                elif not v and j["hindi"] and not hinglish(m): why = "not Hinglish"
                r = dict(text=m, category=j["cat"] if v else GAPS[j["gap"]][0], kind=j["gap"] if v else "topic", topic=t, source="qwen_gaps", gap=j["gap"], hindi=j["hindi"], job=j["id"])
                if why and why.startswith("topic"): r["topic"], why = None, None      # a good message with a badly copied topic still teaches the category
                (bad if why else good).append({**r, "why": why} if why else r)
            with lock:
                for f, rs in ((rf, good), (df, bad or ([] if good else [dict(job=j["id"], why="nothing came back")]))):
                    with open(f, "a") as h: h.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rs))
                count[0] += 1; count[1] += len(good); count[2] += len(bad)
                if count[0] % 25 == 0 or count[0] == len(jobs): log(f"{count[0]}/{len(jobs)} jobs, {count[1]} kept, {count[2]} dropped")
        list(ex.map(run, jobs))
    log("finished")

if __name__ == "__main__": main()
