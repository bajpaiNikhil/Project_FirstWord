package com.firstword.app.model

import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import kotlin.math.abs

/** The gate: the phone must give the answers the original PyTorch model gave. */
@RunWith(AndroidJUnit4::class)
class ParityTest {
    @Test fun phoneGivesTheSameAnswersAsPython() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val app = instrumentation.targetContext
        val rows = instrumentation.context.assets.open("parity.jsonl").bufferedReader().readLines().map(::JSONObject)
        val wordPiece = WordPiece(app.assets.open("vocab.txt").bufferedReader().readLines(), 64)
        val (_, classifier) = ModelStore(app).load()
        val wrong = ArrayList<String>()
        var worst = 0.0
        var scored = 0
        classifier.use {
            for (row in rows) {
                val text = row.getString("text")
                val cleaned = cleanText(text)
                val ids = row.getJSONArray("ids").let { a -> List(a.length()) { a.getLong(it) } }
                if (cleaned != row.getString("cleaned")) wrong += "cleaned: ${text.take(60)}"
                if (wordPiece.encode(cleaned).toList() != ids) wrong += "ids: ${text.take(60)}"
                if (cleaned.isEmpty()) continue
                val p = classifier.classify(text)
                val gap = abs(p.confidence - row.getDouble("confidence"))
                worst = maxOf(worst, gap)
                scored++
                if (p.group != row.getInt("group") || p.specific != row.getBoolean("specific") || gap > 0.001) {
                    wrong += "answer: ${text.take(60)} phone=$p python=${row.getInt("group")}/${row.getDouble("confidence")}"
                }
            }
        }
        Log.i("Parity", "rows=${rows.size} scored=$scored mismatches=${wrong.size} largestConfidenceDifference=$worst")
        wrong.forEach { Log.e("Parity", it) }
        assertTrue("only $scored rows were scored", scored > 3100)
        assertEquals(wrong.take(20).joinToString("\n"), 0, wrong.size)
    }
}
