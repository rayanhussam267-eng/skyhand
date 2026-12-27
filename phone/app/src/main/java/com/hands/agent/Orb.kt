package com.hands.agent

import android.content.Context
import android.graphics.*
import android.os.SystemClock
import android.view.View
import kotlin.math.*

class Orb(c: Context) : View(c) {
  var style = 0
  var speed = 1f
  var busy = false
  var level = 0f
  var avatar: Bitmap? = null
  private val p = Paint(Paint.ANTI_ALIAS_FLAG)

  override fun onDraw(g: Canvas) {
    val t = SystemClock.uptimeMillis() % 1000000 / 1000f * speed * (if (busy) 2.5f else 1f)
    val cx = width / 2f; val cy = height / 2f; val r = min(cx, cy)
    val beat = 1f + sin(t * 3) * 0.08f + level / 60f
    p.style = Paint.Style.FILL; p.color = Color.WHITE; p.alpha = 255
    val pic = avatar
    if (pic != null) {
      val k = r * 0.85f * beat
      val path = Path().apply { addCircle(cx, cy, min(k, r), Path.Direction.CW) }
      g.save(); g.clipPath(path); g.rotate(sin(t * 2) * 8, cx, cy)
      g.drawBitmap(pic, null, RectF(cx - r, cy - r, cx + r, cy + r), p); g.restore()
    } else when (style) {
      0 -> { g.drawCircle(cx, cy, r * 0.3f * beat, p)
        for (i in 0..2) { val a = t * 2 + i * 2.09f; p.alpha = 200 - i * 40
          g.drawCircle(cx + cos(a) * r * 0.7f, cy + sin(a) * r * 0.7f, r * 0.14f, p) } }
      1 -> for (i in 0..4) { val h = r * (0.25f + 0.6f * abs(sin(t * 4 + i * 0.9f))) * min(beat, 1.2f); val x = cx + (i - 2) * r * 0.36f
        g.drawRoundRect(x - r * 0.11f, cy - h, x + r * 0.11f, cy + h, r, r, p) }
      2 -> { p.style = Paint.Style.STROKE; p.strokeWidth = r * 0.1f
        for (i in 0..2) { val k = (t * 0.6f + i / 3f) % 1f; p.alpha = (255 * (1 - k)).toInt(); g.drawCircle(cx, cy, r * k * 0.95f, p) } }
      else -> { val star = Path()
        for (i in 0..7) { val a = i * PI.toFloat() / 4 + t; val d = if (i % 2 == 0) r * 0.85f * min(beat, 1.15f) else r * 0.3f
          if (i == 0) star.moveTo(cx + cos(a) * d, cy + sin(a) * d) else star.lineTo(cx + cos(a) * d, cy + sin(a) * d) }
        star.close(); g.drawPath(star, p) }
    }
    postInvalidateOnAnimation()
  }
}
