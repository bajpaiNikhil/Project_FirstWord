package com.firstword.app.model

import org.junit.Assert.assertEquals
import org.junit.Test

class TextCleanerTest {
    @Test fun `cleans every parity row like Python`() {
        val wrong = Exported.rows.filter { cleanText(it.text) != it.cleaned }
            .map { "${it.text.take(50)} -> ${cleanText(it.text).take(50)} | Python: ${it.cleaned.take(50)}" }
        assertEquals(emptyList<String>(), wrong)
    }

    @Test fun `nothing is left of emoji, punctuation or spaces`() {
        for (t in listOf("🙂🙂", "?!", " ", "")) assertEquals("", cleanText(t))
    }
}
