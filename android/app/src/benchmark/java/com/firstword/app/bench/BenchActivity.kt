package com.firstword.app.bench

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
import com.firstword.app.model.Classifier
import com.firstword.app.model.ModelStore
import com.firstword.app.model.OrtClassifier
import com.firstword.app.model.WordPiece
import com.firstword.app.model.cleanText
import org.json.JSONArray
import java.io.File
import kotlin.concurrent.thread

/** Runs one measurement and writes a CSV. Started by android/bench.sh: `--es mode speed`. */
class BenchActivity : Activity() {
    private val out by lazy { getExternalFilesDir(null)!! }
    private val seconds by lazy { intent.getIntExtra("seconds", 600) }
    /** Every mode except speed and paced uses the count the paced run chose. */
    private val threads by lazy { intent.getIntExtra("threads", 0).also { require(it > 0) { "No thread count given" } } }
    private val limit by lazy { intent.getIntExtra("limit", Int.MAX_VALUE) }
    private val messages by lazy {
        JSONArray(assets.open("messages.json").bufferedReader().readText()).let { a -> List(a.length()) { a.getString(it) } }
    }
    /** 1,000 messages spread across the file, which is ordered by topic. */
    private val sample by lazy { List(1000) { messages[it * messages.size / 1000] }.take(limit) }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val mode = intent.getStringExtra("mode") ?: return finish()
        setContentView(TextView(this).apply { text = "Measuring: $mode"; textSize = 24f; setPadding(48, 240, 48, 48) })
        thread {
            val end = try {
                when (mode) {
                    "load" -> load()
                    "speed" -> speed()
                    "paced" -> paced()
                    "precision" -> precision()
                    "memory" -> memory()
                    "control" -> control()
                    "heat" -> heat()
                    else -> error("Unknown mode $mode")
                }
                "done"
            } catch (e: Throwable) {
                File(out, "$mode.error").writeText(e.stackTraceToString()); return@thread
            }
            File(out, "$mode.$end").writeText("")
        }
    }

    private fun csv(name: String, header: String, rows: List<String>) =
        File(out, "$name.csv").writeText((listOf(header) + rows).joinToString("\n", postfix = "\n"))

    private fun warm(c: Classifier) = repeat(50) { c.classify(messages[it * 7]) }

    private fun load() {
        val started = System.nanoTime()
        val model = ModelStore(this).load(threads).second
        File(out, "load.csv").appendText("${(System.nanoTime() - started) / 1e6}\n")
        model.close()
    }

    /** No gaps between runs. Thread counts take turns, so warming up or slowing down hits all of them alike. */
    private fun speed() {
        val rows = ArrayList<String>()
        for (part in sample.chunked(200)) for (count in COUNTS) ModelStore(this).load(count).second.use { c ->
            warm(c)
            for (m in part) rows += "$count,${c.classify(m).millis}"
        }
        csv("speed", "threads,ms", rows)
    }

    /** The speed that matters in the app: one run per character, with the phone resting in between. */
    private fun paced() {
        val rows = ArrayList<String>()
        val block = minOf(seconds, 15)
        repeat(if (limit < 1000) 1 else 4) { for (count in COUNTS) ModelStore(this).load(count).second.use { c ->
            type(block, skipSeconds = 1) { rows += "$count,${c.classify(it).millis}" }
        } }
        csv("paced", "threads,ms", rows)
    }

    private fun precision() {
        val (catalog, full) = ModelStore(this).load(threads)
        val small = File(noBackupFilesDir, "int8.onnx")
        assets.open("minilm_int8.onnx").use { from -> small.outputStream().use { from.copyTo(it) } }
        val vocab = assets.open("vocab.txt").bufferedReader().readLines()
        val rows = ArrayList<String>()
        for ((name, c) in listOf("full" to full, "int8" to OrtClassifier(small.path, WordPiece(vocab, catalog.maxTokens), catalog, threads))) c.use {
            warm(c)
            messages.take(limit).forEachIndexed { i, m ->
                val p = c.classify(m)
                rows += "$name,$i,${p.group},${p.confidence},${p.millis}"
            }
        }
        csv("precision", "model,row,group,confidence,ms", rows)
    }

    private fun memory() {
        val texts = sample
        fun pss(): Double { Runtime.getRuntime().gc(); Thread.sleep(1000); return Debug.MemoryInfo().also(Debug::getMemoryInfo).totalPss * 1024 / 1e6 }
        val before = pss()
        ModelStore(this).load(threads).second.use { c ->
            val loaded = pss()
            texts.forEach(c::classify)
            csv("memory", "moment,pss_mb", listOf("before load,$before", "after load,$loaded", "after 1000 runs,${pss()}"))
        }
    }

    /** Someone typing 5 characters a second without stopping. */
    private fun type(seconds: Int, skipSeconds: Int = 0, each: (String) -> Unit) {
        val started = SystemClock.elapsedRealtime()
        fun elapsed() = SystemClock.elapsedRealtime() - started
        var next = 0L
        for (m in generateSequence(0) { it + 1 }.map { messages[(it * 37) % messages.size] }) for (n in 1..m.length) {
            if (elapsed() >= seconds * 1000L) return
            Thread.sleep((next - elapsed()).coerceAtLeast(0))
            next += 200
            if (cleanText(m.take(n)).isNotEmpty() && elapsed() >= skipSeconds * 1000L) each(m.take(n))
        }
    }

    /** The same screen, cable and typing, but no model. */
    private fun control() = warmth("control", "t_s,battery_c,thermal_status") { "" }

    private fun heat() = ModelStore(this).load(threads).second.use { c ->
        warmth("heat", "t_s,ms,battery_c,thermal_status") { "${c.classify(it).millis}," }
    }

    private fun warmth(name: String, header: String, work: (String) -> String) {
        val power = getSystemService(PowerManager::class.java)
        val rows = ArrayList<String>()
        val started = SystemClock.elapsedRealtime()
        type(seconds) {
            val result = work(it)
            val battery = registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))!!
            val celsius = battery.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0) / 10.0
            rows += "${(SystemClock.elapsedRealtime() - started) / 1000.0},$result$celsius,${power.currentThermalStatus}"
        }
        csv(name, header, rows)
    }

    private companion object { val COUNTS = listOf(1, 2, 4) }
}
