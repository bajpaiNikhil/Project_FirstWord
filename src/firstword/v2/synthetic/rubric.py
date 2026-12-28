"""Frozen ontology, rubric, persona/style banks and Hinglish lexicon for synthetic data."""
from __future__ import annotations

import re
from pathlib import Path

from firstword.v2.labels import ACTIONS, CATEGORIES, KINDS

ROOT = Path(__file__).resolve().parents[4]
LABEL_PROMPT_PATH = ROOT / "v2/label/LABEL_PROMPT.md"
RUBRIC_VERSION = "v2-synth-pilot-2026-12-26"

RAW_PROMPT = LABEL_PROMPT_PATH.read_text(encoding="utf-8")
RAW_RULES = RAW_PROMPT.split("\nMESSAGES")[0]

# category -> one-line definition from LABEL_PROMPT.md (section 1)
_HEAD = RAW_RULES.split("**2. kind**")[0]
CATEGORY_DEFS = dict(re.findall(r"^([a-z_]+): (.+)$", _HEAD, re.M))

# Extra precedence notes for the generator's blind-labelling prompt.
ACTION_RUBRIC = """
Action precedence and tie-breaks (use when more than one action could fit):
- Broken / error / painful problem that needs to be solved -> fix (over explain or suggest).
- "how to" with a broken or painful thing -> fix; exact steps for a tool or process -> explain; a general goal -> suggest.
- "best X", a comparison, recommendation, ideas, opinions or advice -> suggest.
- A provided text/file/screenshot to read and report on -> summarize (over find/explain).
- Changing something that already exists -> edit (over create); making something new -> create.
- Fact, price, score, date, place, meaning, or the person's own record -> find.
- Teaching how/why something works, or what a thing is -> explain.
- Working out an exact answer to a sum, conversion or puzzle -> solve.
- Carrying out a real-world or phone task (remind, book, cancel, play, call) -> do.
- Greetings, thanks, goodbye, or sharing a feeling with no request -> none.
- For a compound request, label the primary requested action only. Never output more than one action.
""".strip()


def _adapt_prompt_for_blind_labelling() -> str:
    """Use LABEL_PROMPT.md, dropping evaluation-only topic_inferred and renaming topic_copied."""
    rules = RAW_RULES
    rules = re.sub(r"\*\*5\. topic_inferred.*?(?=Examples:)", "", rules, flags=re.S)
    rules = rules.replace("five things", "four things")
    rules = re.sub(r',\s*"topic_inferred"\s*:\s*"[^"]*"', "", rules)
    rules = rules.replace('"topic_copied"', '"topic"').replace("topic_copied", "topic")
    return rules


PAIR_RULES = """
IMPORTANT, for this batch each line has "previous" (what the same person asked just before; it may be empty) and "message". Label "message":
- kind: when "previous" is not empty, use it to decide. follow_up when "message" cannot be understood without what came before, even if it looks like a complete question ("Is it difficult to learn?"). A message that names its own subject is topic, even when the conversation goes on about the same thing. Opening words such as "thanks", "ok" or "now" do not make it a follow_up: "ok now how do i stop my music app from stuttering" is topic, because it names its own subject.
- category, action, topic: judge them from "message" alone, by the rules above. topic must be copied verbatim from "message"; typos included; 1 to 9 words; leave empty when kind is greeting or unclear.
- chat_category: the category of what the person wants now, read together with "previous".
- subject: what the conversation is about at "message". Copy it from "message" if it names a new subject, otherwise word for word from "previous"; "" if there is none.
Return one JSON object per line with: id, category, kind, action, topic, chat_category, subject. Nothing else.
""".strip()

BLIND_RULES = "\n".join(
    [_adapt_prompt_for_blind_labelling().rstrip(), ACTION_RUBRIC, PAIR_RULES]
)

