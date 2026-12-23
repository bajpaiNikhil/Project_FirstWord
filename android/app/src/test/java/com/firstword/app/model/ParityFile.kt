package com.firstword.app.model

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.io.File

@Serializable
data class ParityRow(
    val text: String, val cleaned: String, val ids: List<Long>,
    val group: Int, val confidence: Double, val specific: Boolean,
)

/** The files Python exported, read straight from the project. */
object Exported {
    val rows: List<ParityRow> by lazy {
        File("src/androidTest/assets/parity.jsonl").readLines().map { Json.decodeFromString<ParityRow>(it) }
    }
    val catalogJson: String get() = File("src/main/assets/catalog.json").readText()
    val vocab: List<String> get() = File("src/main/assets/vocab.txt").readLines()
}
