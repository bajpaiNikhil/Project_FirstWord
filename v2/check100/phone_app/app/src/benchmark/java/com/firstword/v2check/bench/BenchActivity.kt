package com.firstword.v2check.bench

import android.app.Activity
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.Bundle
import android.os.Debug
import android.os.PowerManager
import android.os.SystemClock
import android.view.WindowManager
import android.widget.TextView
import com.firstword.v2check.Memory
import com.firstword.v2check.V2
import com.firstword.v2check.loadV2
import com.firstword.v2check.read
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import kotlin.concurrent.thread

/** The same measurements as version 1 (android/app/src/benchmark), plus two that only version 2 needs: `chat` and all four outputs in `precision`. */
class BenchActivity : Activity() {
    private val out by lazy { getExternalFilesDir(null)!! }
    private val seconds by lazy { intent.getIntExtra("seconds", 600) }
    private val threads by lazy { intent.getIntExtra("threads", 0).also { require(it > 0) { "No thread count given" } } }
    private val limit by lazy { intent.getIntExtra("limit", Int.MAX_VALUE) }
    private val messages by lazy { JSONArray(asset("messages.json")).let { a -> List(a.length()) { a.getString(it) } } }
    private val sample by lazy { List(1000) { messages[it * messages.size / 1000] }.take(limit) }
    /** Real messages with the one before them ("" when there is none). */
    private val exam by lazy { asset("exam.jsonl").lines().filter { it.isNotBlank() }.map(::JSONObject) }

