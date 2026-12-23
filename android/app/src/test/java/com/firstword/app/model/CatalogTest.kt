package com.firstword.app.model

import org.junit.Assert.assertEquals
import org.junit.Test

class CatalogTest {
    @Test fun `reads the exported catalog`() {
        val c = parseCatalog(Exported.catalogJson)
        assertEquals(24, c.groups.size)
        assertEquals(0.77f, c.cutoff)
        assertEquals(64, c.maxTokens)
        assertEquals("fallback", c.groups[c.fallback].key)
        assertEquals(listOf("urgent_security", "card_trouble"), c.groups.filter { it.urgent }.map { it.key })
    }
}
