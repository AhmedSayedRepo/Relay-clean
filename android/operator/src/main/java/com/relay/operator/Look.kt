package com.relay.operator

import android.content.Context
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import androidx.core.content.edit
import androidx.core.graphics.ColorUtils
import androidx.core.graphics.toColorInt
import java.time.LocalTime

/**
 * The glass look for the app's own screens (lock, windows, "no internet"), in
 * the colour and theme the portal last reported.
 */
class Look(val brand: Int, val onBrand: Int, val dark: Boolean) {
    val ink: Int = if (dark) Color.WHITE else INK
    val soft: Int = if (dark) SOFT_DARK else SOFT
    val link: Int = if (dark) mix(brand, Color.WHITE, 0.6f) else brand
    val card: Int = if (dark) mix(brand, Color.BLACK, 0.45f) else Color.WHITE
    val rim: Int = if (dark) RIM_DARK else Color.WHITE

    /** Behind a whole screen: a soft wash of the company colour. */
    fun page(): GradientDrawable = gradient(
        if (dark) {
            intArrayOf(mix(brand, Color.WHITE, 0.14f), mix(brand, Color.BLACK, 0.55f), NIGHT)
        } else {
            intArrayOf(mix(brand, Color.WHITE, 0.82f), PAPER, mix(WARM, Color.WHITE, 0.72f))
        },
        0f
    )

    fun button(radius: Float): GradientDrawable = gradient(
        intArrayOf(mix(brand, Color.WHITE, 0.14f), brand, mix(brand, Color.BLACK, 0.2f)),
        radius
    )

    fun panel(radius: Float, stroke: Int): GradientDrawable = GradientDrawable().apply {
        setColor(card)
        cornerRadius = radius
        setStroke(stroke, rim)
    }

    private fun gradient(colors: IntArray, radius: Float) =
        GradientDrawable(GradientDrawable.Orientation.TR_BL, colors).apply {
            cornerRadius = radius
        }

    companion object {
        private val INK = "#132A2D".toColorInt()
        private val SOFT = "#56676A".toColorInt()
        private val SOFT_DARK = "#C4D8D5".toColorInt()
        private val PAPER = "#F4F3EE".toColorInt()
        private val NIGHT = "#06151A".toColorInt()
        private val WARM = "#F2A97A".toColorInt()
        private val DEFAULT_BRAND = "#103E46".toColorInt()
        private val RIM_DARK = "#33FFFFFF".toColorInt()
        private const val PREFS = "relay_look"
        private const val BRAND = "brand"
        private const val ON_BRAND = "on_brand"
        private const val THEME = "theme"

        fun mix(color: Int, toward: Int, share: Float): Int =
            ColorUtils.blendARGB(color, toward, share)

        fun read(context: Context): Look {
            val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            val phoneDark = context.resources.configuration.uiMode and
                Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES
            return Look(
                prefs.getInt(BRAND, DEFAULT_BRAND),
                prefs.getInt(ON_BRAND, Color.WHITE),
                darkLook(prefs.getString(THEME, null), phoneDark, LocalTime.now().hour)
            )
        }

        /** "#rrggbb", or anything else for Relay's own colour. */
        fun saveBrand(context: Context, color: String, text: String) {
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit {
                val brand = parse(color)
                if (brand == null) remove(BRAND) else putInt(BRAND, brand)
                val onBrand = parse(text)
                if (onBrand == null) remove(ON_BRAND) else putInt(ON_BRAND, onBrand)
            }
        }

        fun saveTheme(context: Context, theme: String) {
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit {
                putString(THEME, theme)
            }
        }

        private fun parse(value: String): Int? =
            if (value.matches(Regex("#[0-9a-fA-F]{6}"))) value.toColorInt() else null
    }
}
