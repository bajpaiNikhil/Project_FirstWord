package com.firstword.app.chat

import com.firstword.app.model.Catalog
import com.firstword.app.model.Prediction

enum class Tone { URGENT, NORMAL, MUTED }

/** [needed] is set when the model was not sure enough: the confidence it would have needed. */
data class Category(val label: String, val tone: Tone, val confidence: Float, val needed: Float? = null)

data class Reply(val opener: String, val category: Category, val millis: Double)

/** One sent message. [reply] is null until the model has read it. */
data class Turn(val id: Long, val text: String, val reply: Reply? = null)

enum class ModelStatus { LOADING, READY, FAILED }

data class ChatState(
    val turns: List<Turn> = emptyList(),
    val category: Category? = null,
    val canSend: Boolean = false,
    val status: ModelStatus = ModelStatus.LOADING,
)

/** "Something else" means the model is sure that no category fits. "No clear match" means it is not sure. */
fun categoryFor(p: Prediction, catalog: Catalog): Category {
    val group = catalog.groups[p.group]
    return when {
        p.specific -> Category(group.label, if (group.urgent) Tone.URGENT else Tone.NORMAL, p.confidence)
        p.group == catalog.fallback && p.confidence >= catalog.cutoff -> Category(group.label, Tone.MUTED, p.confidence)
        else -> Category("No clear match", Tone.MUTED, p.confidence, needed = catalog.cutoff)
    }
}
