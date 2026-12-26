package com.firstword.v2check

import android.graphics.Color
import android.os.Bundle
import android.os.SystemClock
import android.system.Os
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.runtime.getValue
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import android.content.Context
import kotlinx.coroutines.Dispatchers
import org.json.JSONObject
import java.io.File

/** Copies the model out of the app once per install, then opens it. */
fun loadV2(context: Context, threads: Int = 2): V2 {
    Os.setenv("ORT_DISABLE_TELEMETRY", "1", true)
    val installed = context.packageManager.getPackageInfo(context.packageName, 0).lastUpdateTime
    val model = File(context.noBackupFilesDir, "chat-$installed.onnx")
    if (!model.exists()) {
        context.noBackupFilesDir.listFiles { f -> f.name.startsWith("chat-") }?.forEach { it.delete() }
        val part = File(context.noBackupFilesDir, "chat-part")
        context.assets.open("v2.onnx").use { from -> part.outputStream().use { from.copyTo(it) } }
        check(part.renameTo(model))
    }
    val vocab = context.assets.open("vocab.txt").bufferedReader().use { it.readLines() }
    return V2(model.path, vocab, JSONObject(context.assets.open("spec.json").bufferedReader().use { it.readText() }), threads)
}

class ChatActivity : ComponentActivity() {
    private val chat by viewModels<ChatViewModel> {
        val app = applicationContext
        viewModelFactory { initializer { ChatViewModel({ loadV2(app) }, Dispatchers.Default.limitedParallelism(1)) { SystemClock.elapsedRealtime() / 1000.0 } } }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(SystemBarStyle.dark(Color.TRANSPARENT), SystemBarStyle.dark(Color.TRANSPARENT))
        super.onCreate(savedInstanceState)
        setContent {
            val state by chat.state.collectAsStateWithLifecycle()
            ChatScreen(state, chat::onDraftChange, chat::onSend, chat::forget, chat::newChat)
        }
    }

    override fun onStart() { super.onStart(); chat.expire() }
}
