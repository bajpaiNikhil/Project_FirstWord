package com.firstword.v2check

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Before
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class ChatTest {
    private val main = StandardTestDispatcher()
    private var now = 0.0

    private object Fake : Answerer {
        override val categoryCutoff = .5
        override val sureCutoff = .8
        override val settledAt = .95
        override fun answer(text: String, previous: String) = Answer("food", .6, "follow_up", "none", "", "after $previous", emptyList(), 1.0)
        override fun lineFor(category: String, about: String) = "$category: $about"
        override fun answer(text: String): Answer {
            fun a(category: String, c: Double, kind: String, topic: String = "") = Answer(category, c, kind, "none", topic, "own line", emptyList(), 1.0)
            return when (text) {
                "poem" -> a("creative", .9, "topic", "poem about rain"); "goa" -> a("travel", .9, "topic", "trip to goa"); "stolen" -> a("urgent", .9, "topic", "card")
                "thanks" -> a("general", .9, "greeting"); "vague" -> a("general", .9, "unclear"); "boom" -> error("broken"); "hmm" -> Answer("general", .3, "topic", "none", "", "alone", emptyList(), 1.0, settled = .4)
                 else -> a("writing", .4, "follow_up")
            }
        }
    }

    @Before fun before() = Dispatchers.setMain(main)
    @After fun after() = Dispatchers.resetMain()

    private fun chat(vararg messages: String, then: kotlinx.coroutines.test.TestScope.(ChatViewModel) -> Unit) = runTest(main) {
        val vm = ChatViewModel({ Fake }, main) { now }
        for (m in messages) { vm.onSend(m); runCurrent() }
        then(vm); vm.newChat(); runCurrent()
    }

    @Test fun `a follow-up uses the subject and is joined to it`() = chat("poem", "shorter") { vm ->
        val s = vm.state.value
        assertEquals("creative: poem about rain", s.turns[1].reply!!.line); assertEquals("own line", s.turns[1].reply!!.without); assertEquals("poem about rain", s.remembering)
        assertEquals(listOf(Link(false, true), Link(true, false)), threads(s.turns))
    }

    @Test fun `the thread passes a greeting and stops at a new subject`() = chat("poem", "thanks", "shorter", "goa") { vm ->
        assertEquals(listOf(Link(false, true), Link(true, true), Link(true, false), Link(false, false)), threads(vm.state.value.turns))
        assertEquals("trip to goa", vm.state.value.remembering)
    }

    @Test fun `urgent is not remembered`() = chat("poem", "stolen", "shorter") { vm -> assertNull(vm.state.value.remembering); assertNull(vm.state.value.turns[2].from); assertNull(vm.state.value.turns[2].reply!!.without) }

    @Test fun `forget keeps the messages but not the subject`() = chat("poem") { vm ->
        vm.forget(); vm.onSend("shorter"); runCurrent()
        assertEquals(2, vm.state.value.turns.size); assertNull(vm.state.value.turns[1].from)
    }

    @Test fun `new chat drops an answer that arrives late`() = chat("poem") { vm ->
        vm.onSend("goa"); vm.newChat(); runCurrent()
        assertEquals(0, vm.state.value.turns.size); assertNull(vm.state.value.remembering)
    }

    @Test fun `thirty quiet minutes empty the memory`() = chat("poem") { vm ->
        now = Memory.IDLE_SECONDS + 1.0; vm.expire(); assertNull(vm.state.value.remembering); assertEquals(1, vm.state.value.turns.size)
    }

    @Test fun `the category appears after a pause and goes when typing goes on`() = chat { vm ->
        vm.onDraftChange("poem"); advanceTimeBy(PAUSE_MILLIS - 1); runCurrent(); assertNull(vm.state.value.named)
        advanceTimeBy(2); runCurrent(); assertEquals("creative", vm.state.value.named!!.label); vm.onDraftChange("poem x"); assertNull(vm.state.value.named)
    }

    @Test fun `an unsettled message looks back and uses the category it finds`() = chat("poem", "thanks", "hmm") { vm ->
        val r = vm.state.value.turns[2].reply!!
        assertEquals("food: poem about rain", r.line); assertEquals("alone", r.without); assertEquals("poem about rain", vm.state.value.remembering)
    }

    @Test fun `after forget or an urgent message there is nothing to look back at`() = chat("poem") { vm ->
        vm.forget(); vm.onSend("hmm"); runCurrent(); assertEquals("alone", vm.state.value.turns[1].reply!!.line)
        vm.onSend("stolen"); vm.onSend("hmm"); runCurrent(); assertEquals("alone", vm.state.value.turns[3].reply!!.line)
    }

    @Test fun `a broken model says so`() = chat("boom") { vm -> assertEquals(true, vm.state.value.failed); assertEquals(false, vm.state.value.canSend) }
}