# Keyboard-aware romanized-Hindi spelling variants. Used by the surface layer.
HINGLISH_VARIANTS = {
    "chahiye": ["chaiye", "chahie"],
    "nahi": ["nahi", "nahin", "nhi"],
    "kyu": ["kyun", "kyo"],
    "karo": ["kro", "kar do"],
    "mujhe": ["muje"],
    "batao": ["btao", "bata do"],
    "accha": ["acha", "achcha"],
    "theek": ["thik"],
    "yaar": ["yr"],
    "kaise": ["kese"],
    "thoda": ["thora"],
    "samjhao": ["samjha do"],
    "bhejo": ["bej do"],
    "dikhao": ["dikha do"],
    "paisa": ["paise"],
    "kitna": ["kitne"],
    "kahan": ["kaha"],
}

HINGLISH_TOKENS = re.compile(
    r"\b(hai|hain|hoga|kya|kyun|kyu|kaise|kese|kaisa|kaisi|kab|kahan|kaun|kitna|kitne|"
    r"mujhe|muje|mera|meri|mere|tum|tumhara|aap|aapka|aapko|mein|hum|yeh|woh|"
    r"iska|uska|kuch|koi|karo|kro|karna|karke|chahiye|chaiye|chahie|batao|btao|"
    r"bolo|dikhao|samjhao|bhejo|bejo|likho|nahi|nahin|nhi|haan|han|tha|thi|abhi|"
    r"phir|fir|toh|bhi|sirf|thoda|zara|matlab|accha|acha|achcha|theek|thik|yaar|"
    r"yr|bhai|ka|ki|ke|ko|se|par|wala|wali|wale|jaldi|kaam|cheez|baat|jagah|padega|padhegi|karu|karun|karein|samajh|aaya|"
    r"bana|banao)\b",
    re.I,
)

HINGLISH_MODES = {
    "hindi_matrix": (
        "Hinglish with Hindi as the main language and common English words mixed in naturally. "
        "Examples: 'mera order kab aayega', 'is code me kya error hai', 'mummy papa meri baat nahi samajhte'. "
        "Write in Latin letters only — never Devanagari."
    ),
    "english_matrix": (
        "Mostly English with a few natural Hindi words or phrases mixed in, the way Indian users chat. "
        "Examples: 'can you explain yeh concept in simple words', 'please thoda short karo', 'is image me kya hai batao'. "
        "Write in Latin letters only — never Devanagari."
    ),
    "roman_hindi": (
        "Mostly Hindi written in Latin letters with a few English loanwords, the way people type on WhatsApp in India. "
        "Examples: 'iska matlab kya hai samjhao', 'mujhe ek accha sa poster bana do', 'yeh code kaam kyu nahi kar raha'. "
        "Write in Latin letters only — never Devanagari."
    ),
}

# Short category-unmistakable cues for the writer prompt. The blind labeller sees only the
# final message, so the writer must make the category obvious from wording alone.
CATEGORY_GUARDRAILS = {
    "general": "small talk, greeting, thanks, goodbye or a vague request with no domain.",
    "coding": "code, error, API, framework or software design.",
    "math_reasoning": "arithmetic, algebra, statistics, conversion or logic puzzle.",
    "concepts": "general how/why question about science, tech, economics or nature; do NOT add exam/homework/class framing.",
    "writing": "rewrite, proofread or change the tone of existing text.",
    "email_messages": "email, reply, letter or text to a named recipient (manager, colleague, customer, teacher).",
    "file_analysis": "refer to something uploaded or pasted (file, photo, notice, document, pasted text).",
    "creative": "story, poem, caption, joke or roleplay.",
    "ideas": "names, gift ideas, business ideas or brainstorming.",
    "planning": "schedule, to-do list, routine or reminder.",
    "travel": "itinerary, place to visit, visa or booking.",
    "health": "symptom, fitness, diet, skin, hair or sleep.",
    "personal_finance": "budget, loan, credit card, investment, rent or savings.",
    "business_tax": "invoice, GST/tax or running a small business.",
    "legal": "agreement, consumer dispute, notice, rights or legal rule.",
    "career": "resume, interview, job change or workplace issue.",
    "study": "MUST include school/college/exam/homework/class/revision context; pure science how/why is concepts, not study.",
    "shopping": "product, comparison or 'best X under Y'.",
    "latest_info": "news, today/current/live value, weather, recent launch or match score.",
    "food": "recipe, meal idea or cooking.",
    "personal_support": "feelings, relationships or venting; no practical task.",
    "data_sheets": "spreadsheet/Excel/Google Sheets, table, formula, chart or columns.",
    "language": "translate, word meaning or grammar.",
    "entertainment": "movie, TV, music, game, celebrity or trivia; not sport.",
    "tech_help": "phone setting, app, Wi-Fi or device.",
    "image_generation": "create or edit an image.",
    "document_generation": "create or edit a PDF, Word or Excel file.",
    "society": "history, politics, government, social issue, ethics or opinion.",
    "spirituality": "religion, festival, ritual, astrology or mythology.",
    "sports": "rules, player, team, tournament, match or training for a sport.",
    "farming": "crop, soil, livestock, crop price or farm scheme.",
    "my_account": "the person's own order, refund, booking, card, leave or account record with a company/employer.",
    "urgent": "immediate risk of losing money or access (stolen card, fraud, hacked/blocked account, scam).",
}

