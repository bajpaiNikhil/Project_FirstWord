package com.firstword.v2check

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
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextOverflow

private val Side = 20.dp
private val Text = 30.dp                 // text starts here, which leaves room for the thread
private val Gap = 26.dp

private fun colorOf(n: Named) = if (n.needed != null) Palette.Muted else if (n.urgent) Palette.Urgent else Palette.Normal

/** The blue line that joins a follow-up to the message it depends on. */
private fun Modifier.thread(on: Boolean) = if (!on) this else drawBehind { drawRect(Palette.Normal, Offset(14.dp.toPx(), 0f), Size(3.dp.toPx(), size.height)) }

@Composable
fun ChatScreen(state: ChatState, onDraftChange: (String) -> Unit, onSend: (String) -> Unit, onForget: () -> Unit, onNewChat: () -> Unit) {
    val field = rememberTextFieldState()
    val focus = remember { FocusRequester() }
    val keyboard = LocalSoftwareKeyboardController.current
    val type = { focus.requestFocus(); keyboard?.show(); Unit }
    Column(Modifier.fillMaxSize().background(Palette.Background).safeDrawingPadding()) {
        Row(Modifier.fillMaxWidth().padding(horizontal = Side), Arrangement.SpaceBetween, Alignment.CenterVertically) {
            BasicText("firstword", Modifier.semantics { heading() }, style = textStyle(19, 1.3f, axes = Axes(500f, 100f)))
            if (state.turns.isNotEmpty()) TextButton("New chat", onNewChat) else Spacer(Modifier.height(48.dp))
        }
        Box(Modifier.weight(1f).fillMaxWidth()) {
            if (state.turns.isNotEmpty()) Conversation(state.turns)
            else if (state.failed) BasicText("The model didn't load. Reinstall the app.", Modifier.align(Alignment.BottomStart).padding(start = Text, end = Side, bottom = Gap), style = textStyle(23, 1.24f, Palette.Muted))
            else Welcome(type) { field.setTextAndPlaceCursorAtEnd(it); type() }
        }
        if (state.failed && state.turns.isNotEmpty()) BasicText("The model stopped. Restart the app.", Modifier.padding(start = Text, end = Side), style = textStyle(16, 1.4f, Palette.Urgent))
        Remembering(state.remembering, onForget)
        CategorySlot(state.named)
        MessageBox(field, focus, state.canSend, onDraftChange, onSend)
    }
}

val EXAMPLES = listOf("Write a poem about rain", "Plan a 3 day trip to Goa", "Explain binary search")

/** Tapping an example types it. Tapping anywhere else opens the keyboard, so the empty screen is never dead. */
@Composable
private fun Welcome(onType: () -> Unit, onExample: (String) -> Unit) {
    Column(
        Modifier.fillMaxSize().clickable(interactionSource = null, indication = null, onClickLabel = "Type a message", onClick = onType).verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.Bottom,
    ) {
        BasicText("Start with one of these, then follow it up with “make it shorter”.", Modifier.padding(start = Text, end = Side, bottom = 8.dp), style = textStyle(16, 1.4f, Palette.Muted))
        for (example in EXAMPLES) Box(
            Modifier.fillMaxWidth().clickable(role = Role.Button) { onExample(example) }.heightIn(min = 52.dp).padding(start = Text, end = Side),
            contentAlignment = Alignment.CenterStart,
        ) { BasicText(example, style = textStyle(21, 1.3f)) }
        Spacer(Modifier.height(12.dp))
    }
}

@Composable
private fun TextButton(text: String, onClick: () -> Unit) = Box(
    Modifier.heightIn(min = 48.dp).widthIn(min = 48.dp).clickable(role = Role.Button, onClick = onClick), contentAlignment = Alignment.CenterEnd,
) { BasicText(text, style = textStyle(15, 1.3f, Palette.Muted)) }

@Composable
private fun Remembering(subject: String?, onForget: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().thread(subject != null).padding(start = Text, end = Side).heightIn(min = 48.dp),
        Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
    ) {
        if (subject == null) BasicText("Nothing remembered", style = textStyle(15, 1.3f, Palette.Muted))
        else {
            BasicText("Remembering", style = textStyle(15, 1.3f))
            BasicText(subject, Modifier.weight(1f), style = textStyle(15, 1.3f, axes = Axes(650f, 100f)), maxLines = 1, overflow = TextOverflow.Ellipsis)
            TextButton("Forget", onForget)
        }
    }
}

