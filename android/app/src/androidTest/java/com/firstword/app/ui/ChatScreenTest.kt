package com.firstword.app.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.test.assertHeightIsAtLeast
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.assertCountEquals
import androidx.compose.ui.test.assertTextContains
import androidx.compose.ui.test.assertWidthIsAtLeast
import androidx.compose.ui.test.getUnclippedBoundsInRoot
import androidx.compose.ui.test.junit4.v2.createComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.height
import com.firstword.app.chat.Category
import com.firstword.app.chat.ChatState
import com.firstword.app.chat.ModelStatus
import com.firstword.app.chat.Reply
import com.firstword.app.chat.Tone
import com.firstword.app.chat.Turn
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

class ChatScreenTest {
    @get:Rule val compose = createComposeRule()
    private var state by mutableStateOf(ChatState(status = ModelStatus.READY))
    private val drafts = ArrayList<String>()
    private val sent = ArrayList<String>()

    private val urgent = Category("Urgent security", Tone.URGENT, 0.96f)
    private val leave = Category("Leave", Tone.NORMAL, 0.97f)
    private fun show(s: ChatState) { state = s; compose.setContent { ChatScreen(state, { drafts += it }, { sent += it }) } }
    private val box get() = compose.onNodeWithContentDescription("Message")
    private val send get() = compose.onNodeWithContentDescription("Send")

    @Test fun categorySitsAboveTheTextBox() {
        show(ChatState(category = urgent, canSend = true, status = ModelStatus.READY))
        val label = compose.onNodeWithText("Urgent security").assertIsDisplayed().getUnclippedBoundsInRoot()
        assertTrue(label.bottom <= box.getUnclippedBoundsInRoot().top)
    }

    @Test fun replyShowsCategoryCertaintyAndTime() {
        show(ChatState(listOf(Turn(0, "i lost my card", Reply("I'm starting on it now.", urgent, 3.24))), status = ModelStatus.READY))
        for (t in listOf("i lost my card", "I'm starting on it now.", "Urgent security", "96% sure", "3.2 ms"))
            compose.onNodeWithText(t).assertIsDisplayed()
    }

    @Test fun onlyTheNewestReplyMarksWhereTheAnswerWouldStart() {
        show(ChatState(listOf(Turn(0, "a", Reply("One", leave, 3.0)), Turn(1, "b", Reply("Two", leave, 3.0))), status = ModelStatus.READY))
        compose.onAllNodesWithText("The full answer would start here.").assertCountEquals(1)
    }

    @Test fun firstLaunchHintGoesAwayAfterTheFirstMessage() {
        show(ChatState(status = ModelStatus.READY))
        compose.onNodeWithText("Type a message, then pause.").assertIsDisplayed()
        state = ChatState(listOf(Turn(0, "hello")), status = ModelStatus.READY)
        compose.onAllNodesWithText("Type a message, then pause.").assertCountEquals(0)
    }

    @Test fun aModelThatDidNotLoadSaysSo() {
        show(ChatState(status = ModelStatus.FAILED))
        compose.onNodeWithText("The model didn't load. Reinstall the app.").assertIsDisplayed()
        send.assertIsNotEnabled()
    }

    @Test fun typingIsReportedAndSendClearsTheBox() {
        show(ChatState(canSend = true, status = ModelStatus.READY))
        box.performTextInput("i lost my card")
        compose.waitForIdle()
        assertEquals("i lost my card", drafts.last())
        send.assertIsEnabled().assertHeightIsAtLeast(48.dp).assertWidthIsAtLeast(48.dp).performClick()
        compose.waitForIdle()
        assertEquals(listOf("i lost my card"), sent)
        assertEquals("", drafts.last())
        box.assertTextContains("")
    }

    @Test fun sendIsOffWhenThereIsNothingToSend() {
        show(ChatState(canSend = false, status = ModelStatus.READY))
        send.assertIsNotEnabled()
    }

    @Test fun aHugePasteStaysWithinFourLines() {
        show(ChatState(canSend = true, status = ModelStatus.READY))
        box.performTextInput("i lost my card ".repeat(334))
        compose.waitForIdle()
        assertTrue(box.getUnclippedBoundsInRoot().height < 125.dp)
        send.assertIsDisplayed()
    }

    @Test fun aNewMessageIsVisibleWhenTheConversationIsLong() {
        fun turns(n: Int) = List(n) { Turn(it.toLong(), "message $it", Reply("Opener $it", leave, 3.0)) }
        show(ChatState(turns(12), status = ModelStatus.READY))
        state = state.copy(turns = turns(12) + Turn(12, "message 12"))
        compose.waitForIdle()
        compose.onNodeWithText("message 12").assertIsDisplayed()
        state = state.copy(turns = turns(13))
        compose.onNodeWithText("Opener 12").assertIsDisplayed()
        compose.onNodeWithText("The full answer would start here.").assertIsDisplayed()
    }

    @Test fun tappingAnExampleTypesItWithoutSending() {
        show(ChatState(status = ModelStatus.READY))
        compose.onNodeWithText(EXAMPLES.first()).assertHeightIsAtLeast(48.dp).performClick()
        compose.waitForIdle()
        assertEquals(EXAMPLES.first(), drafts.last())
        assertTrue(sent.isEmpty())
    }

    @Test fun examplesGoAwayAfterTheFirstMessage() {
        show(ChatState(listOf(Turn(0, "hello")), status = ModelStatus.READY))
        for (example in EXAMPLES) compose.onAllNodesWithText(example).assertCountEquals(0)
    }

    @Test fun anUnsureReplyShowsHowSureItHadToBe() {
        val unsure = Category("No clear match", Tone.MUTED, 0.727f, needed = 0.77f)
        show(ChatState(listOf(Turn(0, "what is binary search", Reply("One moment…", unsure, 3.0))), status = ModelStatus.READY))
        compose.onNodeWithText("72%, needs 77%").assertIsDisplayed()
    }

    @Test fun theTextBoxIsEasyToTap() {
        show(ChatState(status = ModelStatus.READY))
        box.assertHeightIsAtLeast(48.dp)
    }
}
