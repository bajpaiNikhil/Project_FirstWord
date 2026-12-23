package com.firstword.app.model

import org.junit.Assert.assertEquals
import org.junit.Test

class WordPieceTest {
    private val wordPiece = WordPiece(Exported.vocab, 64)

    @Test fun `encodes every parity row like Python`() {
        val wrong = Exported.rows.filter { wordPiece.encode(it.cleaned).toList() != it.ids }
            .map { "${it.cleaned.take(50)} -> ${wordPiece.encode(it.cleaned).take(12)} | Python: ${it.ids.take(12)}" }
        assertEquals(emptyList<String>(), wrong)
    }

    @Test fun `long messages stop at 64 tokens`() {
        assertEquals(64, wordPiece.encode("word ".repeat(5000).trim()).size)
    }
}