HINGLISH_PERSONAS = [
    "a college student in Delhi",
    "a homemaker in Pune",
    "a small shop owner in Indore",
    "a farmer in Punjab",
    "an auto driver in Chennai",
    "a young professional in Bengaluru",
    "a teacher in Lucknow",
    "a small business owner in Surat",
    "a school student in Jaipur",
    "a nurse in Hyderabad",
    "a delivery partner in Mumbai",
    "a parent of small children in Kolkata",
]

PERSONAS = [
    "a school student",
    "a college student",
    "an office worker",
    "a parent of small children",
    "a retired person",
    "a small shop owner",
    "a software developer",
    "a nurse",
    "a farmer",
    "a teacher",
    "someone looking for a job",
    "a driver",
    "a home cook",
    "a gym regular",
    "a new immigrant",
    "a freelancer",
    "a cricket fan",
    "a football fan",
    "a person planning a wedding",
    "a person who is new to phones",
    "a college student in Delhi",
    "a homemaker in Pune",
    "a small shop owner in Indore",
    "a young professional in Bengaluru",
    "a teacher in Lucknow",
    "a farmer in Punjab",
]

STYLES = [
    "short, like search keywords",
    "mostly lowercase, no punctuation",
    "quick and casual, like a phone chat message",
    "blunt and very short",
    "chatty, with a little background first",
    "full polite sentence",
    "plain simple English by someone who is not fluent",
    "relaxed casual English",
    "hurried, like typing on a phone",
    "normal casual chat style",
]

