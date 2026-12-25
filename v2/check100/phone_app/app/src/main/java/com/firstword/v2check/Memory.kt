package com.firstword.v2check

/** What the user sees after the memory was applied. [about] is the subject of the conversation. */
class Remembered(val category: String, val about: String, val line: String, val fromMemory: Boolean)

/** Mirrors firstword/v2/memory.py rule for rule. RAM only: make a new one for every chat. */
class Memory(private val v2: Answerer) {
    var category: String? = null; private set
    var topic = ""; private set
    private var at: Double? = null

    /** The message the model may look back at. A greeting does not replace it, and an urgent message clears it. */
    var previous: String? = null; private set

    fun clear() { category = null; topic = ""; at = null; previous = null }

    /** Forgets everything after a long quiet time. */
    fun expire(now: Double) { at?.let { if (now - it > IDLE_SECONDS) clear() } }

    /** [now] is in seconds, from a clock that never goes back (SystemClock.elapsedRealtime). */
    fun apply(a: Answer, now: Double, text: String? = null, looked: Boolean = false): Remembered {
        expire(now)
        at = now
        val asIs = Remembered(a.category, a.topic, a.line, false)
        val sure = a.confidence >= v2.categoryCutoff
        if (a.category == "urgent" && sure) { category = null; topic = ""; previous = null; return asIs }
        if (a.kind != "greeting") previous = text
        if (a.kind == "topic") { category = if (sure) a.category else "general"; topic = a.topic; return asIs }
        if (a.kind != "follow_up" || category == null) return asIs
        // After looking back, the model's own category already fits the chat, so it counts sooner.
        val own = a.confidence >= (if (looked) v2.categoryCutoff else v2.sureCutoff) && a.category != "urgent" && (looked || a.category != "general")
        if (own && a.category != "general") category = a.category
        val now2 = if (own) a.category else category!!; val about = topic.ifEmpty { a.topic }
        return Remembered(now2, about, v2.lineFor(now2, about), true)
    }

    companion object { const val IDLE_SECONDS = 30 * 60 }
}
