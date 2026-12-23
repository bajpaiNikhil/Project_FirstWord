package com.firstword.app.ui

import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontSynthesis
import androidx.compose.ui.text.font.FontWeight
import org.junit.Assert.assertEquals
import org.junit.Test

class FontLadderTest {
    private val finished = TextStyle(fontWeight = FontWeight(839))

    /** Asking for a heavy weight with a light cut makes Android draw a fake bold. */
    @Test fun `every step is drawn at its own weight`() {
        for (step in fontLadder()) {
            val style = finished.at(step)
            assertEquals(FontWeight(step.axes.weight.toInt()), style.fontWeight)
            assertEquals(step.family, style.fontFamily)
            assertEquals(FontSynthesis.None, style.fontSynthesis)
        }
    }

    @Test fun `steps run from thinnest to heaviest`() {
        val weights = fontLadder().map { it.axes.weight }
        assertEquals(12, weights.size)
        assertEquals(weights.sorted(), weights)
        assertEquals(100f to 900f, weights.first() to weights.last())
    }
}
