package com.firstword.app.model

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.ln

class DecisionTest {
    private val catalog = parseCatalog(Exported.catalogJson)

    /** Scores that softmax to [p] for [group], with the rest shared equally. */
    private fun scores(group: Int, p: Double) =
        FloatArray(24) { ln(if (it == group) p else (1 - p) / 23).toFloat() }

    @Test fun `picks the top group and its share`() {
        val (group, confidence, _) = decide(scores(7, 0.97), catalog)
        assertEquals(7, group)
        assertEquals(0.97f, confidence, 1e-4f)
    }

    @Test fun `just above the cutoff is specific`() = assertTrue(decide(scores(3, 0.7701), catalog).third)

    @Test fun `just below the cutoff is not specific`() = assertFalse(decide(scores(3, 0.7699), catalog).third)

    @Test fun `exactly at the cutoff is specific`() {
        val (_, confidence, _) = decide(scores(3, 0.8), catalog)
        assertTrue(decide(scores(3, 0.8), catalog.copy(cutoff = confidence)).third)
    }

    @Test fun `fallback is never specific`() = assertFalse(decide(scores(catalog.fallback, 0.96), catalog).third)
}
