package com.firstword.app.model

import java.util.Locale

/**
 * The same clean-up as Python's `text.simple_form`. Written without regular expressions, because `\w` means
 * different things in Python, desktop Java and Android.
 */
fun cleanText(raw: String): String {
    val text = raw.lowercase(Locale.ROOT).codePoints().toArray()
    val out = StringBuilder(text.size)
    var gap = false
    for (i in text.indices) {
        val c = text[i]
        val keep = isWord(c) ||
            (isApostrophe(c) && i > 0 && isWord(text[i - 1]) && i + 1 < text.size && isWord(text[i + 1]))
        if (!keep) { gap = true; continue }
        if (gap && out.isNotEmpty()) out.append(' ')
        gap = false
        out.appendCodePoint(if (isApostrophe(c)) '\''.code else c)
    }
    return out.toString()
}

private fun isApostrophe(c: Int) = c == '\''.code || c == 0x2019 || c == 0x2018

/** Python's `\w`: letters, numbers of any kind, underscore. Combining marks are not included. */
private fun isWord(c: Int): Boolean = c == '_'.code || when (Character.getType(c).toByte()) {
    Character.UPPERCASE_LETTER, Character.LOWERCASE_LETTER, Character.TITLECASE_LETTER,
    Character.MODIFIER_LETTER, Character.OTHER_LETTER,
    Character.DECIMAL_DIGIT_NUMBER, Character.LETTER_NUMBER, Character.OTHER_NUMBER -> true
    else -> false
}
