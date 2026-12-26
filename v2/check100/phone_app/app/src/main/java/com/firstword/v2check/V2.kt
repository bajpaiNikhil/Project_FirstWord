package com.firstword.v2check

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import org.json.JSONArray
import org.json.JSONObject
import java.nio.LongBuffer
import java.text.Normalizer
import java.util.Locale
import kotlin.math.exp

/** One word piece: its id and the characters of the original text it covers. */
class Piece(val id: Long, val from: Int, val to: Int)

/** BERT's lowercase tokenizer on RAW text (v2 does no clean-up), keeping positions so a topic can be cut out of the message. */
class OffsetWordPiece(vocab: List<String>, private val maxTokens: Int) {
    private val ids = HashMap<String, Long>().apply { vocab.forEachIndexed { i, t -> put(t, i.toLong()) } }
    private val unknown = ids.getValue("[UNK]")

    fun encode(text: String, maxTokens: Int = this.maxTokens): List<Piece> {
        val body = ArrayList<Piece>()
        val word = StringBuilder(); val from = ArrayList<Int>(); val to = ArrayList<Int>()
        fun flush() { if (word.isNotEmpty()) { addPieces(word.toString(), from, to, body); word.clear(); from.clear(); to.clear() } }
        var i = 0
        while (i < text.length) {
            val c = text.codePointAt(i); val next = i + Character.charCount(c)
            val type = Character.getType(c)
            when {
                Character.isWhitespace(c) || Character.isSpaceChar(c) -> flush()
                type == Character.CONTROL.toInt() || type == Character.FORMAT.toInt() || c == 0xFFFD -> Unit
                isPunctuation(c, type) || isCjk(c) -> { flush(); word.appendCodePoint(c); from += i; to += next; flush() }
                else -> for (p in Normalizer.normalize(String(Character.toChars(c)), Normalizer.Form.NFD).lowercase(Locale.ROOT).codePoints().toArray()) {
                    if (Character.getType(p) == Character.NON_SPACING_MARK.toInt()) continue
                    word.appendCodePoint(p); repeat(Character.charCount(p)) { from += i; to += next }
                }
            }
            i = next
        }
        flush()
        return listOf(Piece(ids.getValue("[CLS]"), 0, 0)) + body.take(maxTokens - 2) + Piece(ids.getValue("[SEP]"), 0, 0)
    }

    private fun addPieces(word: String, from: List<Int>, to: List<Int>, out: MutableList<Piece>) {
        val whole = Piece(unknown, from.first(), to.last())
        if (word.codePointCount(0, word.length) > 100) { out += whole; return }
        val found = ArrayList<Piece>(); var a = 0
        while (a < word.length) {
            var b = word.length; var id: Long? = null
            while (b > a) { id = ids[(if (a == 0) "" else "##") + word.substring(a, b)]; if (id != null) break; b = word.offsetByCodePoints(b, -1) }
            if (id == null) { out += whole; return }
            found += Piece(id, from[a], to[b - 1]); a = b
        }
        out += found
    }

    private fun isPunctuation(c: Int, type: Int) = c in 33..47 || c in 58..64 || c in 91..96 || c in 123..126 || type in PUNCTUATION
    private fun isCjk(c: Int) = c in 0x4E00..0x9FFF || c in 0x3400..0x4DBF || c in 0x20000..0x2A6DF || c in 0xF900..0xFAFF

    private companion object {
        val PUNCTUATION = listOf(Character.CONNECTOR_PUNCTUATION, Character.DASH_PUNCTUATION, Character.START_PUNCTUATION, Character.END_PUNCTUATION,
            Character.INITIAL_QUOTE_PUNCTUATION, Character.FINAL_QUOTE_PUNCTUATION, Character.OTHER_PUNCTUATION).map { it.toInt() }.toSet()
    }
}

class Answer(val category: String, val confidence: Double, val kind: String, val action: String, val topic: String, val line: String, val ids: List<Long>, val millis: Double, val settled: Double = 1.0)

/** [alone]: the message read by itself. [best]: the answer to use. [looked]: the model also saw the previous message. */
class Read(val alone: Answer, val best: Answer, val looked: Boolean) { val millis get() = if (looked) alone.millis + best.millis else alone.millis }

/** What the chat and the memory need from the model. */
interface Answerer {
    val categoryCutoff: Double
    val sureCutoff: Double
    fun lineFor(category: String, about: String): String
    fun answer(text: String): Answer
    fun answer(text: String, previous: String): Answer
    val settledAt: Double
}

/** Reads the message alone. Looks back at the previous one only when it is not clear that the message stands on its own. Mirrors pair.look. */
fun Answerer.read(text: String, previous: String?): Read {
    val alone = answer(text)
    return if (previous.isNullOrEmpty() || alone.settled >= settledAt) Read(alone, alone, false) else Read(alone, answer(text, previous), true)
}

/** Mirrors firstword/v2/decode.py rule for rule. */
class V2(modelPath: String, vocab: List<String>, private val spec: JSONObject, threads: Int = 2) : Answerer, AutoCloseable {
    private val env = OrtEnvironment.getEnvironment().apply { setTelemetry(false) }
    private val session = OrtSession.SessionOptions().use { it.setIntraOpNumThreads(threads); env.createSession(modelPath, it) }
    private val tokenizer = OffsetWordPiece(vocab, spec.getInt("max_tokens"))
    private val categories = spec.getJSONArray("categories").strings()
    private val kinds = spec.getJSONArray("kinds").strings()
    private val actions = spec.getJSONArray("actions").strings()
    private val lines = spec.getJSONObject("lines")
    private val flip = spec.getJSONObject("flip")

