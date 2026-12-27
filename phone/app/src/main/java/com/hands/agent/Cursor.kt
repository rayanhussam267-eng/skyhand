package com.hands.agent

import android.content.Context
import android.graphics.*
import android.os.SystemClock
import android.widget.TextView
import kotlin.math.*

class Cursor(c: Context) : TextView(c) {
  var busy = false
    set(value) { field = value; invalidate() }
  private val p = Paint(Paint.ANTI_ALIAS_FLAG)

  override fun onDraw(g: Canvas) {
    val u = width / 52f
    val t = SystemClock.uptimeMillis() % 100000 / 1000f
    val cx = 26 * u; val cy = 26 * u
    val pulse = 1f + sin(t * if (busy) 7f else 2.5f) * 0.07f
    p.style = Paint.Style.FILL
    p.shader = RadialGradient(cx, cy, 26 * u, intArrayOf(0x9A8A7CFF.toInt(), 0x4D4FD8FF, 0x004FD8FF), floatArrayOf(0f, 0.55f, 1f), Shader.TileMode.CLAMP)
    g.drawCircle(cx, cy, 26 * u * pulse, p)
    p.shader = null
    p.style = Paint.Style.STROKE; p.strokeWidth = 1.8f * u; p.strokeCap = Paint.Cap.ROUND
    p.shader = SweepGradient(cx, cy, intArrayOf(0xFF8A7CFF.toInt(), 0xFF4FD8FF.toInt(), 0xFFFF9AC6.toInt(), 0xFF8A7CFF.toInt()), null)
    val ring = RectF(cx - 22 * u, cy - 22 * u, cx + 22 * u, cy + 22 * u)
    val turn = t * (if (busy) 420f else 120f) % 360f
    g.drawArc(ring, turn, if (busy) 110f else 55f, false, p)
    g.drawArc(ring, turn + 180f, if (busy) 110f else 55f, false, p)
    p.shader = null; p.style = Paint.Style.FILL
    for (i in 0..2) {
      val a = -t * (if (busy) 8f else 3f) + i * 2.094f
      g.drawCircle(cx + cos(a) * 22 * u, cy + sin(a) * 22 * u, 1.7f * u, p)
    }
    val arrow = Path().apply { moveTo(8 * u, 6 * u); lineTo(45 * u, 21 * u); lineTo(29 * u, 29 * u); lineTo(22 * u, 45 * u); close() }
    p.pathEffect = CornerPathEffect(7 * u)
    p.shader = LinearGradient(8 * u, 6 * u, 36 * u, 40 * u, Color.WHITE, 0xFFB8A9FF.toInt(), Shader.TileMode.CLAMP)
    g.drawPath(arrow, p)
    p.shader = null
    p.style = Paint.Style.STROKE; p.strokeWidth = 2f * u; p.color = 0xFF0B1A2B.toInt(); p.shader = null
    g.drawPath(arrow, p)
    p.pathEffect = null
    // cute face
    val blink = if (t % 3f < 0.12f) 0.2f else 1f
    p.style = Paint.Style.FILL
    for ((x, y) in listOf(19f to 18f, 28f to 21.5f)) {
      p.color = 0xFF0B1A2B.toInt(); g.drawOval((x - 2.6f) * u, (y - 3.2f * blink) * u, (x + 2.6f) * u, (y + 3.2f * blink) * u, p)
      if (blink == 1f) { p.color = Color.WHITE; g.drawCircle((x + 0.8f) * u, (y - 1.2f) * u, 1f * u, p) }
    }
    p.color = 0x99FF7EB6.toInt(); g.drawCircle(16f * u, 23.5f * u, 2.2f * u, p); g.drawCircle(28.5f * u, 27f * u, 2.2f * u, p)
    p.color = 0xFF0B1A2B.toInt()
    if (busy) g.drawOval(20f * u, 24f * u, 24.5f * u, (25.5f + 1.8f * (1f + sin(t * 10))) * u, p)
    else { p.style = Paint.Style.STROKE; p.strokeWidth = 1.5f * u; g.drawArc(RectF(19 * u, 21 * u, 26 * u, 27.5f * u), 35f, 105f, false, p) }
    if (busy) {
      p.style = Paint.Style.FILL; p.color = Color.BLACK; g.drawCircle(38 * u, 38 * u, 9 * u, p)
      p.color = 0xFFBFE3FF.toInt(); g.drawRect(34.5f * u, 34.5f * u, 41.5f * u, 41.5f * u, p)
    }
    if (isShown) postInvalidateDelayed(32)
  }

  override fun onVisibilityAggregated(visible: Boolean) { super.onVisibilityAggregated(visible); if (visible) invalidate() }
}
