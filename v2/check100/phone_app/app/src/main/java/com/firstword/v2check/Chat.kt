package com.firstword.v2check

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

const val PAUSE_MILLIS = 500L

/** [needed] is set when the model was not sure enough. */
data class Named(val label: String, val confidence: Double, val urgent: Boolean = false, val needed: Double? = null)

/** [without] is what the app would have said with no memory. It is null when memory was not used. */
data class Reply(val line: String, val named: Named, val action: String, val without: String?)

/** [from] is the message whose subject this one uses. [reply] is null until the model has read it. */
data class Turn(val id: Long, val text: String, val reply: Reply? = null, val from: Long? = null)

data class ChatState(
    val turns: List<Turn> = emptyList(),
    val named: Named? = null,
    val remembering: String? = null,
    val canSend: Boolean = false,
    val failed: Boolean = false,
)

/** Which turns the blue line passes through: [above] joins a turn to the one before it, [below] to the one after. */
data class Link(val above: Boolean, val below: Boolean)

fun threads(turns: List<Turn>): List<Link> {
    val at = turns.withIndex().associate { (i, t) -> t.id to i }
    val spans = turns.mapIndexedNotNull { i, t -> t.from?.let { at[it] }?.let { it to i } }
    return turns.indices.map { i -> Link(spans.any { (a, b) -> i in a + 1..b }, spans.any { (a, b) -> i in a until b }) }
}

/** One chat at a time. Everything stays on the main thread except the model, which runs on [worker], one message after another. */
class ChatViewModel(load: () -> Answerer, private val worker: CoroutineDispatcher, private val seconds: () -> Double) : ViewModel() {
    private val _state = MutableStateFlow(ChatState())
    val state = _state.asStateFlow()
    private val model = viewModelScope.async(worker) { runCatching(load) }
    private var memory: Memory? = null
    private var subjectFrom: Long? = null            // the message that gave the remembered subject
    private var draft = ""
    private var pause: Job? = null
    private var quiet: Job? = null
    private var chat = 0
    private var nextId = 0L
    private val inOrder = Mutex()                    // a message may look back, so the one before it must be done first

    init { viewModelScope.launch { if (model.await().isFailure) _state.update { it.copy(failed = true, canSend = false) } } }

    fun onDraftChange(raw: String) {
        if (raw.trim() == draft) return
        draft = raw.trim(); val text = draft
        pause?.cancel()
        _state.update { it.copy(named = null, canSend = text.isNotEmpty() && !it.failed) }
        if (text.isNotEmpty()) pause = viewModelScope.launch {
            delay(PAUSE_MILLIS)
            val (v2, r) = read(text) ?: return@launch
            val a = r.best
            if (draft == text && a.confidence >= v2.categoryCutoff) _state.update { it.copy(named = name(a, v2)) }
        }
    }

    fun onSend(raw: String) {
        val text = raw.trim()
        if (text.isEmpty() || _state.value.failed) return
        val turn = Turn(nextId++, text); val sentIn = chat
        _state.update { it.copy(turns = it.turns + turn) }
        onDraftChange("")
        viewModelScope.launch {
            inOrder.withLock {
                if (chat != sentIn) return@launch
                val (v2, r) = read(text) ?: return@launch
                if (chat == sentIn) answer(turn, v2, r)
            }
        }
    }

    private fun answer(turn: Turn, v2: Answerer, r: Read) {
        val a = r.best
        val memory = memory ?: Memory(v2).also { memory = it }
        val m = memory.apply(a, seconds(), turn.text, r.looked)
        val urgent = a.category == "urgent" && a.confidence >= v2.categoryCutoff
        if (a.kind == "topic") subjectFrom = if (urgent) null else turn.id
        val reply = Reply(m.line, if (m.fromMemory) Named(label(m.category), a.confidence) else name(a, v2), a.action, if (m.fromMemory) r.alone.line else null)
        val done = turn.copy(reply = reply, from = if (m.fromMemory) subjectFrom else null)
        _state.update { s -> s.copy(turns = s.turns.map { if (it.id == turn.id) done else it }, remembering = remembered()) }
        quiet?.cancel()
        quiet = viewModelScope.launch { delay((Memory.IDLE_SECONDS + 1) * 1000L); expire() }
    }

    /** Also called when the app comes back to the screen, because timers sleep when the phone does. */
    fun expire() { memory?.expire(seconds()); _state.update { it.copy(remembering = remembered()) } }

    fun forget() { memory?.clear(); subjectFrom = null; _state.update { it.copy(remembering = null) } }

    fun newChat() { chat++; quiet?.cancel(); forget(); _state.update { it.copy(turns = emptyList()) } }

    private fun remembered(): String? = memory?.let { m -> m.topic.ifEmpty { m.category?.takeIf { it != "general" }?.let(::label) } }

    private suspend fun read(text: String): Pair<Answerer, Read>? = try {
        val v2 = model.await().getOrThrow(); memory?.expire(seconds()); val previous = memory?.previous
        v2 to withContext(worker) { v2.read(text, previous) }
    } catch (e: CancellationException) { throw e } catch (e: Throwable) { _state.update { it.copy(failed = true, named = null, canSend = false) }; null }

    private fun name(a: Answer, v2: Answerer) =
        if (a.confidence >= v2.categoryCutoff) Named(label(a.category), a.confidence, a.category == "urgent") else Named("no clear match", a.confidence, needed = v2.categoryCutoff)

    private fun label(category: String) = category.replace('_', ' ')
    @OptIn(ExperimentalCoroutinesApi::class)
    override fun onCleared() { if (model.isCompleted) (model.getCompleted().getOrNull() as? AutoCloseable)?.close() }
}
