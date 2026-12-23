package com.firstword.app.chat

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.firstword.app.model.Catalog
import com.firstword.app.model.Classifier
import com.firstword.app.model.Prediction
import com.firstword.app.model.cleanText
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

const val PAUSE_MILLIS = 500L

/**
 * Runs the model while the user types, names the message when they pause, and answers when they send.
 * Everything here stays on the main thread except the model itself, which runs on [worker].
 */
class ChatViewModel(
    private val load: suspend () -> Pair<Catalog, Classifier>,
    private val worker: CoroutineDispatcher,
) : ViewModel() {
    private class Waiting(val turn: Long, val raw: String)

    private val _state = MutableStateFlow(ChatState())
    val state: StateFlow<ChatState> = _state.asStateFlow()

    private var catalog: Catalog? = null
    private var draft = ""
    private var draftKey = ""                 // the draft as the model sees it
    private var paused = false
    private var pauseTimer: Job? = null
    private var latest: Prediction? = null
    private val unanswered = ArrayDeque<Waiting>()
    private val work = Channel<Unit>(Channel.CONFLATED)
    private val openersUsed = HashMap<Int, Int>()
    private var nextId = 0L

    init { viewModelScope.launch { runModel() } }

    fun onDraftChange(raw: String) {
        draft = raw
        val key = cleanText(raw)
        if (key == draftKey) return           // only spacing, punctuation or capitals changed
        draftKey = key
        paused = false
        pauseTimer?.cancel()
        _state.update { it.copy(category = null, canSend = canSend(it.status)) }
        if (key.isEmpty()) return
        pauseTimer = viewModelScope.launch {
            delay(PAUSE_MILLIS)
            paused = true
            showCategoryIfReady()
        }
        work.trySend(Unit)
    }

    fun onSend(raw: String) {
        if (_state.value.status == ModelStatus.FAILED || cleanText(raw).isEmpty()) return
        val turn = Turn(nextId++, raw.trim())
        _state.update { it.copy(turns = it.turns + turn) }
        unanswered += Waiting(turn.id, raw)
        if (unanswered.size == 1) answerFromLatest()
        onDraftChange("")
        work.trySend(Unit)
    }

    private suspend fun runModel() {
        var classifier: Classifier? = null
        try {
            val loaded = withContext(worker) { load().also { classifier = it.second } }
            catalog = loaded.first
            _state.update { it.copy(status = ModelStatus.READY) }
            for (signal in work) while (true) {
                if (answerFromLatest()) continue
                val next = unanswered.firstOrNull()?.raw ?: draft.takeIf { draftKey.isNotEmpty() && latest?.cleaned != draftKey } ?: break
                latest = withContext(worker) { loaded.second.classify(next) }
                showCategoryIfReady()
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Throwable) {     // includes a missing native library
            _state.update { it.copy(status = ModelStatus.FAILED, category = null, canSend = false) }
        } finally {
            withContext(NonCancellable + worker) { (classifier as? AutoCloseable)?.close() }
        }
    }

    /** Answers the oldest waiting message if the newest result belongs to it. */
    private fun answerFromLatest(): Boolean {
        val p = latest ?: return false
        val c = catalog ?: return false
        val waiting = unanswered.firstOrNull()?.takeIf { cleanText(it.raw) == p.cleaned } ?: return false
        unanswered.removeFirst()
        val group = if (p.specific) p.group else c.fallback
        val openers = c.groups[group].openers
        val used = openersUsed.getOrDefault(group, 0)
        openersUsed[group] = used + 1
        val reply = Reply(openers[used % openers.size], categoryFor(p, c), p.millis)
        _state.update { s -> s.copy(turns = s.turns.map { if (it.id == waiting.turn) it.copy(reply = reply) else it }) }
        return true
    }

    private fun showCategoryIfReady() {
        val p = latest ?: return
        val c = catalog ?: return
        if (paused && p.specific && p.cleaned == draftKey) _state.update { it.copy(category = categoryFor(p, c)) }
    }

    private fun canSend(status: ModelStatus) = draftKey.isNotEmpty() && status != ModelStatus.FAILED
}
