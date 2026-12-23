"""Text helpers shared by the leakage test and the cleaner."""
import re

def norm(t: str) -> str:
    t = t.lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", t).strip()

def ngrams3(t: str) -> frozenset:
    t = norm(t)
    return frozenset(t[i:i + 3] for i in range(max(len(t) - 2, 1)))

def jaccard(a, b) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def simple_form(t: str) -> str:
    """Same clean-up for every student, every data set and every input message (also in production):
    lowercase, curly quotes to straight, drop punctuation except apostrophes inside words, one space between words."""
    t = norm(t)
    t = re.sub(r"[^\w\s']", " ", t)
    t = re.sub(r"(?<!\w)'|'(?!\w)", " ", t)
    return re.sub(r"\s+", " ", t).strip()