# Concrete situations per category. Used to seed diverse, specific messages.
SITUATION_BANK = {
    "general": [
        "saying thanks after getting help",
        "greeting the assistant after opening the app",
        "asking how the assistant is doing",
        "saying bye before leaving",
        "thanking for a quick answer",
        "checking what the assistant can do",
        "a friendly hello at the start of a chat",
        "a short goodbye message",
        "saying good morning to the assistant",
        "saying good night before closing the app",
        "thanking the assistant for fixing a mistake",
        "asking whether the assistant is ready to help",
        "starting a new chat just to say hi",
        "telling the assistant that was helpful",
        "saying see you later after a short chat",
        "asking for a quick check-in",
        "thanking the assistant for being patient",
        "a casual hello while taking a break",
        "saying thanks for explaining something simply",
        "wishing the assistant a nice day",
        "asking if the assistant speaks Hindi",
        "a one-line hello after opening the app again",
        "saying sorry for the short message",
        "thanking the assistant for replying fast",
        "a friendly opening before asking a question",
    ],
    "coding": [
        "python sort list error",
        "login button not working on a web page",
        "react state not updating",
        "sql query returns duplicate rows",
        "api request fails with a timeout",
        "css grid overlaps on mobile",
        "git merge conflict confusion",
        "java program prints the wrong result",
    ],
    "math_reasoning": [
        "split a restaurant bill between friends",
        "convert kilometres to miles",
        "solve a simple linear equation",
        "calculate a percentage discount",
        "average marks for five subjects",
        "speed and distance word problem",
        "compound interest for two years",
        "probability of drawing a red card",
    ],
    "concepts": [
        "why the sky changes colour at sunset",
        "how vaccines train the immune system",
        "what inflation means",
        "how batteries store energy",
        "why metals rust",
        "how a rainbow forms",
        "what a stock market crash is",
        "how plant photosynthesis works",
    ],
    "writing": [
        "shorten a long email",
        "make a message sound friendlier",
        "rewrite a wedding invitation",
        "proofread a school essay",
        "change a paragraph to formal tone",
        "fix grammar in a leave note",
        "make a product description clearer",
        "simplify a confusing paragraph",
    ],
    "email_messages": [
        "leave request email to manager",
        "apology email to a customer",
        "email asking school for bus timings",
        "follow-up mail after an interview",
        "thank-you email to a teacher",
        "email to landlord about a repair",
        "request for a day off from work",
        "informal message to a colleague",
    ],
    "file_analysis": [
        "summarise an uploaded lab report",
        "find dates in a scanned bill",
        "explain key points of a meeting transcript",
        "describe a pasted school notice",
        "extract totals from a PDF invoice",
        "review a lengthy policy document",
        "read key clauses in an uploaded contract",
        "summarise a long chat export",
    ],
    "creative": [
        "short poem about monsoon",
        "caption for a food photo",
        "bedtime story about a lazy robot",
        "funny birthday rhyme",
        "shayari about friendship",
        "tagline for a tea shop",
        "song idea for a road trip",
        "plot for a five-minute short film",
    ],
    "ideas": [
        "names for a small bakery",
        "gift ideas for a father",
        "weekend workshop ideas for students",
        "caption ideas for a shop page",
        "startup ideas for a small town",
        "theme ideas for an office party",
        "content ideas for a cooking channel",
        "names for a neighbourhood cricket team",
    ],
    "planning": [
        "morning study routine",
        "packing list for a weekend trip",
        "reminder to pay the electricity bill",
        "moving house checklist",
        "daily workout routine",
        "event checklist for a family function",
        "weekly meal plan",
        "to-do list for a busy workday",
    ],
    "travel": [
        "three-day trip to Jaipur",
        "cheap flights to Goa",
        "visa requirements for Thailand",
        "weekend hill station plan",
        "things to do in Kochi",
        "train route from Mumbai to Udaipur",
        "family trip budget for two days",
        "best time to visit Ladakh",
    ],
    "health": [
        "reduce sugar in daily food",
        "home remedy for a mild cough",
        "beginner workout plan",
        "sleep schedule for night shifts",
        "healthy breakfast ideas",
        "knee pain after running",
        "daily water intake target",
        "skin care routine for dry skin",
    ],
    "personal_finance": [
        "save money on rent",
        "monthly household budget",
        "what is a mutual fund",
        "calculate a loan EMI",
        "build an emergency fund",
        "compare fixed deposit rates",
        "reduce credit card spending",
        "plan savings for a new phone",
    ],
    "business_tax": [
        "invoice format for a small shop",
        "GST registration basics",
        "track small business expenses",
        "late payment follow-up message",
        "quotation for a service job",
        "monthly bookkeeping routine",
        "small business tax checklist",
        "billing dispute with a client",
    ],
    "legal": [
        "tenant security deposit rights",
        "check a rental agreement clause",
        "consumer complaint about a refund",
        "notice for a delayed delivery",
        "worker salary not paid",
        "shop warranty refusal",
        "neighbour boundary dispute",
        "boss not giving a relieving letter",
    ],
    "career": [
        "resume for a data analyst role",
        "switch from teaching to UI design",
        "interview thank-you note",
        "salary discussion with manager",
        "preparing for a first job interview",
        "LinkedIn profile headline",
        "taking a career break",
        "promotion request email",
    ],
    "study": [
        "revision notes on photosynthesis",
        "class 10 maths practice questions",
        "UPSC preliminary exam plan",
        "flashcards for English words",
        "mock test for biology",
        "history timeline revision",
        "thesis outline for a college project",
        "doubt in a physics problem",
    ],
    "shopping": [
        "phone under 20000",
        "compare running shoes",
        "best laptop for college",
        "choose a washing machine",
        "wireless earbuds under budget",
        "gift for a birthday",
        "compare two smartwatches",
        "kitchen mixer for daily use",
    ],
    "latest_info": [
        "today's weather in Delhi",
        "current gold price",
        "live cricket score",
        "new phone launch details",
        "weekend train schedule",
        "recent exam result news",
        "latest fuel prices",
        "recent stock market movement",
    ],
    "food": [
        "paneer recipe for dinner",
        "snack for evening tea",
        "how long to boil rice",
        "substitute for cream in pasta",
        "quick breakfast idea",
        "spicy chutney recipe",
        "biryani recipe for six people",
        "make a cold coffee at home",
    ],
    "personal_support": [
        "feeling lonely after moving to a new city",
        "nervous before an exam",
        "argument with a close friend",
        "grateful for small help",
        "feeling tired and unmotivated",
        "missing family back home",
        "worried about a new job",
        "trying to calm down after a bad day",
    ],
    "data_sheets": [
        "excel formula to total sales",
        "sort a sheet by date",
        "make a monthly budget table",
        "remove duplicates in a spreadsheet",
        "join two columns in Excel",
        "create a chart for expenses",
        "google sheets formula for marks",
        "conditional formatting for stock",
    ],
    "language": [
        "meaning of a difficult English word",
        "translate a sentence to Hindi",
        "fix grammar in a paragraph",
        "improve English pronunciation",
        "use a word in a sentence",
        "difference between two similar words",
        "polish a short translation",
        "explain an English idiom",
    ],
    "entertainment": [
        "movie suggestions for the weekend",
        "who sang a popular song",
        "summary of a series episode",
        "best games for a phone",
        "recommend a comedy film",
        "lyrics of an old song",
        "trivia about a film",
        "podcast suggestions for a trip",
    ],
    "tech_help": [
        "phone battery draining fast",
        "wifi not connecting",
        "phone storage full",
        "app keeps closing",
        "laptop bluetooth not working",
        "screen brightness changes by itself",
        "move data to a new phone",
        "forgot the screen lock pattern",
    ],
    "image_generation": [
        "poster for a yoga class",
        "logo for a small bakery",
        "photo in watercolour style",
        "edit a photo background",
        "birthday invitation design",
        "wallpaper with a foggy forest",
        "thumbnail for a cooking video",
        "book cover idea for a short story",
    ],
    "document_generation": [
        "create a PDF certificate",
        "make a Word file of event rules",
        "PowerPoint outline for a school project",
        "Excel stock sheet for a shop",
        "brochure for a yoga studio",
        "invoice template for a freelancer",
        "joining letter for a new employee",
        "rental agreement draft",
    ],
    "society": [
        "impact of a new metro line",
        "history of a local festival",
        "why a policy changed",
        "debate on public transport",
        "role of local government",
        "effect of social media on young people",
        "history of a famous protest",
        "how a neighbourhood committee works",
    ],
    "spirituality": [
        "meaning of a festival ritual",
        "story behind a ritual",
        "explain a mantra meaning",
        "significance of a festival custom",
        "how astrology signs work",
        "story from mythology",
        "why a festival is celebrated",
        "meaning of a traditional prayer",
    ],
    "sports": [
        "rules of kabaddi",
        "how to improve a football pass",
        "how the cricket world cup format works",
        "basic badminton practice drills",
        "how to choose a tennis racket",
        "how to train for a 5k run",
        "offside rule in football",
        "practice drills for batting",
    ],
    "farming": [
        "best crop for summer",
        "organic fertilizer for vegetables",
        "crop price today",
        "cattle feed schedule",
        "pest problem in tomato plants",
        "irrigation timing for wheat",
        "government farming scheme",
        "store onions after harvest",
    ],
    "my_account": [
        "order status for a delivery",
        "leave balance at work",
        "check credit card due date",
        "cancel a subscription",
        "rewards points balance",
        "update a saved address",
        "check a refund status",
        "download last month's payslip",
    ],
    "urgent": [
        "card blocked after a fraud",
        "UPI PIN shared with a stranger",
        "account hacked",
        "phone stolen with bank apps",
        "money debited twice from a wallet",
        "SIM stopped working after a scam call",
        "email account is locked",
        "unauthorised transfer from a bank account",
    ],
}

