package com.relay.operator

import android.app.Activity
import android.app.Dialog
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.Window
import android.widget.Button
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.graphics.drawable.toDrawable

/**
 * The Operator app's own window, in place of Android's plain one: a rounded
 * card with a round icon badge, a bold centred title, softer body text, any
 * extra content, then a filled brand button with a quiet one beside it.
 */
class RelayDialog private constructor(
    val dialog: Dialog,
    val body: TextView,
    val primary: Button,
    val secondary: Button?
) {
    fun dismiss() = dialog.dismiss()

    companion object {
        @Suppress("LongParameterList")
        fun show(
            activity: Activity,
            icon: Drawable?,
            title: CharSequence,
            body: CharSequence,
            primary: CharSequence,
            secondary: CharSequence?,
            extra: View? = null,
            tintIcon: Boolean = false,
            cancelable: Boolean = true,
            onPrimary: (RelayDialog) -> Unit,
            onSecondary: (RelayDialog) -> Unit = { it.dismiss() }
        ): RelayDialog {
            val density = activity.resources.displayMetrics.density
            fun dp(value: Int) = (value * density).toInt()
            val look = Look.read(activity)

            val badge = FrameLayout(activity).apply {
                background = GradientDrawable().apply {
                    shape = GradientDrawable.OVAL
                    setColor(Look.mix(look.link, look.card, 0.86f))
                }
                layoutParams = LinearLayout.LayoutParams(dp(72), dp(72)).apply {
                    gravity = Gravity.CENTER_HORIZONTAL
                    bottomMargin = dp(16)
                }
                addView(
                    ImageView(activity).apply {
                        setImageDrawable(icon)
                        if (tintIcon) setColorFilter(look.link)
                    },
                    FrameLayout.LayoutParams(dp(44), dp(44), Gravity.CENTER)
                )
            }
            val heading = TextView(activity).apply {
                text = title
                textSize = 20f
                setTypeface(typeface, Typeface.BOLD)
                setTextColor(look.ink)
                gravity = Gravity.CENTER
            }
            val message = TextView(activity).apply {
                text = body
                textSize = 15f
                setTextColor(look.soft)
                gravity = Gravity.CENTER
                setLineSpacing(0f, 1.25f)
                layoutParams = LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT
                ).apply { topMargin = dp(8) }
            }
            val main = Button(activity).apply {
                text = primary
                isAllCaps = false
                textSize = 15f
                setTextColor(look.onBrand)
                setTypeface(typeface, Typeface.BOLD)
                background = look.button(dp(14).toFloat())
                elevation = dp(4).toFloat()
                stateListAnimator = null
                minHeight = dp(48)
                setPadding(dp(20), 0, dp(20), 0)
            }
            val quiet = secondary?.let {
                Button(activity).apply {
                    text = it
                    isAllCaps = false
                    textSize = 15f
                    setTextColor(look.link)
                    background = null
                    stateListAnimator = null
                    minHeight = dp(48)
                    setPadding(dp(16), 0, dp(16), 0)
                }
            }
            val buttons = LinearLayout(activity).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.END or Gravity.CENTER_VERTICAL
                layoutParams = LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT
                ).apply { topMargin = dp(24) }
                quiet?.let { addView(it) }
                addView(
                    main,
                    LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.WRAP_CONTENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT
                    ).apply { marginStart = dp(8) }
                )
            }
            val card = LinearLayout(activity).apply {
                orientation = LinearLayout.VERTICAL
                background = look.panel(dp(28).toFloat(), dp(1))
                setPadding(dp(24), dp(28), dp(24), dp(20))
                addView(badge)
                addView(heading)
                addView(message)
                extra?.let {
                    addView(
                        it,
                        LinearLayout.LayoutParams(
                            ViewGroup.LayoutParams.MATCH_PARENT,
                            ViewGroup.LayoutParams.WRAP_CONTENT
                        ).apply { topMargin = dp(16) }
                    )
                }
                addView(buttons)
            }
            val dialog = Dialog(activity).apply {
                requestWindowFeature(Window.FEATURE_NO_TITLE)
                setContentView(card)
                setCancelable(cancelable)
                window?.setBackgroundDrawable(Color.TRANSPARENT.toDrawable())
            }
            val handle = RelayDialog(dialog, message, main, quiet)
            main.setOnClickListener { onPrimary(handle) }
            quiet?.setOnClickListener { onSecondary(handle) }
            dialog.show()
            // After show(): some phones reset the window size when it opens.
            dialog.window?.setLayout(
                minOf(activity.resources.displayMetrics.widthPixels - dp(48), dp(400)),
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
            return handle
        }
    }
}
