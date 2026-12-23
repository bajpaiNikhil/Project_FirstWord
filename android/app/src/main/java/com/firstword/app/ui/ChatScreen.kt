package com.firstword.app.ui

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.EaseOut
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.text.input.TextFieldLineLimits
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.input.TextFieldState
import androidx.compose.foundation.text.input.clearText
import androidx.compose.foundation.text.input.rememberTextFieldState
import androidx.compose.foundation.text.input.setTextAndPlaceCursorAtEnd
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.platform.LocalFontFamilyResolver
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.firstword.app.chat.Category
import com.firstword.app.chat.ChatState
import com.firstword.app.chat.ModelStatus
import com.firstword.app.chat.Reply
import com.firstword.app.chat.Turn

private val Side = 16.dp

@Composable
fun ChatScreen(state: ChatState, onDraftChange: (String) -> Unit, onSend: (String) -> Unit) {
    val field = rememberTextFieldState()
    Column(Modifier.fillMaxSize().background(Palette.Background).safeDrawingPadding()) {
        BasicText(
            "firstword",
            Modifier.padding(horizontal = Side, vertical = 11.dp).semantics { heading() },
            style = textStyle(19, 1.3f, axes = Axes(500f, 100f)),
        )
        Box(Modifier.weight(1f).fillMaxWidth()) {
            // One or the other: an empty conversation on top would swallow taps on the examples.
            if (state.turns.isNotEmpty()) Conversation(state.turns)
            else if (state.status != ModelStatus.FAILED) Welcome { field.setTextAndPlaceCursorAtEnd(it) }
        }
        if (state.status == ModelStatus.FAILED) Notice("The model didn't load. Reinstall the app.")
        CategorySlot(state.category)
        MessageBox(field, state.canSend, onDraftChange, onSend)
    }
}

@Composable
private fun Notice(text: String) =
    BasicText(text, Modifier.padding(horizontal = Side, vertical = 4.dp), style = textStyle(23, 1.24f, Palette.Muted))

/** Three the model can name, and one it cannot. Checked against the real model in ExamplesTest. */
val EXAMPLES = listOf(
    "I lost my card at the airport",
    "How many days off do I have left",
    "What should I cook tonight",
    "What is binary search",
)

/** Tapping an example only types it, so people still see the category arrive before they send. */
@Composable
private fun Welcome(onExample: (String) -> Unit) {
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        Notice("Type a message, then pause.")
        BasicText(
            "It sorts everyday requests about cards, leave, food, travel and more. Try one:",
            Modifier.padding(start = Side, end = Side, top = 6.dp, bottom = 10.dp),
            style = textStyle(16, 1.4f, Palette.Muted),
        )
        for (example in EXAMPLES) {
            Box(
                Modifier.fillMaxWidth().clickable(role = Role.Button) { onExample(example) }
                    .heightIn(min = 48.dp).padding(horizontal = Side, vertical = 8.dp),
                contentAlignment = Alignment.CenterStart,
            ) { BasicText(example, style = textStyle(18, 1.35f)) }
        }
    }
}

@Composable
private fun Conversation(turns: List<Turn>) {
    val newestFirst = turns.asReversed()
    val list = rememberLazyListState()
    // The list holds its place when an item is added, which would leave a new message out of sight.
    LaunchedEffect(turns.size) { list.requestScrollToItem(0) }
    LazyColumn(
        Modifier.fillMaxSize(),
        list,
        reverseLayout = true,                       // keeps the newest reply next to the text box
        contentPadding = PaddingValues(start = Side, end = Side, top = 10.dp, bottom = 22.dp),
        verticalArrangement = Arrangement.spacedBy(26.dp, Alignment.Bottom),
    ) {
        items(newestFirst, key = { it.id }) { turn ->
            Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                BasicText(
                    turn.text,
                    Modifier.align(Alignment.End).widthIn(max = 300.dp),
                    style = textStyle(16, 1.4f, Palette.Muted).copy(textAlign = TextAlign.End),
                )
                turn.reply?.let { ReplyBlock(it, newest = turn.id == newestFirst.first().id) }
            }
        }
    }
}

