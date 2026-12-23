package com.firstword.app.model

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.system.Os
import java.nio.LongBuffer

/** MiniLM on ONNX Runtime. Use from one thread at a time. */
class OrtClassifier(
    modelPath: String,
    private val wordPiece: WordPiece,
    private val catalog: Catalog,
    threads: Int,
) : Classifier, AutoCloseable {
    private val environment = offlineEnvironment()
    private val session = OrtSession.SessionOptions().use {
        it.setIntraOpNumThreads(threads)
        environment.createSession(modelPath, it)
    }

    override fun classify(raw: String): Prediction {
        val started = System.nanoTime()
        val cleaned = cleanText(raw)
        require(cleaned.isNotEmpty()) { "Nothing left to classify" }
        val (group, confidence, specific) = decide(run(wordPiece.encode(cleaned)), catalog)
        return Prediction(cleaned, group, confidence, specific, (System.nanoTime() - started) / 1e6)
    }

    private fun run(ids: LongArray): FloatArray {
        val shape = longArrayOf(1, ids.size.toLong())
        val mask = LongArray(ids.size) { 1 }
        OnnxTensor.createTensor(environment, LongBuffer.wrap(ids), shape).use { inputIds ->
            OnnxTensor.createTensor(environment, LongBuffer.wrap(mask), shape).use { attention ->
                session.run(mapOf("input_ids" to inputIds, "attention_mask" to attention)).use { result ->
                    return FloatArray(catalog.groups.size).also { (result[0] as OnnxTensor).floatBuffer.get(it) }
                }
            }
        }
    }

    override fun close() = session.close()
}

/** Official ONNX Runtime builds report usage to Microsoft by default. This variable must be set before the library loads. */
private fun offlineEnvironment(): OrtEnvironment {
    Os.setenv("ORT_DISABLE_TELEMETRY", "1", true)
    return OrtEnvironment.getEnvironment().apply { setTelemetry(false) }
}