@Composable
private fun Conversation(turns: List<Turn>) {
    val newestFirst = remember(turns) { turns.zip(threads(turns)).asReversed() }
    val list = rememberLazyListState()
    // The list holds its place when an item is added, which would leave a new message out of sight.
    LaunchedEffect(turns.size) { list.requestScrollToItem(0) }
    LazyColumn(Modifier.fillMaxSize(), list, reverseLayout = true, verticalArrangement = Arrangement.Bottom) {
        items(newestFirst, key = { it.first.id }) { (turn, thread) ->
            Column(Modifier.fillMaxWidth()) {
                Box(Modifier.fillMaxWidth().thread(thread.above).padding(start = Text, end = Side, bottom = 8.dp), contentAlignment = Alignment.CenterEnd) {
                    BasicText(turn.text, Modifier.widthIn(max = 280.dp), style = textStyle(16, 1.4f, Palette.Muted).copy(textAlign = TextAlign.End))
                }
                turn.reply?.let {
                    Box(Modifier.fillMaxWidth().thread(thread.above || thread.below).padding(start = Text, end = Side)) { ReplyBlock(it, turn.id, newest = turn.id == turns.last().id) }
                }
                Spacer(Modifier.fillMaxWidth().thread(thread.below).height(Gap))
            }
        }
    }
}

@Composable
private fun ReplyBlock(reply: Reply, id: Long, newest: Boolean) {
    var open by rememberSaveable(id) { mutableStateOf(false) }
    Column(Modifier.semantics { if (newest) liveRegion = LiveRegionMode.Polite }) {
        BasicText(reply.line, style = textStyle(23, 1.24f))
        FlowRow(Modifier.padding(top = 9.dp), horizontalArrangement = Arrangement.spacedBy(14.dp)) {
            val n = reply.named
            BasicText(n.label, Modifier.alignByBaseline(), style = textStyle(18, 1.2f, colorOf(n), axesFor(n.confidence.toFloat())))
            val how = if (reply.without != null) "used memory" else n.needed?.let { "${percent(n.confidence)}%, needs ${percent(it)}%" } ?: "${percent(n.confidence)}% sure"
            BasicText(how, Modifier.alignByBaseline(), style = textStyle(14, 1.4f))
            if (reply.action != "none") BasicText(reply.action, Modifier.alignByBaseline(), style = textStyle(14, 1.4f, Palette.Muted))
        }
        reply.without?.let { line ->
            Box(Modifier.heightIn(min = 48.dp).clickable(role = Role.Button) { open = !open }, contentAlignment = Alignment.CenterStart) {
                BasicText(if (open) "Without memory: $line" else "See it without memory", style = textStyle(14, 1.4f, Palette.Muted).copy(textDecoration = if (open) null else TextDecoration.Underline))
            }
        }
    }
}

/** Where the category appears on a pause. It keeps its height when empty, so the conversation never jumps. */
@Composable
private fun CategorySlot(named: Named?) {
    val ladder = rememberFontLadder()
    Box(
        Modifier.fillMaxWidth().padding(start = Text, end = Side).heightIn(min = 40.dp).semantics { liveRegion = LiveRegionMode.Polite },
        contentAlignment = Alignment.CenterStart,
    ) {
        if (named != null) {
            val final = axesFor(named.confidence.toFloat())
            val grown = remember(named) { Animatable(0f) }
            LaunchedEffect(named) { grown.animateTo(1f, tween(280, easing = EaseOut)) }
            val weight = LIGHTEST.weight + (final.weight - LIGHTEST.weight) * grown.value
            val finished = textStyle(CATEGORY_SIZE, 1.1f, colorOf(named), final)
            val style = if (grown.value >= 1f) finished else finished.at(ladder.last { it.axes.weight <= weight })
            BasicText(named.label, style = style)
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
private fun MessageBox(field: TextFieldState, focus: FocusRequester, canSend: Boolean, onDraftChange: (String) -> Unit, onSend: (String) -> Unit) {
    val report by rememberUpdatedState(onDraftChange)
    LaunchedEffect(field) { snapshotFlow { field.text.toString() }.collect { report(it) } }
    Column(Modifier.padding(horizontal = Side)) {
        Spacer(Modifier.fillMaxWidth().height(1.dp).background(Palette.Line))
        Row(Modifier.padding(vertical = 9.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
            BasicTextField(
                field,
                Modifier.weight(1f).focusRequester(focus).semantics { contentDescription = "Message" },
                textStyle = textStyle(18, 1.35f),
                lineLimits = TextFieldLineLimits.MultiLine(maxHeightInLines = 4),
                keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
                cursorBrush = SolidColor(Palette.Text),
                decorator = { text ->
                    Box(Modifier.fillMaxWidth().heightIn(min = 48.dp).padding(start = Text - Side), contentAlignment = Alignment.CenterStart) {
                        if (field.text.isEmpty()) BasicText("Type a message", style = textStyle(18, 1.35f, Palette.Muted))
                        text()
                    }
                },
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