@Composable
private fun ReplyBlock(reply: Reply, newest: Boolean) {
    Column(Modifier.semantics { if (newest) liveRegion = LiveRegionMode.Polite }) {
        BasicText(reply.opener, style = textStyle(23, 1.24f))
        FlowRow(Modifier.padding(top = 9.dp), horizontalArrangement = Arrangement.spacedBy(14.dp)) {
            val category = reply.category
            BasicText(
                category.label, Modifier.alignByBaseline(),
                style = textStyle(18, 1.2f, Palette.of(category.tone), axesFor(category.confidence)),
            )
            BasicText(certaintyText(category), Modifier.alignByBaseline(), style = textStyle(14, 1.4f))
            BasicText(timeText(reply.millis), Modifier.alignByBaseline(), style = textStyle(14, 1.4f))
        }
        if (newest) {
            BasicText(
                "The full answer would start here.",
                Modifier.padding(top = 6.dp),
                style = textStyle(13, 1.4f, Palette.Text.copy(alpha = 0.72f)),
            )
        }
    }
}

/** Where the category appears on a pause. It keeps its height when empty, so the conversation never jumps. */
@Composable
private fun CategorySlot(category: Category?) {
    val ladder = rememberFontLadder()
    Box(
        Modifier.fillMaxWidth().padding(horizontal = Side).heightIn(min = 40.dp).semantics { liveRegion = LiveRegionMode.Polite },
        contentAlignment = Alignment.CenterStart,
    ) {
        if (category != null) {
            val final = axesFor(category.confidence)
            val grown = remember(category) { Animatable(0f) }
            LaunchedEffect(category) { grown.animateTo(1f, tween(280, easing = EaseOut)) }
            val weight = LIGHTEST.weight + (final.weight - LIGHTEST.weight) * grown.value
            val finished = textStyle(CATEGORY_SIZE, 1.1f, Palette.of(category.tone), final)
            val style = if (grown.value >= 1f) finished else finished.at(ladder.last { it.axes.weight <= weight })
            BasicText(category.label, style = style)
        }
    }
}

@Composable
private fun rememberFontLadder(): List<Step> {
    val ladder = remember { fontLadder() }
    val resolver = LocalFontFamilyResolver.current
    LaunchedEffect(ladder) { ladder.forEach { resolver.preload(it.family) } }
    return ladder
}

@Composable
private fun MessageBox(field: TextFieldState, canSend: Boolean, onDraftChange: (String) -> Unit, onSend: (String) -> Unit) {
    val report by rememberUpdatedState(onDraftChange)
    LaunchedEffect(field) { snapshotFlow { field.text.toString() }.collect { report(it) } }
    Column(Modifier.padding(horizontal = Side)) {
        Spacer(Modifier.fillMaxWidth().height(1.dp).background(Palette.Line))
        Row(Modifier.padding(vertical = 9.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
            BasicTextField(
                field,
                Modifier.weight(1f).semantics { contentDescription = "Message" },
                textStyle = textStyle(18, 1.35f),
                lineLimits = TextFieldLineLimits.MultiLine(maxHeightInLines = 4),
                keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
                cursorBrush = SolidColor(Palette.Text),
                decorator = { text -> Box(Modifier.heightIn(min = 48.dp), contentAlignment = Alignment.CenterStart) { text() } },
            )
            SendButton(canSend) { onSend(field.text.toString()); field.clearText() }
        }
    }
}

@Composable
private fun SendButton(enabled: Boolean, onClick: () -> Unit) {
    Canvas(
        Modifier.size(48.dp).alpha(if (enabled) 1f else 0.4f).clip(CircleShape).background(Palette.Text)
            .clickable(enabled, role = Role.Button, onClick = onClick)
            .semantics { contentDescription = "Send" },
    ) {
        val stroke = 2.4.dp.toPx()
        val half = 7.dp.toPx()
        val wing = 6.dp.toPx()
        val tip = Offset(center.x, center.y - half)
        for (to in listOf(Offset(center.x, center.y + half), Offset(tip.x - wing, tip.y + wing), Offset(tip.x + wing, tip.y + wing))) {
            drawLine(Palette.Background, tip, to, stroke, StrokeCap.Round)
        }
    }
}
