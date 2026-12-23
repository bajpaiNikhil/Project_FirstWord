package com.firstword.app.ui

import androidx.test.platform.app.InstrumentationRegistry
import com.firstword.app.chat.categoryFor
import com.firstword.app.model.ModelStore
import org.junit.Assert.assertEquals
import org.junit.Test

/** The examples promise something: three the real model names, and one it honestly cannot place. */
class ExamplesTest {
    @Test fun theRealModelAnswersTheExamplesAsPromised() {
        val (catalog, classifier) = ModelStore(InstrumentationRegistry.getInstrumentation().targetContext).load()
        val labels = classifier.use { c -> EXAMPLES.map { categoryFor(c.classify(it), catalog).label } }
        assertEquals(listOf("Urgent security", "Leave", "Food info", "No clear match"), labels)
    }
}