# Mandatory action semantics: the writer must not drift to another action class.
ACTION_MANDATES = {
    "find": (
        "Ask for a specific fact, price, live value, date, place, meaning, or the person's own "
        "record/status. This is a lookup, not an explanation, calculation, or new artifact."
    ),
    "explain": (
        "Ask to teach how or why something works, or what a concept/term is. This is an explanation, "
        "not a lookup, calculation, or new artifact."
    ),
    "create": (
        "Ask the assistant to make something new (text, code, plan, image, file, table, quiz). "
        "Do not ask to change something that already exists."
    ),
    "edit": (
        "Ask to change an existing piece of text/artifact (shorten, rewrite, expand, translate, "
        "change tone, fix wording), using a change verb like shorten/rewrite/edit/translate (avoid "
        "'make'). Refer to the existing thing or the previous message; do not ask for something brand new."
    ),
    "summarize": (
        "Ask to summarise, extract or report on material that is provided or clearly referred to in "
        "the message (a report, note, file, article, list). Do not just ask for a fact or concept."
    ),
    "fix": (
        "Describe something broken, an error, a bug, pain or a problem that needs solving. "
        "Do not just ask for general advice or tips."
    ),
    "suggest": (
        "Ask for a recommendation, comparison, ideas, options, opinions or tips. "
        "Do not ask for a factual lookup, explanation or exact calculation."
    ),
    "solve": (
        "Ask to work out an exact answer: a sum, conversion, equation, percentage or puzzle."
    ),
    "do": (
        "Ask the assistant to carry out a real-world or phone task (remind, book, cancel, play, call, "
        "set, order). Not to create content."
    ),
    "none": (
        "Ask for nothing: a greeting, thanks, goodbye or a feeling shared with no request."
    ),
}

