package com.hands.agent

import android.graphics.Typeface
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.*

/** The small part of Markdown that chat answers use: headings, lists, bold, code, links. */
object Markdown {
  private val inline = Regex("\\*\\*(.+?)\\*\\*|`([^`\n]+)`|\\[([^\\]\n]+)]\\((https?://[^)\\s]+)\\)")

  fun render(text: String): CharSequence {
    val out = SpannableStringBuilder()
    var code = false
    for (line in text.split('\n')) {
      if (line.trimStart().startsWith("```")) { code = !code; continue }
      val from = out.length
      if (code) {
        out.append(line)
        span(out, TypefaceSpan("monospace"), from); span(out, BackgroundColorSpan(0x33FFFFFF), from)
      } else {
        val head = Regex("^#{1,6}\\s+").find(line)
        val body = when {
          head != null -> line.substring(head.value.length)
          Regex("^\\s*[-*]\\s+").containsMatchIn(line) -> line.replaceFirst(Regex("[-*]\\s+"), "• ")
          else -> line
        }
        inlineStyles(out, body)
        if (head != null) { span(out, StyleSpan(Typeface.BOLD), from); span(out, RelativeSizeSpan(1.15f), from) }
      }
      out.append('\n')
    }
    while (out.isNotEmpty() && out[out.length - 1] == '\n') out.delete(out.length - 1, out.length)
    return out
  }

  private fun inlineStyles(out: SpannableStringBuilder, line: String) {
    var at = 0
    for (m in inline.findAll(line)) {
      out.append(line.substring(at, m.range.first))
      val from = out.length
      val (bold, code, label, url) = m.destructured
      when {
        bold.isNotEmpty() -> { out.append(bold); span(out, StyleSpan(Typeface.BOLD), from) }
        code.isNotEmpty() -> { out.append(code); span(out, TypefaceSpan("monospace"), from) }
        else -> { out.append(label); span(out, URLSpan(url), from) }
      }
      at = m.range.last + 1
    }
    out.append(line.substring(at))
  }

  private fun span(out: SpannableStringBuilder, what: Any, from: Int) {
    if (out.length > from) out.setSpan(what, from, out.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
  }
}
