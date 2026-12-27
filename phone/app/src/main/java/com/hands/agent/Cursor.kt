package com.hands.agent

import android.content.Context
import android.graphics.*
import android.os.SystemClock
import android.widget.TextView
import kotlin.math.*

/** The SkyHand character: a dark brown pointer with a white face and white orbiting rings. */
class Cursor(c: Context) : TextView(c) {
  var busy = false
    set(value) { field = value; invalidate() }
  private val p = Paint(Paint.ANTI_ALIAS_FLAG)
  private val shade = 0xFF231610.toInt()
  private val arrow = Path().apply { moveTo(12f, 7.5f); lineTo(41f, 19.5f); quadTo(47f, 22f, 41.5f, 25f); lineTo(31f, 30.3f)
    quadTo(29.3f, 31.2f, 28.6f, 33f); lineTo(24.6f, 42.5f); quadTo(21.8f, 48.5f, 19.8f, 42f); lineTo(9f, 11.5f); quadTo(7f, 5.5f, 12f, 7.5f); close() }
  private val halo = RadialGradient(26f, 26f, 26f, intArrayOf(0x00231610, 0x00231610, 0x36231610, 0x00231610),
    floatArrayOf(0f, 0.55f, 0.84f, 1f), Shader.TileMode.CLAMP)
  private val coat = LinearGradient(8f, 6f, 34f, 40f, 0xFF4E372D.toInt(), 0xFF170D0A.toInt(), Shader.TileMode.CLAMP)

  private fun stroke(width: Float, color: Int) { p.style = Paint.Style.STROKE; p.strokeWidth = width; p.color = color }
  private fun fill(color: Int) { p.style = Paint.Style.FILL; p.color = color }

  override fun onDraw(g: Canvas) {
    val t = SystemClock.uptimeMillis() % 100000 / 1000f
    g.save(); g.scale(width / 52f, width / 52f)
    p.strokeCap = Paint.Cap.ROUND; p.strokeJoin = Paint.Join.ROUND
    // a soft shadow ring keeps the white rings visible on white screens
    val pulse = 1f + sin(t * if (busy) 7f else 2.5f) * 0.04f
    g.save(); g.scale(pulse, pulse, 26f, 26f)
    fill(Color.BLACK); p.shader = halo; g.drawCircle(26f, 26f, 26f, p); p.shader = null
    g.restore()

    val ring = RectF(4f, 4f, 48f, 48f)
    val turn = t * (if (busy) 420f else 120f) % 360f
    val sweep = if (busy) 110f else 60f
    stroke(3.6f, 0x80231610.toInt()); g.drawArc(ring, turn, sweep, false, p); g.drawArc(ring, turn + 180f, sweep, false, p)
    stroke(1.9f, Color.WHITE); g.drawArc(ring, turn, sweep, false, p); g.drawArc(ring, turn + 180f, sweep, false, p)
    for (i in 0..2) {
      val a = -t * (if (busy) 8f else 3f) + i * 2.094f
      val x = 26f + cos(a) * 22f; val y = 26f + sin(a) * 22f
      fill(0x99231610.toInt()); g.drawCircle(x, y, 2.6f, p)
      fill(Color.WHITE); g.drawCircle(x, y, 1.8f, p)
    }

    stroke(4.6f, 0x66000000); g.drawPath(arrow, p)
    fill(Color.BLACK); p.shader = coat; g.drawPath(arrow, p); p.shader = null
    stroke(1.8f, Color.WHITE); g.drawPath(arrow, p)

    // face
    val blink = if (t % 3f < 0.12f) 0.15f else 1f
    for ((x, y) in listOf(19f to 18f, 28f to 21.5f)) {
      fill(Color.WHITE); g.drawOval(x - 2.8f, y - 3.3f * blink, x + 2.8f, y + 3.3f * blink, p)
      if (blink == 1f) { fill(shade); g.drawCircle(x + 0.5f, y + 0.5f, 1.4f, p) }
    }
    fill(0xCCFF8FB8.toInt()); g.drawCircle(16f, 23.5f, 1.9f, p); g.drawCircle(28.5f, 27f, 1.9f, p)
    if (busy) { fill(Color.WHITE); g.drawOval(20f, 24f, 24.5f, 25.5f + 1.8f * (1f + sin(t * 10)), p) }
    else { stroke(1.7f, Color.WHITE); g.drawArc(RectF(19f, 21f, 26f, 27.5f), 35f, 105f, false, p) }

    if (busy) {
      fill(Color.WHITE); g.drawCircle(38f, 38f, 9f, p)
      stroke(1.2f, shade); g.drawCircle(38f, 38f, 9f, p)
      fill(shade); g.drawRoundRect(34.5f, 34.5f, 41.5f, 41.5f, 1.5f, 1.5f, p)
    }
    g.restore()
    if (isShown) postInvalidateDelayed(32)
  }

  override fun onVisibilityAggregated(visible: Boolean) { super.onVisibilityAggregated(visible); if (visible) invalidate() }
}
