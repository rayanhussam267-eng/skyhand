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
  private val arrow = Path().apply { moveTo(16f, 9f); cubicTo(12f, 7.6f, 8.2f, 11f, 9.4f, 15.2f); lineTo(18.6f, 43f)
    cubicTo(20.2f, 48f, 26f, 48.4f, 28f, 43.6f); lineTo(30.6f, 36.6f); cubicTo(31.6f, 34f, 33.2f, 32.4f, 35.8f, 31.4f)
    lineTo(42.6f, 29f); cubicTo(47.6f, 27f, 47.4f, 21f, 42.4f, 19.2f); close() }
  private val coat = LinearGradient(10f, 8f, 34f, 44f, 0xFF5A4035.toInt(), 0xFF170D0A.toInt(), Shader.TileMode.CLAMP)
  private val gloss = RadialGradient(17f, 14f, 17f, 0x55FFFFFF, 0x00FFFFFF, Shader.TileMode.CLAMP)

  private fun stroke(width: Float, color: Int) { p.style = Paint.Style.STROKE; p.strokeWidth = width; p.color = color }
  private fun fill(color: Int) { p.style = Paint.Style.FILL; p.color = color }

  override fun onDraw(g: Canvas) {
    val t = SystemClock.uptimeMillis() % 100000 / 1000f
    g.save(); g.scale(width / 52f, width / 52f)
    p.strokeCap = Paint.Cap.ROUND; p.strokeJoin = Paint.Join.ROUND
    if (busy) {                                  // rings only while it works, so it stays calm otherwise
      val ring = RectF(4f, 4f, 48f, 48f)
      val turn = t * 420f % 360f
      stroke(3.6f, 0x80231610.toInt()); g.drawArc(ring, turn, 90f, false, p); g.drawArc(ring, turn + 180f, 90f, false, p)
      stroke(1.9f, Color.WHITE); g.drawArc(ring, turn, 90f, false, p); g.drawArc(ring, turn + 180f, 90f, false, p)
    }

    // a real drop shadow, the body, a soft light from the top left, then the white edge
    fill(Color.BLACK); p.shader = coat; p.setShadowLayer(3.5f, 0f, 2.2f, 0x66000000); g.drawPath(arrow, p); p.clearShadowLayer()
    p.shader = gloss; g.drawPath(arrow, p); p.shader = null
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
