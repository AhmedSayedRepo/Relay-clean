package com.relay.operator

import android.content.Context
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.Button
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView

/** What covers the portal until the fingerprint (or face) is accepted. */
class LockScreen(context: Context) : LinearLayout(context) {
    private val look = Look.read(context)
    private val problem: TextView
    private val open: Button
    private val password: Button

    var onOpen: () -> Unit = {}
    var onPassword: () -> Unit = {}

    init {
        orientation = VERTICAL
        gravity = Gravity.CENTER_HORIZONTAL
        isClickable = true
        background = look.page()
        setPadding(dp(24), dp(24), dp(24), dp(24))

        addView(space(), LinearLayout.LayoutParams(0, 0, 1f))
        addView(
            ImageView(context).apply {
                setImageResource(R.drawable.ic_fingerprint)
                setColorFilter(look.link)
                setPadding(dp(22), dp(22), dp(22), dp(22))
                background = GradientDrawable().apply {
                    shape = GradientDrawable.OVAL
                    setColor(look.card)
                    setStroke(dp(1), look.rim)
                }
                elevation = dp(8).toFloat()
            },
            LinearLayout.LayoutParams(dp(104), dp(104))
        )
        addView(line(R.string.lock_title, 24f, look.ink, bold = true), wide(dp(20)))
        addView(line(R.string.lock_how, 16f, look.soft), wide(dp(8)))
        problem = line(R.string.lock_unavailable, 14f, look.soft).apply {
            visibility = INVISIBLE
        }
        addView(problem, wide(dp(16)))
        addView(space(), LinearLayout.LayoutParams(0, 0, 1f))

        open = Button(context).apply {
            setText(R.string.lock_open)
            isAllCaps = false
            textSize = 16f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(look.onBrand)
            background = look.button(dp(16).toFloat())
            elevation = dp(6).toFloat()
            stateListAnimator = null
            minHeight = dp(52)
            setOnClickListener { onOpen() }
        }
        addView(open, wide(0))
        password = Button(context).apply {
            setText(R.string.lock_password)
            isAllCaps = false
            textSize = 15f
            setTextColor(look.link)
            background = null
            stateListAnimator = null
            minHeight = dp(48)
            setOnClickListener { onPassword() }
        }
        addView(password, wide(dp(8)))
    }

    fun showProblem() {
        problem.visibility = VISIBLE
    }

    fun busy() {
        open.isEnabled = false
        password.isEnabled = false
    }

    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()

    private fun space() = android.view.View(context)

    private fun wide(top: Int) = LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply {
        topMargin = top
    }

    private fun line(text: Int, size: Float, color: Int, bold: Boolean = false) =
        TextView(context).apply {
            setText(text)
            textSize = size
            setTextColor(color)
            gravity = Gravity.CENTER
            if (bold) setTypeface(typeface, Typeface.BOLD)
        }
}