    override val categoryCutoff = spec.getDouble("category_cutoff")
    override val sureCutoff = spec.getDouble("sure_cutoff")
    override fun lineFor(category: String, about: String) = if (category == "general") template("general", 0) else fill(category, about)

    override val settledAt = spec.getDouble("settled")
    override fun answer(text: String) = run(text, null, spec.getDouble("follow_up_cutoff"))
    override fun answer(text: String, previous: String) = run(text, previous, spec.getDouble("look_back_cutoff"))

    private fun run(text: String, previous: String?, followUpCutoff: Double): Answer {
        val started = System.nanoTime()
        val pieces = tokenizer.encode(text); val own = pieces.size
        val all = if (previous == null) pieces else pieces + tokenizer.encode(previous, spec.getInt("previous_max") + 1).drop(1)
        val n = all.size; val shape = longArrayOf(1, n.toLong())
        val out = OnnxTensor.createTensor(env, LongBuffer.wrap(LongArray(n) { all[it].id }), shape).use { ids ->
            OnnxTensor.createTensor(env, LongBuffer.wrap(LongArray(n) { 1 }), shape).use { mask ->
                OnnxTensor.createTensor(env, LongBuffer.wrap(LongArray(n) { if (it < own) 0 else 1 }), shape).use { side ->
                    session.run(mapOf("input_ids" to ids, "attention_mask" to mask, "token_type_ids" to side)).use { r ->
                        List(5) { k -> val b = (r[k] as OnnxTensor).floatBuffer; softmax(FloatArray(b.remaining()).also { b.get(it) }) }
                    }
                }
            }
        }
        val (cat, kindP, actionP, start, end) = out
        val best = cat.indices.maxBy { cat[it] }; val c = cat[best]; val category = categories[best]
        val kind = pickKind(kindP, followUpCutoff)
        val sure = c >= spec.getDouble("category_cutoff")
        val topic = if (kind == "topic" || kind == "follow_up") span(start, end, pieces, text) else ""
        val line = when {
            category == "urgent" && sure -> template("urgent", 0)
            kind == "greeting" -> if (THANKS.containsMatchIn(text)) "You're welcome!" else if (BYE.containsMatchIn(text)) "Take care!" else spec.getString("greeting_line")
            kind == "unclear" -> spec.getString("unclear_line")
            !sure && kind == "topic" && fits(topic) -> spec.getString("unsure_line").replace("{t}", spoken(topic))
            !sure || category == "general" || (kind == "follow_up" && c < spec.getDouble("sure_cutoff")) -> template("general", 0)
            else -> fill(category, topic)
        }
        return Answer(category, c, kind, actions[actionP.indices.maxBy { actionP[it] }], topic, line, pieces.map { it.id }, (System.nanoTime() - started) / 1e6,
            maxOf(kindP[kinds.indexOf("topic")], kindP[kinds.indexOf("greeting")]))
    }

    /** follow_up opens the memory, so it needs more certainty. Otherwise the next best kind wins. */
    private fun pickKind(p: DoubleArray, cutoff: Double): String {
        val f = kinds.indexOf("follow_up"); val k = p.indices.maxBy { p[it] }
        return kinds[if (k != f || p[f] >= cutoff) k else p.indices.filter { it != f }.maxBy { p[it] }]
    }

    private fun span(start: DoubleArray, end: DoubleArray, pieces: List<Piece>, text: String): String {
        val n = pieces.size; var best = start[0] * end[0]; var at: Pair<Int, Int>? = null
        for (i in 1 until n - 1) for (j in i until minOf(n - 1, i + spec.getInt("max_pieces"))) {
            val s = start[i] * end[j]
            if (s > best) { best = s; at = i to j }
        }
        val (i, j) = at ?: return ""
        if (best < spec.getDouble("topic_cutoff")) return ""
        var a = pieces[i].from; var b = pieces[j].to
        while (a > 0 && text[a - 1].isLetterOrDigit()) a--
        while (b < text.length && text[b].isLetterOrDigit()) b++
        return text.substring(a, b).trim()
    }

    private fun fill(category: String, topic: String): String {
        if (!fits(topic)) return template(category, 1)
        val spoken = spoken(topic)
        if (category == "email_messages" && MAIL.containsMatchIn(topic)) return "Drafting your $spoken…"
        return template(category, 0).replace("{t}", spoken)
    }

    private fun words(topic: String) = topic.split(SPACES).filter { it.isNotEmpty() }
    private fun fits(topic: String) = words(topic).size in 1..6 && !QUESTION.containsMatchIn(topic)
    private fun spoken(topic: String) = words(topic).joinToString(" ") { flip.optString(it.lowercase(Locale.ROOT), it) }
    private fun template(category: String, i: Int) = lines.getJSONArray(category).getString(i)
    override fun close() = session.close()

    private companion object {
        val SPACES = Regex("\\s+")
        val THANKS = Regex("\\b(thank|thanks|thx|shukriya|dhanyavaad)", RegexOption.IGNORE_CASE)
        val BYE = Regex("\\b(bye|goodbye|good night|see you)\\b", RegexOption.IGNORE_CASE)
        val QUESTION = Regex("^(who|what|how|why|when|where|which)\\b", RegexOption.IGNORE_CASE)
        val MAIL = Regex("^(email|e-mail|mail|letter|message|reply|text)\\b", RegexOption.IGNORE_CASE)
    }
}

fun JSONArray.strings() = List(length()) { getString(it) }

private fun softmax(x: FloatArray): DoubleArray {
    val top = x.max(); val e = DoubleArray(x.size) { exp((x[it] - top).toDouble()) }; val sum = e.sum()
    return DoubleArray(x.size) { e[it] / sum }
}
