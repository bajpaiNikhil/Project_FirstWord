package com.firstword.app

import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.runtime.getValue
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.firstword.app.chat.ChatViewModel
import com.firstword.app.model.ModelStore
import com.firstword.app.ui.ChatScreen
import kotlinx.coroutines.Dispatchers

class MainActivity : ComponentActivity() {
    private val chat by viewModels<ChatViewModel> {
        val app = applicationContext
        viewModelFactory { initializer { ChatViewModel({ ModelStore(app).load() }, Dispatchers.Default.limitedParallelism(1)) } }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(SystemBarStyle.dark(Color.TRANSPARENT), SystemBarStyle.dark(Color.TRANSPARENT))
        super.onCreate(savedInstanceState)
        setContent {
            val state by chat.state.collectAsStateWithLifecycle()
            ChatScreen(state, chat::onDraftChange, chat::onSend)
        }
    }
}
