package com.firstword.app.model

import android.content.Context
import java.io.File
import java.io.IOException

/** Loads the exported model. The first launch copies it out of the APK, so it can be opened by path and not held in Java memory. */
class ModelStore(private val context: Context) {
    fun load(threads: Int = DEFAULT_THREADS): Pair<Catalog, OrtClassifier> {
        val catalog = parseCatalog(context.assets.open("catalog.json").bufferedReader().use { it.readText() })
        val vocab = context.assets.open("vocab.txt").bufferedReader().use { it.readLines() }
        val model = unpack(catalog.modelFile, catalog.modelId)
        return catalog to OrtClassifier(model.path, WordPiece(vocab, catalog.maxTokens), catalog, threads)
    }

    /** Copies an asset once per model version. The rename at the end means a half-written copy is never used. */
    private fun unpack(asset: String, id: String): File {
        val folder = File(context.noBackupFilesDir, "model").apply { mkdirs() }
        val target = File(folder, "$id.onnx")
        if (target.exists()) return target
        folder.listFiles()?.forEach { it.delete() }
        val partial = File(folder, "$id.part")
        context.assets.open(asset).use { from -> partial.outputStream().use { from.copyTo(it) } }
        if (!partial.renameTo(target)) throw IOException("Could not save the model")
        return target
    }

    private companion object { const val DEFAULT_THREADS = 2 }   // best p95 at typing pace: results/phone/summary.csv
}
