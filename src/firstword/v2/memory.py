"""Running memory, outside the model. It is only used when the model says a message is a follow_up. The app must follow the same rules.
  topic      replaces what is remembered (an urgent message clears it: urgency is never carried forward)
  follow_up  takes category and topic from memory; its own category wins only when the model is very sure of it
  greeting, unclear   change nothing
The previous message is kept too, so the model can look back at it (pair.py). A greeting does not replace it, and an urgent message clears it.
Kept in RAM only. It is emptied by a new chat, by closing the app, or after 30 quiet minutes."""
from firstword.v2.decode import CATEGORY_CUTOFF, SURE_CUTOFF, fill
from firstword.v2.labels import LINES

IDLE_SECONDS = 30 * 60

class Memory:
    def __init__(self): self.clear()
    def clear(self): self.category, self.topic, self.at, self.previous = None, "", None, None
    def expire(self, now):
        if self.at is not None and now - self.at > IDLE_SECONDS: self.clear()

    def apply(self, answer, now, text=None, looked=False):
        """answer: what decode.decide returned. now: seconds from a clock that never goes back. Returns the answer with `about` and `from_memory` added.
        text: the message, kept as `previous` for the next one. looked: the model saw the previous message, so its category already fits the chat."""
        self.expire(now)
        self.at = now; a = {**answer, "about": answer["topic"], "from_memory": False}; c, sure = a["category"], a["confidence"] >= CATEGORY_CUTOFF
        if c == "urgent" and sure: self.category, self.topic, self.previous = None, "", None; return a
        if a["kind"] != "greeting": self.previous = text
        if a["kind"] == "topic": self.category, self.topic = c if sure else "general", a["topic"]; return a
        if a["kind"] != "follow_up" or self.category is None: return a
        own = a["confidence"] >= (CATEGORY_CUTOFF if looked else SURE_CUTOFF) and c != "urgent" and (looked or c != "general")
        if own and c != "general": self.category = c
        a.update(category=c if own else self.category, about=self.topic or a["topic"], from_memory=True)
        a["line"] = LINES["general"][0] if a["category"] == "general" else fill(a["category"], a["about"]); return a
