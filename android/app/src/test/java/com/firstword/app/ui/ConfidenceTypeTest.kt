package com.firstword.app.ui

import com.firstword.app.chat.Category
import com.firstword.app.chat.Tone
import org.junit.Assert.assertEquals
import org.junit.Test

class ConfidenceTypeTest {
    private fun check(confidence: Float, weight: Float, width: Float) {
        assertEquals(weight, axesFor(confidence).weight, 0.1f)
        assertEquals(width, axesFor(confidence).width, 0.1f)
    }

    @Test fun `certain is heavy and wide`() = check(1f, 900f, 125f)
    @Test fun `unsure is thin and narrow`() { check(0.30f, 180f, 45f); check(0.10f, 180f, 45f) }
    @Test fun `in between follows the curve`() = check(0.97f, 839.6f, 118.3f)

    @Test fun `percentages round down`() {
        assertEquals("97% sure", percentText(0.97f))
        assertEquals("76% sure", percentText(0.769f))
        assertEquals("77% sure", percentText(0.77f))
        assertEquals("99% sure", percentText(0.999f))
        assertEquals("99% sure", percentText(1f))
    }

    @Test fun `an unsure guess says how sure it had to be`() {
        assertEquals("72%, needs 77%", certaintyText(Category("No clear match", Tone.MUTED, 0.727f, needed = 0.77f)))
        assertEquals("76%, needs 77%", certaintyText(Category("No clear match", Tone.MUTED, 0.7699f, needed = 0.77f)))
        assertEquals("96% sure", certaintyText(Category("Something else", Tone.MUTED, 0.96f)))
    }

    @Test fun `time has one decimal`() = assertEquals("3.2 ms", timeText(3.24))
}
