package com.firstword.v2check

import android.app.Activity
import android.os.Bundle
import android.system.Os
import android.view.WindowManager
import android.widget.ScrollView
import android.widget.TextView
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import kotlin.concurrent.thread

/** Answers every query in assets/queries.jsonl with v2, shows them, and saves answers.jsonl. */
class CheckActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val view = TextView(this).apply { textSize = 15f; setPadding(48, 160, 48, 160); text = "Loading v2…" }
        val scroll = ScrollView(this).apply { addView(view) }
        setContentView(scroll)
        val out = getExternalFilesDir(null)!!
        listOf("answers.jsonl", "done", "error").forEach { File(out, it).delete() }
        thread {
            try {
                Os.setenv("ORT_DISABLE_TELEMETRY", "1", true)
                val model = File(noBackupFilesDir, "v2.onnx")
                assets.open("v2.onnx").use { from -> model.outputStream().use { from.copyTo(it) } }
                val vocab = assets.open("vocab.txt").bufferedReader().readLines()
                val spec = JSONObject(assets.open("spec.json").bufferedReader().readText())
                val rows = assets.open("queries.jsonl").bufferedReader().readLines().filter { it.isNotBlank() }.map(::JSONObject)
                V2(model.path, vocab, spec).use { v2 ->
                    repeat(20) { v2.answer(rows[it % rows.size].getString("text")) }      // warm up
                    var memory = Memory(v2); var chat = ""
                    File(out, "answers.jsonl").bufferedWriter().use { w ->
                        for (r in rows) {
                            val text = r.getString("text"); val a = v2.answer(text)
                            if (r.optString("chat") != chat) { memory = Memory(v2); chat = r.optString("chat") }      // a new chat starts empty
                            val read = if (chat.isEmpty()) null else { memory.expire(r.getDouble("at")); v2.read(text, memory.previous) }
                            val m = read?.let { memory.apply(it.best, r.getDouble("at"), text, it.looked) }
                            w.write(JSONObject().put("id", r.getString("id")).put("text", text).put("category", a.category).put("confidence", a.confidence)
                                .put("kind", a.kind).put("action", a.action).put("topic", a.topic).put("line", a.line).put("ids", JSONArray(a.ids)).put("ms", a.millis)
                                .apply { if (m != null) put("with_memory", JSONArray(listOf(m.category, m.about, m.line, m.fromMemory))).put("looked", read!!.looked).put("chat_ms", read.millis)
                                    .put("in_chat", JSONArray(listOf(read.best.kind, read.best.action, read.best.topic))) }.toString() + "\n")
                            runOnUiThread { view.append("\n\n$text\n   ${a.category} ${(a.confidence * 100).toInt()}%  ·  ${a.kind}  ·  ${a.action}\n   ${a.topic}" + if (m?.fromMemory == true) "\n   memory: ${m.category}  ·  ${m.about}" else ""); scroll.post { scroll.fullScroll(ScrollView.FOCUS_DOWN) } }
                            Thread.sleep(200)                                              // one message at a time, not back to back
                        }
                    }
                }
                File(out, "done").writeText("")
            } catch (e: Throwable) { File(out, "error").writeText(e.stackTraceToString()) }
        }
    }
}
