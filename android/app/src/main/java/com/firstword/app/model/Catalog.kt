package com.firstword.app.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

@Serializable
data class Group(val key: String, val label: String, val urgent: Boolean, val openers: List<String>)

/** Everything the app knows about the model, exported by `firstword.export_phone`. */
@Serializable
data class Catalog(
    val cutoff: Float,
    @SerialName("max_tokens") val maxTokens: Int,
    val fallback: Int,
    @SerialName("model_file") val modelFile: String,
    @SerialName("model_id") val modelId: String,
    val groups: List<Group>,
)

fun parseCatalog(json: String): Catalog = Json.decodeFromString(json)