    private fun asset(name: String) = assets.open(name).bufferedReader().use { it.readText() }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val mode = intent.getStringExtra("mode") ?: return finish()
        setContentView(TextView(this).apply { text = "Measuring: $mode"; textSize = 24f; setPadding(48, 240, 48, 48) })
        thread {
            try {
                when (mode) {
                    "load" -> load(); "speed" -> speed(); "paced" -> paced(); "chat" -> chat(); "precision" -> precision()
                    "memory" -> memory(); "control" -> control(); "heat" -> heat(); else -> error("Unknown mode $mode")
                }
                File(out, "$mode.done").writeText("")
            } catch (e: Throwable) { File(out, "$mode.error").writeText(e.stackTraceToString()) }
        }
    }

    private fun csv(name: String, header: String, rows: List<String>) = File(out, "$name.csv").writeText((listOf(header) + rows).joinToString("\n", postfix = "\n"))
    private fun warm(v2: V2) = repeat(50) { v2.answer(messages[it * 7]) }

    private fun load() {
        val started = System.nanoTime(); val v2 = loadV2(this, threads)
        File(out, "load.csv").appendText("${(System.nanoTime() - started) / 1e6}\n"); v2.close()
    }

    private fun speed() {
        val rows = ArrayList<String>()
        for (part in sample.chunked(200)) for (count in COUNTS) loadV2(this, count).use { v2 -> warm(v2); for (m in part) rows += "$count,${v2.answer(m).millis}" }
        csv("speed", "threads,ms", rows)
    }

    /** One run per character, resting in between, each message read alone: the same work as version 1. */
    private fun paced() {
        val rows = ArrayList<String>(); val block = minOf(seconds, 15)
        repeat(if (limit < 1000) 1 else 4) { for (count in COUNTS) loadV2(this, count).use { v2 -> type(block, 1, single()) { t, _, _ -> rows += "$count,${v2.answer(t).millis}" } } }
        csv("paced", "threads,ms", rows)
    }

    /** Typing in a real chat: the model may look back at the previous message, which costs a second run. */
    private fun chat() = loadV2(this, threads).use { v2 ->
        val rows = ArrayList<String>()
        type(minOf(seconds, 90), 1, pairs()) { t, before, whole -> val r = v2.read(t, before); rows += "${r.looked},$whole,${r.millis}" }
        csv("chat", "looked,whole,ms", rows)
    }

    /** Full model against the 8-bit one. Answers are scored on the computer. */
    private fun precision() {
        val small = File(noBackupFilesDir, "int8.onnx"); assets.open("v2_int8.onnx").use { from -> small.outputStream().use { from.copyTo(it) } }
        val vocab = asset("vocab.txt").trimEnd('\n').split("\n"); val rows = ArrayList<String>()
        for ((name, model) in listOf("full" to loadV2(this, threads), "int8" to V2(small.path, vocab, JSONObject(asset("spec.json")), threads))) model.use { v2 ->
            warm(v2)
            for (e in exam.take(limit)) {
                val memory = Memory(v2); val before = e.getString("before"); val text = e.getString("text")
                if (before.isNotEmpty()) memory.apply(v2.answer(before), 0.0, before)
                val r = v2.read(text, memory.previous); val m = memory.apply(r.best, 20.0, text, r.looked)
                rows += JSONObject().put("model", name).put("id", e.getString("id")).put("category", r.best.category).put("confidence", r.best.confidence).put("chat_category", m.category)
                    .put("kind", r.best.kind).put("action", r.best.action).put("topic", r.best.topic).put("looked", r.looked).put("alone_ms", r.alone.millis).put("ms", r.millis).toString()
            }
        }
        File(out, "precision.csv").writeText(rows.joinToString("\n", postfix = "\n"))
    }

    private fun memory() {
        val texts = sample
        fun pss(): Double { Runtime.getRuntime().gc(); Thread.sleep(1000); return Debug.MemoryInfo().also(Debug::getMemoryInfo).totalPss * 1024 / 1e6 }
        val before = pss()
        loadV2(this, threads).use { v2 ->
            val loaded = pss(); texts.forEach(v2::answer)
            csv("memory", "moment,pss_mb", listOf("before load,$before", "after load,$loaded", "after 1000 runs,${pss()}"))
        }
    }

    private fun single() = generateSequence(0) { it + 1 }.map { "" to messages[(it * 37) % messages.size] }
    private fun pairs() = exam.filter { it.getString("before").isNotEmpty() }.let { p -> generateSequence(0) { it + 1 }.map { i -> p[(i * 37) % p.size].let { it.getString("before") to it.getString("text") } } }

    /** Someone typing 5 characters a second without stopping. */
    private fun type(seconds: Int, skipSeconds: Int, what: Sequence<Pair<String, String>>, each: (String, String, Boolean) -> Unit) {
        val started = SystemClock.elapsedRealtime()
        fun elapsed() = SystemClock.elapsedRealtime() - started
        var next = 0L
        for ((before, m) in what) for (n in 1..m.length) {
            if (elapsed() >= seconds * 1000L) return
            Thread.sleep((next - elapsed()).coerceAtLeast(0)); next += 200
            if (m.take(n).isNotBlank() && elapsed() >= skipSeconds * 1000L) each(m.take(n), before, n == m.length)
        }
    }

    private fun control() = warmth("control", "t_s,battery_c,thermal_status") { _, _ -> "" }
    /** In a chat, with the second run when needed: the heaviest way the app is used. */
    private fun heat() = loadV2(this, threads).use { v2 -> warmth("heat", "t_s,ms,battery_c,thermal_status") { t, before -> "${v2.read(t, before).millis}," } }

    private fun warmth(name: String, header: String, work: (String, String) -> String) {
        val power = getSystemService(PowerManager::class.java); val rows = ArrayList<String>(); val started = SystemClock.elapsedRealtime()
        type(seconds, 0, pairs()) { t, before, _ ->
            val result = work(t, before)
            val battery = registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))!!
            rows += "${(SystemClock.elapsedRealtime() - started) / 1000.0},$result${battery.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0) / 10.0},${power.currentThermalStatus}"
        }
        csv(name, header, rows)
    }

    private companion object { val COUNTS = listOf(1, 2, 4) }
}
