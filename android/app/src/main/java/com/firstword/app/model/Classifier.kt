package com.firstword.app.model

import kotlin.math.exp

/** One model answer. [millis] covers cleaning, tokenizing, the model and the decision. */
data class Prediction(
    val cleaned: String,
    val group: Int,
    val confidence: Float,
    val specific: Boolean,
    val millis: Double,
)

/** Blocking. The text must have something left after [cleanText]. */
interface Classifier {
    fun classify(raw: String): Prediction
}

/** Top group, its softmax share, and whether that is sure enough to name (same rule as `evaluate.py`). */
fun decide(logits: FloatArray, catalog: Catalog): Triple<Int, Float, Boolean> {
    val top = logits.indices.maxBy { logits[it] }
    val total = logits.sumOf { exp((it - logits[top]).toDouble()) }
    val confidence = (1.0 / total).toFloat()
    return Triple(top, confidence, confidence >= catalog.cutoff && top != catalog.fallback)
}
