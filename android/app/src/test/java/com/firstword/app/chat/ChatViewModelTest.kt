package com.firstword.app.chat

import com.firstword.app.model.Catalog
import com.firstword.app.model.Classifier
import com.firstword.app.model.Exported
import com.firstword.app.model.Prediction
import com.firstword.app.model.cleanText
import com.firstword.app.model.parseCatalog
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.Runnable
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import kotlin.coroutines.CoroutineContext

@OptIn(ExperimentalCoroutinesApi::class)
class ChatViewModelTest {
    private val main = StandardTestDispatcher()
    private val catalog: Catalog = parseCatalog(Exported.catalogJson)
    private val urgent = catalog.groups.indexOfFirst { it.key == "urgent_security" }
    private val leave = catalog.groups.indexOfFirst { it.key == "leave" }

    /** Knows three words. Anything else gets an unsure answer. Remembers what it was asked. */
    private inner class FakeClassifier : Classifier, AutoCloseable {
        val runs = ArrayList<String>()
        var closed = false
        override fun classify(raw: String): Prediction {
            val cleaned = cleanText(raw)
            check(cleaned.isNotEmpty())
            runs += cleaned
            if ("crash" in cleaned) error("model broke")
            return when {
                "card" in cleaned -> Prediction(cleaned, urgent, 0.96f, true, 3.2)
                "leave" in cleaned -> Prediction(cleaned, leave, 0.97f, true, 3.2)
                "score" in cleaned -> Prediction(cleaned, catalog.fallback, 0.96f, false, 3.2)
                else -> Prediction(cleaned, leave, 0.32f, false, 3.2)
            }
        }
        override fun close() { closed = true }
    }

    /** A background thread on which every job takes [millis] of virtual time. */
    private class SlowWorker(private val scope: CoroutineScope, var millis: Long) : CoroutineDispatcher() {
        override fun dispatch(context: CoroutineContext, block: Runnable) {
            scope.launch { delay(millis); block.run() }
        }
    }

    private val fake = FakeClassifier()
    private lateinit var worker: SlowWorker

    @Before fun setUp() = Dispatchers.setMain(main)
    @After fun tearDown() = Dispatchers.resetMain()

    private fun chat(speed: Long = 5, load: () -> Classifier = { fake }, body: suspend TestScope.(ChatViewModel) -> Unit) =
        runTest(main) {
            worker = SlowWorker(backgroundScope, 5)
            val vm = ChatViewModel({ catalog to load() }, worker)
            advanceTimeBy(6); runCurrent()
            worker.millis = speed
            body(vm)
        }

    private fun TestScope.wait(millis: Long) { advanceTimeBy(millis); runCurrent() }
    private val ChatViewModel.now get() = state.value
    private fun opener(group: Int, n: Int) = catalog.groups[group].openers[n]

    @Test fun `category appears after 500 ms without typing`() = chat { vm ->
        vm.onDraftChange("i lost my card")
        wait(499); assertNull(vm.now.category)
        wait(1); assertEquals(Category("Urgent security", Tone.URGENT, 0.96f), vm.now.category)
    }

    @Test fun `typing again hides the category and restarts the pause`() = chat { vm ->
        vm.onDraftChange("i lost my card"); wait(500); assertNotNull(vm.now.category)
        vm.onDraftChange("i lost my card at"); runCurrent(); assertNull(vm.now.category)
        wait(499); assertNull(vm.now.category)
        wait(1); assertNotNull(vm.now.category)
    }

    @Test fun `spaces, full stops and capitals change nothing`() = chat { vm ->
        vm.onDraftChange("i lost my card"); wait(500)
        for (same in listOf("i lost my card ", "i lost my card.", "I lost my card. ")) {
            vm.onDraftChange(same); runCurrent()
            assertNotNull(same, vm.now.category)
        }
        assertEquals(listOf("i lost my card"), fake.runs)
    }

    @Test fun `an unsure result shows nothing on a pause`() = chat { vm ->
        vm.onDraftChange("write a poem"); wait(2000); assertNull(vm.now.category)
        vm.onDraftChange("who won the score"); wait(2000); assertNull(vm.now.category)
    }

    @Test fun `a slow result appears when it is ready`() = chat(speed = 800) { vm ->
        vm.onDraftChange("i lost my card")
        wait(799); assertNull(vm.now.category)
        wait(1); assertNotNull(vm.now.category)
    }

    @Test fun `a slow result for old text never appears`() = chat(speed = 800) { vm ->
        vm.onDraftChange("i lost my card"); wait(400)
        vm.onDraftChange("i lost my deck"); wait(500)
        assertEquals(listOf("i lost my card"), fake.runs)
        assertNull(vm.now.category)
    }

    @Test fun `many edits during one run cause one more run on the newest text`() = chat(speed = 100) { vm ->
        for (t in listOf("i", "i lost", "i lost my", "i lost my card")) { vm.onDraftChange(t); wait(10) }
        wait(1000)
        assertEquals(listOf("i", "i lost my card"), fake.runs)
    }

