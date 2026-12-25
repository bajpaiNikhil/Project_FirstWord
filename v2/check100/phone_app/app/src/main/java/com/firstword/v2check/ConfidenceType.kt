package com.firstword.v2check

import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontSynthesis
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

/** Position in Roboto Flex's design space. */
data class Axes(val weight: Float, val width: Float)

/** The surer the model, the heavier and wider its answer is set. */
fun axesFor(confidence: Float): Axes {
    val k = ((confidence - 0.30f) / 0.70f).coerceIn(0f, 1f)
    return Axes(weight = 180 + 720 * k * k, width = 45 + 80 * k * k)
}

/** Rounds down, and never claims 100%. */
fun percent(confidence: Double) = (confidence * 100 + 0.0001).toInt().coerceAtMost(99)

const val CATEGORY_SIZE = 25
val LIGHTEST = Axes(100f, 25f)
private const val STEPS = 12

/** One ready-made cut of the font on the way from thin to heavy. */
class Step(val axes: Axes, val family: FontFamily)

/** Building a new font on every frame would stutter, so the animation moves through these. */
fun fontLadder(): List<Step> = List(STEPS) {
    val t = it / (STEPS - 1f)
    val axes = Axes(LIGHTEST.weight + (900 - LIGHTEST.weight) * t, LIGHTEST.width + (125 - LIGHTEST.width) * t)
    Step(axes, flex(axes, CATEGORY_SIZE.sp))
}

/** The same text in this step's cut, at the cut's own weight and with no fake bold. */
fun TextStyle.at(step: Step): TextStyle = copy(
    fontFamily = step.family, fontWeight = FontWeight(step.axes.weight.toInt()), fontSynthesis = FontSynthesis.None,
)