# Extra cue phrases per action for the writer prompt (not rigid templates).
ACTION_CUES = {
    "find": [
        "ask where something is, what it costs today, or a fact/date/meaning",
        "ask for their own order, refund, balance or booking status",
    ],
    "explain": [
        "ask how or why something works",
        "ask what a concept or term means in simple words",
    ],
    "create": [
        "ask to write, make, design or generate something new",
        "ask for code, an email, a plan, a poster, a table or a file",
    ],
    "edit": [
        "ask to change something that already exists: shorten, expand, rewrite, translate, fix tone",
        "ask to make text/art simpler or friendlier",
    ],
    "summarize": [
        "ask to summarise, read, extract or report on provided material",
        "ask what an uploaded file, screenshot or pasted text says",
    ],
    "fix": [
        "describe a broken thing, error, bug, pain or problem that needs solving",
        "ask what to do about something that is not working",
    ],
    "suggest": [
        "ask for a recommendation, comparison, ideas, options or tips",
        "ask which one is better or for the best X under a budget",
    ],
    "solve": [
        "ask to calculate an exact answer, conversion or puzzle",
        "ask to solve a sum, percentage, equation or probability",
    ],
    "do": [
        "ask to carry out a real-world or phone task: remind, book, cancel, play, call, set",
        "ask to go ahead and actually do something",
    ],
    "none": [
        "a greeting, thanks, goodbye or small talk",
        "share a feeling without asking for anything",
    ],
}

# Files whose messages must never be copied or nearly copied by synthetic output.
EXAM_FILES = [
    "v2/label/reserved.jsonl",
    "v2/label/gold_test.jsonl",
    "v2/label/gold_check.jsonl",
    "v2/test3/queries.jsonl",
    "v2/exam_followup/gold.jsonl",
    "v2/check100/queries.jsonl",
]

# Categories where emoji/fillers are kept rare or skipped in the surface layer.
SERIOUS_CATEGORIES = {"urgent", "health", "legal", "personal_support"}

# Extra situations used for vague/unclear rows across categories. These keep
# the ambiguous kind from falling back to the same handful of concrete prompts.
UNCLEAR_SITUATIONS = [
    "a vague request with very little context",
    "the user is not sure what they actually need",
    "a confusing message that needs clarification",
    "a half-formed question sent while in a hurry",
    "the user hints at a problem without naming the exact task",
    "a short unclear follow-up with missing details",
    "the user asks for help but leaves the goal ambiguous",
    "a jumbled request typed quickly on a phone",
    "the user mentions a topic and trails off before asking",
    "an incomplete request with no clear action yet",
    "the user is unsure which category their question belongs to",
    "a few words about a problem with no concrete detail",
]
