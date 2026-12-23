package com.firstword.app.model

import java.text.Normalizer
import java.util.Locale

/** BERT's lowercase WordPiece tokenizer, for text that has already been through [cleanText]. */
class WordPiece(vocab: List<String>, private val maxTokens: Int) {
    private val ids = HashMap<String, Long>(vocab.size * 2).apply { vocab.forEachIndexed { i, t -> put(t, i.toLong()) } }
    private val unknown = ids.getValue("[UNK]")
    private val start = ids.getValue("[CLS]")
    private val end = ids.getValue("[SEP]")

    fun encode(cleaned: String): LongArray {
        val pieces = ArrayList<Long>(maxTokens)
        pieces += start
        for (word in words(cleaned)) {
            if (pieces.size >= maxTokens - 1) break
            addPieces(word, pieces)
        }
        while (pieces.size > maxTokens - 1) pieces.removeAt(pieces.lastIndex)
        pieces += end
        return pieces.toLongArray()
    }

    /** Lowercase, drop accents, and split on spaces, punctuation and around every CJK character. */
    private fun words(text: String): List<String> {
        val plain = Normalizer.normalize(text, Normalizer.Form.NFD).lowercase(Locale.ROOT)
        val out = ArrayList<String>()
        val word = StringBuilder()
        fun flush() { if (word.isNotEmpty()) { out += word.toString(); word.clear() } }
        for (c in plain.codePoints().toArray()) when {
            Character.getType(c) == Character.NON_SPACING_MARK.toInt() -> Unit
            Character.isWhitespace(c) -> flush()
            c == '\''.code || c == '_'.code || isCjk(c) -> { flush(); out += String(Character.toChars(c)) }
            else -> word.appendCodePoint(c)
        }
        flush()
        return out
    }

    /** Greedy: the longest known piece first. A word with any unknown part becomes one [UNK]. */
    private fun addPieces(word: String, pieces: MutableList<Long>) {
        val length = word.codePointCount(0, word.length)
        if (length > MAX_WORD) { pieces += unknown; return }
        val found = ArrayList<Long>()
        var from = 0
        while (from < word.length) {
            var to = word.length
            var id: Long? = null
            while (to > from) {
                id = ids[if (from == 0) word.substring(0, to) else "##" + word.substring(from, to)]
                if (id != null) break
                to = word.offsetByCodePoints(to, -1)
            }
            if (id == null) { pieces += unknown; return }
            found += id
            from = to
        }
        pieces += found
    }

    private fun isCjk(c: Int) = c in 0x4E00..0x9FFF || c in 0x3400..0x4DBF || c in 0x20000..0x2A6DF ||
        c in 0x2A700..0x2B73F || c in 0x2B740..0x2B81F || c in 0x2B820..0x2CEAF || c in 0xF900..0xFAFF || c in 0x2F800..0x2FA1F

    private companion object { const val MAX_WORD = 100 }
}
