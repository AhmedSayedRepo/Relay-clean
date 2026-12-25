@file:Suppress("ktlint:standard:function-naming")

package com.relay.agent.presentation.theme

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.LifecycleResumeEffect
import java.time.LocalTime
import kotlinx.coroutines.delay

/**
 * The glass look (the same as Mashaweer's) in the company's colours: a soft
 * page with pools of colour, cards with a light rim, a coloured header.
 */
@Immutable
data class Glass(
    val page: List<Color>,
    val cool: Color,
    val warm: Color,
    val header: List<Color>,
    val button: List<Color>,
    val onButton: Color,
    val card: List<Color>,
    val rim: Color,
    val shadow: Color
)

private val Brand = Color(0xFF103E46)
private val Brand2 = Color(0xFF185763)
private val Night = Color(0xFF061518)

/** [brand] and [accent] are the colours chosen in the settings; null: Relay's. */
fun glassFor(dark: Boolean, brand: Color?, accent: Color?, onBrand: Color?): Glass {
    val main = brand ?: Brand
    val second = if (brand == null) Brand2 else lerp(brand, Color.White, 0.1f)
    return if (dark) {
        val middle = lerp(second, Night, 0.66f)
        Glass(
            page = listOf(lerp(second, Night, 0.38f), middle, Night),
            cool = second,
            warm = (accent ?: Color(0xFFEDA06D)).copy(alpha = 0.16f),
            header = listOf(lerp(second, Color.White, 0.08f), lerp(main, Night, 0.2f)),
            button = listOf(lerp(main, Color.White, 0.22f), lerp(main, Color.White, 0.06f)),
            onButton = onBrand ?: Color.White,
            card = listOf(lerp(middle, Color.White, 0.14f), lerp(middle, Color.White, 0.08f)),
            rim = Color.White.copy(alpha = 0.18f),
            shadow = Color.Black
        )
    } else {
        Glass(
            page = listOf(Color(0xFFE9F2F0), Color(0xFFF4F3EE), Color(0xFFE9F1ED)),
            cool = second,
            warm = (accent ?: Color(0xFFF2A97A)).copy(alpha = 0.42f),
            header = listOf(lerp(second, Color.White, 0.1f), lerp(main, Color.Black, 0.18f)),
            button = listOf(lerp(second, Color.White, 0.1f), main),
            onButton = onBrand ?: Color.White,
            card = listOf(Color.White, Color(0xFFF7FAF9)),
            rim = Color.White,
            shadow = main
        )
    }
}

val LocalGlass = staticCompositionLocalOf { glassFor(false, null, null, null) }

/** "Auto": dark when the phone is in dark mode, and from 7 in the evening to 6
 * in the morning (as in the Mashaweer apps). */
fun autoDark(phoneDark: Boolean, hour: Int): Boolean = phoneDark || hour >= 19 || hour < 6

/** [autoDark] kept up to date: once a minute, and on coming back to the app. */
@Composable
fun rememberAutoDark(): Boolean {
    var hour by remember { mutableIntStateOf(LocalTime.now().hour) }
    LaunchedEffect(Unit) {
        while (true) {
            delay(60_000)
            hour = LocalTime.now().hour
        }
    }
    LifecycleResumeEffect(Unit) {
        hour = LocalTime.now().hour
        onPauseOrDispose { }
    }
    return autoDark(isSystemInDarkTheme(), hour)
}

/** Behind a whole screen. */
fun Modifier.glassPage(glass: Glass): Modifier = drawBehind {
    drawRect(Brush.verticalGradient(glass.page))
    fun pool(x: Float, y: Float, reach: Float, color: Color) {
        val center = Offset(size.width * x, size.height * y)
        val radius = size.width * reach
        drawRect(
            Brush.radialGradient(
                listOf(color, color.copy(alpha = 0f)),
                center = center,
                radius = radius
            )
        )
    }
    pool(0.95f, 0.24f, 0.9f, glass.warm)
    pool(0f, 0.46f, 1f, glass.cool.copy(alpha = 0.28f))
    pool(0.92f, 0.74f, 0.85f, glass.warm.copy(alpha = glass.warm.alpha * 0.6f))
    pool(0.05f, 0.98f, 1.1f, glass.cool.copy(alpha = 0.24f))
}

private fun Modifier.glassSurface(glass: Glass, shape: Shape, colors: List<Color>): Modifier =
    shadow(6.dp, shape, ambientColor = glass.shadow, spotColor = glass.shadow)
        .clip(shape)
        .background(Brush.verticalGradient(colors))

/** The fill of the main buttons: the company colour with a light from the top. */
fun Modifier.glassButton(glass: Glass, shape: Shape): Modifier =
    glassSurface(glass, shape, glass.button)

@Composable
fun GlassCard(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    val glass = LocalGlass.current
    val shape = RoundedCornerShape(20.dp)
    Surface(
        color = Color.Transparent,
        contentColor = MaterialTheme.colorScheme.onSurface,
        modifier = modifier
            .fillMaxWidth()
            .glassSurface(glass, shape, glass.card)
            .border(1.dp, glass.rim, shape)
    ) {
        Column(content = content)
    }
}

@Composable
fun GlassButton(
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    content: @Composable RowScope.() -> Unit
) {
    val glass = LocalGlass.current
    val shape = RoundedCornerShape(14.dp)
    Button(
        onClick = onClick,
        enabled = enabled,
        shape = shape,
        modifier = modifier
            .alpha(if (enabled) 1f else 0.5f)
            .glassButton(glass, shape),
        colors = ButtonDefaults.buttonColors(
            containerColor = Color.Transparent,
            contentColor = glass.onButton,
            disabledContainerColor = Color.Transparent,
            disabledContentColor = glass.onButton
        ),
        content = content
    )
}