    @Test fun `send uses the result that is already there`() = chat { vm ->
        vm.onDraftChange("i lost my card"); wait(100)
        vm.onSend("i lost my card. ")
        val turn = vm.now.turns.single()
        assertEquals("i lost my card.", turn.text)
        assertEquals(opener(urgent, 0), turn.reply?.opener)
        assertEquals(3.2, turn.reply!!.millis, 0.0)
        assertEquals(1, fake.runs.size)
        assertNull(vm.now.category)
        assertFalse(vm.now.canSend)
    }

    @Test fun `paste then instant send waits for the full text`() = chat(speed = 40) { vm ->
        vm.onDraftChange("i lost my card"); vm.onSend("i lost my card"); runCurrent()
        assertEquals("i lost my card", vm.now.turns.single().text)
        assertNull(vm.now.turns.single().reply)
        wait(80); assertEquals("Urgent security", vm.now.turns.single().reply?.category?.label)
    }

    @Test fun `two quick sends get their own openers in order`() = chat(speed = 40) { vm ->
        vm.onSend("i lost my card"); vm.onSend("how much leave"); runCurrent()
        wait(40); assertEquals(listOf(true, false), vm.now.turns.map { it.reply != null })
        wait(40)
        assertEquals(listOf("Urgent security", "Leave"), vm.now.turns.map { it.reply?.category?.label })
        assertEquals(2, vm.now.turns.map { it.id }.toSet().size)
    }

    @Test fun `a message sent while loading is answered after loading`() = runTest(main) {
        worker = SlowWorker(backgroundScope, 1000)
        val vm = ChatViewModel({ catalog to fake }, worker)
        vm.onDraftChange("i lost my card"); runCurrent()
        assertEquals(ModelStatus.LOADING, vm.now.status)
        assertTrue(vm.now.canSend)
        vm.onSend("i lost my card"); wait(500)
        assertNull(vm.now.turns.single().reply)
        wait(2000)
        assertEquals(ModelStatus.READY, vm.now.status)
        assertNotNull(vm.now.turns.single().reply)
    }

    @Test fun `a failed load is reported and blocks sending`() = chat(load = { error("no model") }) { vm ->
        assertEquals(ModelStatus.FAILED, vm.now.status)
        vm.onDraftChange("i lost my card"); vm.onSend("i lost my card"); wait(1000)
        assertFalse(vm.now.canSend)
        assertTrue(vm.now.turns.isEmpty())
    }

    @Test fun `a model that breaks later is reported and does not crash`() = chat { vm ->
        vm.onDraftChange("crash"); wait(1000)
        assertEquals(ModelStatus.FAILED, vm.now.status)
        assertFalse(vm.now.canSend)
    }

    @Test fun `text with nothing to classify cannot be sent`() = chat { vm ->
        for (t in listOf("🙂", "", "  ", "?!")) {
            vm.onDraftChange(t); vm.onSend(t); wait(600)
            assertFalse(t, vm.now.canSend)
        }
        assertTrue(vm.now.turns.isEmpty())
        assertTrue(fake.runs.isEmpty())
    }

    @Test fun `openers rotate within a group`() = chat { vm ->
        repeat(5) { vm.onSend("card $it"); wait(20) }
        assertEquals(listOf(0, 1, 2, 3, 0).map { opener(urgent, it) }, vm.now.turns.map { it.reply?.opener })
    }

    @Test fun `unsure replies rotate through the fallback openers`() = chat { vm ->
        for (t in listOf("write a poem", "who won the score", "sing")) { vm.onSend(t); wait(20) }
        assertEquals(listOf(0, 1, 2).map { opener(catalog.fallback, it) }, vm.now.turns.map { it.reply?.opener })
        assertEquals(listOf("No clear match", "Something else", "No clear match"), vm.now.turns.map { it.reply?.category?.label })
    }

    @Test fun `closing the chat closes the model`() = chat { vm ->
        vm.onDraftChange("i lost my card"); wait(100)
        androidx.lifecycle.ViewModelStore().apply { put("chat", vm) }.clear()
        wait(100); assertTrue(fake.closed)
    }

    @Test fun `names and tones`() {
        fun of(group: Int, confidence: Float, specific: Boolean) =
            categoryFor(Prediction("x", group, confidence, specific, 1.0), catalog)
        assertEquals(Category("Urgent security", Tone.URGENT, 0.96f), of(urgent, 0.96f, true))
        assertEquals(Category("Leave", Tone.NORMAL, 0.97f), of(leave, 0.97f, true))
        assertEquals(Category("No clear match", Tone.MUTED, 0.5f, needed = 0.77f), of(urgent, 0.5f, false))
        assertEquals(Category("Something else", Tone.MUTED, 0.96f), of(catalog.fallback, 0.96f, false))
        assertEquals(Category("No clear match", Tone.MUTED, 0.5f, needed = 0.77f), of(catalog.fallback, 0.5f, false))
    }
}
