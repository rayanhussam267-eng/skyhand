package com.hands.agent

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.view.Gravity
import android.view.View
import android.view.WindowInsets
import android.widget.LinearLayout
import android.widget.TextView

/** Colors and small view builders shared by the screens: white, warm browns, a few bright touches. */
object Ui {
  const val WHITE = Color.WHITE
  val INK = 0xFF1C1311.toInt()
  val BROWN = 0xFF33231D.toInt()
  val SOFT = 0xFFF7F3F0.toInt()
  val LINE = 0xFFEBE3DD.toInt()
  val MUTED = 0xFF5F534E.toInt()
  val GLASS = 0x99FFFFFF.toInt()                 // frosted cards over the wallpaper
  val CORAL = 0xFFFF7A59.toInt()
  val VIOLET = 0xFF7C6CF2.toInt()
  val SKY = 0xFF3DBBEA.toInt()
  val PINK = 0xFFFF8FB8.toInt()
  val SUN = 0xFFFFB23E.toInt()
}

fun Context.dp(v: Int) = (v * resources.displayMetrics.density).toInt()

fun Context.shape(fill: Int, radius: Int = 18, stroke: Int = 0) = GradientDrawable().apply {
  setColor(fill); cornerRadius = dp(radius) * 1.5f
  if (fill == Ui.GLASS) setStroke(dp(1), 0xCCFFFFFF.toInt()) else if (stroke != 0) setStroke(dp(1), stroke)
}

fun Context.tappable(fill: Int, radius: Int = 18, stroke: Int = 0) =
  RippleDrawable(ColorStateList.valueOf(0x22806050), shape(fill, radius, stroke), shape(Color.BLACK, radius))

fun Context.label(t: CharSequence, size: Float, color: Int = Ui.INK, bold: Boolean = false) = TextView(this).apply {
  text = t; textSize = size; setTextColor(color); textDirection = View.TEXT_DIRECTION_FIRST_STRONG; setLineSpacing(0f, 1.15f)
  if (bold) setTypeface(typeface, android.graphics.Typeface.BOLD)
}

/** A rounded button: dark when [dark], otherwise white with a thin border. */
fun Context.pill(t: String, dark: Boolean = false, size: Float = 14f, click: (TextView) -> Unit = {}) =
  label(t, size, if (dark) Ui.WHITE else Ui.INK, dark).apply {
    gravity = Gravity.CENTER; setPadding(dp(14), dp(10), dp(14), dp(10))
    background = tappable(if (dark) Ui.BROWN else Ui.GLASS, 22, if (dark) 0 else Ui.LINE)
    setOnClickListener { click(this) }
  }

/** Keeps a screen clear of the status bar, navigation bar and keyboard. */
fun LinearLayout.fitBars(side: Int, top: Int, bottom: Int) {
  setOnApplyWindowInsetsListener { v, insets ->
    val bars = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.ime())
    v.setPadding(context.dp(side) + bars.left, context.dp(top) + bars.top, context.dp(side) + bars.right, context.dp(bottom) + bars.bottom)
    WindowInsets.CONSUMED
  }
}
