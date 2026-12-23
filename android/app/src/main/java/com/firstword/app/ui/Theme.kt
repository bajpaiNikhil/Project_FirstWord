package com.firstword.app.ui

import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.sp
import com.firstword.app.R
import com.firstword.app.chat.Tone

object Palette {
    val Background = Color(0xFF0F4152)
    val Text = Color(0xFFEAF4F1)
    val Muted = Color(0xFFA9D0D4)
    val Urgent = Color(0xFFFFA38A)
    val Normal = Color(0xFF9FD8FF)
    val Line = Color(0xFF6FA3AB)

    fun of(tone: Tone) = when (tone) {
        Tone.URGENT -> Urgent
        Tone.NORMAL -> Normal
        Tone.MUTED -> Muted
    }
}

/** One cut of Roboto Flex. [size] picks the optical size, which keeps small text open and large text tight. */
@OptIn(ExperimentalTextApi::class)
fun flex(axes: Axes, size: TextUnit): FontFamily = FontFamily(
    Font(
        R.font.roboto_flex,
        weight = FontWeight(axes.weight.toInt()),
        variationSettings = FontVariation.Settings(
            FontVariation.weight(axes.weight.toInt()),
            FontVariation.width(axes.width),
            FontVariation.opticalSizing(size),
        ),
    ),
)

@Composable
fun textStyle(size: Int, line: Float, color: Color = Palette.Text, axes: Axes = Axes(400f, 100f)): TextStyle {
    val family = remember(axes, size) { flex(axes, size.sp) }
    return TextStyle(color, size.sp, FontWeight(axes.weight.toInt()), fontFamily = family, lineHeight = (size * line).sp)
}
