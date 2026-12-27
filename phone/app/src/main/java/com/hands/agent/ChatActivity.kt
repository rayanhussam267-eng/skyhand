package com.hands.agent

import android.app.Activity
import android.app.AlertDialog
import android.content.*
import android.graphics.*
import android.net.Uri
import android.os.Bundle
import android.provider.MediaStore
import android.provider.OpenableColumns
import android.speech.RecognizerIntent
import android.speech.tts.TextToSpeech
import android.text.Editable
import android.text.TextWatcher
import android.text.method.LinkMovementMethod
import android.util.Base64
import android.view.*
import android.widget.*
import org.json.*
import java.io.ByteArrayOutputStream
import java.io.File
import java.net.URL
import javax.net.ssl.HttpsURLConnection

class ChatActivity : Activity() {
  private class Attachment(val label: String, val mime: String, val data: ByteArray)
  private class Persona(val id: String, val title: String, val prompt: String)

  private val personas = listOf(
    Persona("general", "عام", ""),
    Persona("teacher", "مدرّس", "Teach: explain step by step with a simple example, then check understanding with one short question."),
    Persona("coder", "مبرمج", "You are an expert programmer. Give working code in fenced blocks and explain only what matters."),
    Persona("translator", "مترجم", "You are a translator. Translate what the user sends: Arabic to English, anything else to Arabic. Keep tone."),
    Persona("writer", "كاتب", "You are a writing coach. Write polished text ready to copy, and offer one alternative tone."),
    Persona("chef", "طبّاخ", "You are a home cook. Give ingredients with amounts, then short numbered steps."))

  private lateinit var list: LinearLayout
  private lateinit var scroll: ScrollView
  private lateinit var input: EditText
  private lateinit var chips: LinearLayout
  private lateinit var sendButton: TextView
  private lateinit var down: TextView
  private lateinit var status: TextView
  private lateinit var roles: LinearLayout
  private var history = JSONArray()
  private var current = 0L
  private val attached = ArrayList<Attachment>()
  private var reading = 0                       // files still being read
  @Volatile private var connection: HttpsURLConnection? = null
  @Volatile private var stopped = false
  private var busy = false
  private var camera: Uri? = null
  private var tts: TextToSpeech? = null

  private val settings get() = getSharedPreferences("p", MODE_PRIVATE)
  private val saved get() = getSharedPreferences("chat", MODE_PRIVATE)
  private val myName get() = settings.getString("name", null)?.ifBlank { null } ?: "سكاي"
  private val smart get() = settings.getBoolean("chatSmart", false)
  private val suggest get() = settings.getBoolean("chatSuggest", true)
  private val textSize get() = settings.getFloat("chatText", 16f)
  private val persona get() = personas.firstOrNull { it.id == settings.getString("persona", "general") } ?: personas[0]
  private fun toast(t: String) = Toast.makeText(this, t, Toast.LENGTH_SHORT).show()
  private fun column() = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
  private fun sideways(row: View) = HorizontalScrollView(this).apply { isHorizontalScrollBarEnabled = false; addView(row) }

  // ---------- saved chats ----------
  private fun chats() = JSONArray(saved.getString("chats", "[]"))
  private fun all() = chats().let { a -> (0 until a.length()).map { a.getJSONObject(it) } }
  private fun write(items: List<JSONObject>) {
    val text = JSONArray(items).toString()
    saved.edit().putString("chats", text).apply()
    // delete attachment files that no chat points to any more
    filesDir.listFiles()?.filter { it.name.startsWith("att_") && !text.contains(it.name) }?.forEach { it.delete() }
  }
  private fun store() {
    val old = all()
    val mine = old.firstOrNull { it.getLong("id") == current } ?: JSONObject().put("id", current)
    val rest = old.filter { it.getLong("id") != current }
    write((if (history.length() > 0) listOf(mine.put("messages", history)) else emptyList()) +
      rest.filter { it.optBoolean("pinned") } + rest.filter { !it.optBoolean("pinned") }.take(60))
  }
  private fun parts(m: JSONObject) = m.getJSONArray("parts")
  private fun textOf(m: JSONObject) = (0 until parts(m).length()).joinToString("") { parts(m).getJSONObject(it).optString("text") }
  private fun labelsOf(m: JSONObject) = (0 until parts(m).length()).mapNotNull { parts(m).getJSONObject(it).optJSONObject("fileRef")?.optString("label") }
  private fun titleOf(c: JSONObject) = c.optString("title").ifBlank {
    c.getJSONArray("messages").optJSONObject(0)?.let { textOf(it).replace('\n', ' ').take(42) }.orEmpty().ifBlank { "محادثة" } }

  private fun fresh() { current = System.currentTimeMillis(); history = JSONArray(); load() }
  private fun open(c: JSONObject) { current = c.getLong("id"); history = c.getJSONArray("messages"); load() }

  private fun pickChat() {
    if (busy) return toast("لحظة لحد ما يخلص الرد")
    if (chats().length() == 0) return toast("ما في محادثات محفوظة")
    val box = column().apply { setPadding(dp(16), dp(12), dp(16), dp(4)) }
    val search = EditText(this).apply { hint = "دوّر بمحادثاتك"; isSingleLine = true; setTextColor(Ui.INK); setHintTextColor(Ui.MUTED)
      background = shape(Ui.SOFT, 14); setPadding(dp(14), dp(12), dp(14), dp(12)) }
    val rows = column()
    box.addView(search)
    box.addView(ScrollView(this).apply { addView(rows) }, LinearLayout.LayoutParams(-1, dp(380)).apply { topMargin = dp(8) })
    val dialog = AlertDialog.Builder(this).setTitle("محادثاتك").setView(box).setNegativeButton("سكّر", null).create()
    fun fill() {
      rows.removeAllViews()
      val q = search.text.toString().trim()
      all().filter { c -> q.isEmpty() || titleOf(c).contains(q, true) || (0 until c.getJSONArray("messages").length()).any {
        textOf(c.getJSONArray("messages").getJSONObject(it)).contains(q, true) } }
        .sortedByDescending { it.optBoolean("pinned") }.forEach { c ->
          val row = pill((if (c.optBoolean("pinned")) "• " else "") + titleOf(c)) { dialog.dismiss(); open(c) }
          row.gravity = Gravity.START; row.maxLines = 1
          row.setOnLongClickListener { chatMenu(c) { fill() }; true }
          rows.addView(row, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(6) })
        }
      rows.addView(label("كبسة طويلة على أي محادثة: تثبيت أو تسمية أو مسح", 12f, Ui.MUTED))
    }
    search.addTextChangedListener(object : TextWatcher {
      override fun afterTextChanged(s: Editable?) = fill()
      override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
      override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
    })
    fill(); dialog.show()
  }

  private fun chatMenu(c: JSONObject, done: () -> Unit) {
    val id = c.getLong("id")
    fun change(edit: (JSONObject) -> Unit) { write(all().onEach { if (it.getLong("id") == id) edit(it) }); done() }
    AlertDialog.Builder(this).setItems(arrayOf(if (c.optBoolean("pinned")) "فك التثبيت" else "ثبّت", "سمّيها", "امسح")) { _, i ->
      when (i) {
        0 -> change { it.put("pinned", !c.optBoolean("pinned")) }
        1 -> {
          val name = EditText(this).apply { setText(titleOf(c)) }
          AlertDialog.Builder(this).setTitle("اسم المحادثة").setView(name)
            .setPositiveButton("حفظ") { _, _ -> change { it.put("title", name.text.toString().trim()) } }.show()
        }
        else -> { write(all().filter { it.getLong("id") != id }); if (id == current) fresh(); done() }
      }
    }.show()
  }

  // ---------- messages ----------
  private fun plainText(text: CharSequence, color: Int) = label(text, textSize, color).apply {
    setLinkTextColor(Ui.VIOLET); movementMethod = LinkMovementMethod.getInstance() }

  /** Words as formatted text, code blocks as dark cards with their own copy button. */
  private fun answerView(box: LinearLayout, text: String) {
    box.removeAllViews()
    text.split("```").forEachIndexed { i, piece ->
      if (i % 2 == 0) {
        if (piece.isNotBlank()) box.addView(plainText(Markdown.render(piece.trim('\n')), Ui.INK))
      } else {
        val language = piece.substringBefore('\n', "").trim()
        val code = (if (piece.contains('\n')) piece.substringAfter('\n') else piece).trimEnd()
        val card = column().apply { background = shape(0xFF211712.toInt(), 16); setPadding(dp(14), dp(8), dp(14), dp(12)); layoutDirection = View.LAYOUT_DIRECTION_LTR }
        card.addView(label("نسخ" + if (language.isEmpty()) "" else "   $language", 12f, 0xFFCDBBB2.toInt()).apply { setPadding(0, dp(4), 0, dp(8)); setOnClickListener { copy(code) } })
        card.addView(sideways(label(code, textSize - 3, 0xFFFFF6F1.toInt()).apply { typeface = Typeface.MONOSPACE; textDirection = View.TEXT_DIRECTION_LTR; setHorizontallyScrolling(true); setPadding(0, 0, dp(16), 0) }))
        box.addView(card, LinearLayout.LayoutParams(-1, -2).apply { setMargins(0, dp(8), 0, dp(8)) })
      }
    }
  }

  private fun mineBubble(text: String, labels: List<String>): TextView {
    val head = labels.joinToString("") { "مرفق: $it\n" }
    val v = plainText(head + text, Ui.WHITE).apply {
      background = shape(Ui.BROWN, 22); setPadding(dp(16), dp(11), dp(16), dp(11)); maxWidth = resources.displayMetrics.widthPixels - dp(80) }
    list.addView(v, LinearLayout.LayoutParams(-2, -2).apply { gravity = Gravity.END; topMargin = dp(8); bottomMargin = dp(8) })
    return v
  }

  private fun theirs(): LinearLayout {
    val head = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
    head.addView(ImageView(this).apply { setImageResource(R.drawable.cursor) }, LinearLayout.LayoutParams(dp(24), dp(24)))
    head.addView(label(myName, 12f, Ui.MUTED, true).apply { setPadding(dp(4), 0, dp(4), 0) })
    list.addView(head, LinearLayout.LayoutParams(-2, -2).apply { gravity = Gravity.START; topMargin = dp(6) })
    val box = column().apply { setPadding(dp(4), dp(2), dp(4), dp(2)) }
    list.addView(box, LinearLayout.LayoutParams(-1, -2))
    return box
  }

  private fun toBottom() = scroll.post { scroll.fullScroll(View.FOCUS_DOWN) }

  private fun welcome() {
    val face = Cursor(this)
    list.addView(face, LinearLayout.LayoutParams(dp(92), dp(92)).apply { gravity = Gravity.CENTER_HORIZONTAL; topMargin = dp(18) })
    list.addView(label("كيف بقدر أساعدك؟", 23f, Ui.INK, true).apply { gravity = Gravity.CENTER; setPadding(0, dp(8), 0, dp(14)) })
    val ideas = listOf(
      Triple(Ui.VIOLET, "لخّص رابط أو مقال", "لخّصلي هاد الرابط: "), Triple(Ui.SKY, "افهم صورة", ""),
      Triple(Ui.CORAL, "اكتب رسالة", "ساعدني أكتب رسالة لـ "), Triple(Ui.SUN, "رتّب يومي", "رتّبلي يومي، عندي: "),
      Triple(Ui.PINK, "أخبار اليوم", "شو أهم أخبار اليوم؟"), Triple(0xFF3CB878.toInt(), "اختبرني", "اعملي اختبار قصير من ٥ أسئلة، سؤال سؤال، بموضوع: "))
    ideas.chunked(2).forEach { pair ->
      val row = LinearLayout(this)
      pair.forEach { (color, name, start) ->
        val tile = column().apply { background = tappable(Ui.SOFT, 20); setPadding(dp(14), dp(12), dp(14), dp(12))
          setOnClickListener {
            if (start.isEmpty()) pickAttachment()
            else if (start.endsWith("؟")) { input.setText(start); send() }
            else { input.setText(start); input.setSelection(input.length()); input.requestFocus()
              getSystemService(android.view.inputmethod.InputMethodManager::class.java).showSoftInput(input, 0) }
          } }
        tile.addView(View(this).apply { background = shape(color, 5) }, LinearLayout.LayoutParams(dp(10), dp(10)).apply { bottomMargin = dp(8) })
        tile.addView(label(name, 13f, Ui.INK, true))
        row.addView(tile, LinearLayout.LayoutParams(0, -1, 1f).apply { setMargins(dp(4), 0, dp(4), 0) })
      }
      list.addView(row, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(8) })
    }
  }

  private fun load() {
    list.removeAllViews()
    if (history.length() == 0) welcome()
    for (i in 0 until history.length()) {
      val m = history.getJSONObject(i)
      if (m.getString("role") == "user") {
        mineBubble(textOf(m), labelsOf(m)).setOnLongClickListener { menu(i, true); true }
      } else {
        val box = theirs()
        answerView(box, textOf(m))
        actions(i)
      }
    }
    toBottom()
  }

  private fun actions(i: Int) {
    val m = history.getJSONObject(i)
    val text = textOf(m)
    val row = LinearLayout(this).apply { layoutDirection = View.LAYOUT_DIRECTION_RTL }
    fun small(t: String, click: () -> Unit) = row.addView(label(t, 12f, Ui.MUTED).apply {
      setPadding(dp(9), dp(6), dp(9), dp(8)); setOnClickListener { click() } })
    small("نسخ") { copy(text) }
    small("اقرأ") { speak(text) }
    small("شارك") { share(text) }
    val last = i == history.length() - 1
    if (last) {
      small("أعد") { regenerate() }
      small("أقصر") { follow("اختصر آخر رد") }
      small("فصّل") { follow("فصّل أكثر بآخر رد") }
      small("أبسط") { follow("اشرح آخر رد بطريقة أبسط") }
    }
    small("⋯") { menu(i, false) }
    list.addView(sideways(row))
    val next = m.optJSONArray("next")
    if (last && suggest && next != null) for (k in 0 until next.length()) {
      val question = next.getString(k)
      list.addView(pill("↩ $question", false, 13f) { follow(question) },
        LinearLayout.LayoutParams(-2, -2).apply { gravity = Gravity.START; bottomMargin = dp(6) })
    }
  }

  private fun follow(words: String) { if (!busy) { input.setText(words); send() } }

  private fun menu(i: Int, mine: Boolean) {
    val text = textOf(history.getJSONObject(i))
    val items = mutableListOf<Pair<String, () -> Unit>>("نسخ" to { copy(text) }, "اختار جزء من النص" to { select(text) }, "مشاركة" to { share(text) })
    if (mine) items.add("عدّل وأعد الإرسال" to { if (!busy) { restore(history.getJSONObject(i)); truncate(i) } })
    else items.add("نفّذ هاد على التلفون" to { onPhone(text) })
    items.add("احذف من هون" to { truncate(i - if (mine) 0 else 1) })
    AlertDialog.Builder(this).setItems(items.map { it.first }.toTypedArray()) { _, k -> items[k].second() }.show()
  }

  private fun select(t: String) {
    val v = label(t, textSize).apply { setTextIsSelectable(true); setPadding(dp(20), dp(12), dp(20), dp(12)) }
    AlertDialog.Builder(this).setView(ScrollView(this).apply { addView(v) }).setPositiveButton("تمام", null).show()
  }
  private fun copy(t: String) {
    (getSystemService(CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("chat", t)); toast("اننسخ")
  }
  private fun share(t: String) =
    startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, t), "مشاركة"))
  private fun speak(t: String) {
    val v = tts
    if (v != null && v.isSpeaking) { v.stop(); return }
    val words = t.replace(Regex("[*#`]"), "").take(3900)
    if (v != null) { v.speak(words, TextToSpeech.QUEUE_FLUSH, null, "a"); return }
    tts = TextToSpeech(this) { tts?.setLanguage(java.util.Locale("ar")); tts?.speak(words, TextToSpeech.QUEUE_FLUSH, null, "a") }
  }

  private fun onPhone(text: String) {
    val agent = AgentService.instance ?: return toast("فعّل «إمكانية الوصول» أول")
    moveTaskToBack(true)
    agent.command(text.take(1500), 600)
  }

  // put a message's words and files back in the input, to edit or ask again
  private fun restore(m: JSONObject) {
    input.setText(textOf(m)); attached.clear()
    for (i in 0 until parts(m).length()) parts(m).getJSONObject(i).optJSONObject("fileRef")?.let {
      val f = File(filesDir, it.getString("name"))
      if (f.exists()) attached.add(Attachment(it.getString("label"), it.getString("mime"), f.readBytes()))
    }
    showAttached()
  }
  private fun truncate(i: Int) {
    if (busy) return
    while (history.length() > maxOf(i, 0)) history.remove(history.length() - 1)
    store(); load()
  }
  private fun regenerate() {
    if (busy || history.length() < 2) return
    restore(history.getJSONObject(history.length() - 2))
    history.remove(history.length() - 1); history.remove(history.length() - 1); load(); send()
  }

  // ---------- attachments ----------
  private fun showAttached() {
    chips.removeAllViews()
    attached.toList().forEach { a ->
      chips.addView(pill("${a.label.take(18)}  ✕") { attached.remove(a); showAttached() },
        LinearLayout.LayoutParams(-2, -2).apply { marginEnd = dp(6); bottomMargin = dp(6) })
    }
    updateSend()
  }

  private fun pickAttachment() {
    AlertDialog.Builder(this).setItems(arrayOf("صور", "كاميرا", "ملف PDF أو نص", "الصق من الحافظة")) { _, i ->
      try {
        when (i) {
          0 -> startActivityForResult(Intent(Intent.ACTION_GET_CONTENT).setType("image/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true), 2)
          1 -> {
            camera = contentResolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, ContentValues().apply {
              put(MediaStore.Images.Media.DISPLAY_NAME, "skyhand_${System.currentTimeMillis()}.jpg"); put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg") })
            startActivityForResult(Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, camera), 3)
          }
          2 -> startActivityForResult(Intent(Intent.ACTION_GET_CONTENT).setType("*/*")
            .putExtra(Intent.EXTRA_MIME_TYPES, arrayOf("application/pdf", "text/*", "application/json")), 2)
          else -> {
            val clip = (getSystemService(CLIPBOARD_SERVICE) as ClipboardManager).primaryClip?.getItemAt(0)?.coerceToText(this)
            if (clip.isNullOrBlank()) toast("الحافظة فاضية") else { input.append(clip); input.setSelection(input.length()) }
          }
        }
      } catch (e: ActivityNotFoundException) { toast("ما في تطبيق يفتح هاد") }
    }.show()
  }

  private fun attach(uri: Uri) {
    reading++
    Thread {
      val result = try { Result.success(read(uri)) } catch (e: Exception) { Result.failure<Attachment>(e) }
        catch (e: OutOfMemoryError) { Result.failure<Attachment>(IllegalStateException("الملف كبير كثير")) }
      runOnUiThread {
        reading--
        result.onSuccess {
          if (attached.sumOf { a -> a.data.size } + it.data.size > 14_000_000) toast("المرفقات كبيرة، ابعتها على دفعات")
          else { attached.add(it); showAttached() }
        }.onFailure { toast(it.message ?: "ما قدرت أقرأ الملف") }
      }
    }.start()
  }

  private fun read(uri: Uri): Attachment {
    var name = "ملف"
    contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { if (it.moveToFirst()) name = it.getString(0) ?: name }
    val type = contentResolver.getType(uri).orEmpty()
    if (type.startsWith("image/")) {
      val bitmap = ImageDecoder.decodeBitmap(ImageDecoder.createSource(contentResolver, uri)) { d, info, _ ->
        d.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
        val side = maxOf(info.size.width, info.size.height)
        if (side > 1600) d.setTargetSize(info.size.width * 1600 / side, info.size.height * 1600 / side)
      }
      val out = ByteArrayOutputStream(); bitmap.compress(Bitmap.CompressFormat.JPEG, 80, out)
      return Attachment(name, "image/jpeg", out.toByteArray())
    }
    val mime = if (type == "application/pdf") type
      else if (type.startsWith("text/") || type == "application/json") "text/plain"
      else error("هاد النوع مش مدعوم. بقدر أقرأ الصور وPDF والملفات النصية")
    val bytes = contentResolver.openInputStream(uri)!!.use { stream ->
      val out = ByteArrayOutputStream(); val chunk = ByteArray(65536)
      while (true) {
        val n = stream.read(chunk); if (n < 0) break
        out.write(chunk, 0, n)
        if (out.size() > 12_000_000) error("الملف أكبر من 12 ميغا")
      }
      out.toByteArray()
    }
    return Attachment(name, mime, bytes)
  }

  // ---------- asking Gemini ----------
  // history holds file names; the request needs the bytes. Old files are dropped to stay under the size limit.
  private fun contents(): JSONArray {
    var budget = 15_000_000L
    val out = arrayOfNulls<JSONObject>(history.length())
    for (i in history.length() - 1 downTo 0) {
      val m = history.getJSONObject(i); val p = JSONArray()
      for (j in 0 until parts(m).length()) {
        val part = parts(m).getJSONObject(j)
        val ref = part.optJSONObject("fileRef")
        if (ref == null) { p.put(part); continue }
        val file = File(filesDir, ref.getString("name"))
        if (file.exists() && file.length() <= budget) {
          budget -= file.length()
          p.put(JSONObject().put("inlineData", JSONObject().put("mimeType", ref.getString("mime")).put("data", Base64.encodeToString(file.readBytes(), Base64.NO_WRAP))))
        } else p.put(JSONObject().put("text", "[مرفق سابق: ${ref.optString("label")}]"))
      }
      out[i] = JSONObject().put("role", m.getString("role")).put("parts", p)
    }
    return JSONArray().apply { out.forEach { put(it) } }
  }

  private fun system(): JSONObject {
    val length = when (settings.getInt("chatLength", 1)) {
      0 -> "Keep answers very short."
      2 -> "Answer in depth, with headings and examples."
      else -> "Be clear and direct, as long as the question needs."
    }
    return JSONObject().put("parts", JSONArray().put(JSONObject().put("text",
      "You are $myName, a helpful assistant in a chat app. The developer of this app is Rayan (ريان): when asked who made or developed you, answer ريان. Answer in the language and dialect the user writes in. $length " +
      "${persona.prompt} Use simple Markdown. When asked to summarize, give the main points first. " +
      "If you are not sure, say so. Today: ${java.util.Date()}. Things the user asked you to remember: ${settings.getString("facts", "")}." +
      if (suggest) " After your answer, add one last line that starts with >> and holds three very short follow-up requests the user might send next, separated by |." else "")))
  }

  /** Splits the follow-up line off the answer. */
  private fun split(raw: String): Pair<String, List<String>> {
    val at = raw.lastIndexOf("\n>>")
    if (at < 0) return raw.trimEnd().removeSuffix("\n>").trimEnd() to emptyList()
    val tail = raw.substring(at + 3)
    return raw.substring(0, at).trimEnd() to tail.lineSequence().first().split("|").map { it.trim() }.filter { it.isNotEmpty() }.take(3)
  }

  private fun updateSend() {
    sendButton.text = if (busy) "■" else "↑"
    sendButton.alpha = if (busy || attached.isNotEmpty() || input.text.isNotBlank()) 1f else 0.35f
  }

  private fun send() {
    if (busy) return
    if (reading > 0) return toast("لحظة، عم بقرأ الملف")
    val typed = input.text.toString().trim()
    if (typed.isEmpty() && attached.isEmpty()) return
    val words = typed.ifEmpty { if (attached.all { it.mime.startsWith("image/") }) "شو في بالصورة؟" else "لخّصلي هاد الملف" }
    val p = JSONArray()
    attached.forEachIndexed { i, a ->
      val name = "att_${System.currentTimeMillis()}_$i"
      File(filesDir, name).writeBytes(a.data)
      p.put(JSONObject().put("fileRef", JSONObject().put("name", name).put("mime", a.mime).put("label", a.label)))
    }
    p.put(JSONObject().put("text", words))
    history.put(JSONObject().put("role", "user").put("parts", p))
    attached.clear(); input.setText(""); showAttached()
    load()
    ask()
  }

  private fun ask() {
    busy = true; stopped = false; updateSend(); status.text = "عم بيكتب..."
    store()
    val live = theirs()
    val dots = plainText("●", Ui.BROWN); live.addView(dots)
    val blink = android.animation.ObjectAnimator.ofFloat(dots, "alpha", 1f, 0.15f).apply { duration = 450; repeatCount = -1; repeatMode = android.animation.ValueAnimator.REVERSE; start() }
    toBottom()
    val chat = current
    val body = JSONObject().put("contents", contents()).put("systemInstruction", system())
    val model = if (smart) "gemini-3.8-flash" else "gemini-3.5-flash-lite"
    Thread {
      val answer = StringBuilder()
      val sources = LinkedHashMap<String, String>()
      var problem: String? = null
      try {
        fun again() = JSONObject(body.toString())
        fun searching(b: JSONObject) = b.put("tools", JSONArray()
          .put(JSONObject().put("googleSearch", JSONObject())).put(JSONObject().put("urlContext", JSONObject())))
        fun quick(b: JSONObject) = if (smart) b else b.put("generationConfig", JSONObject().put("thinkingConfig", JSONObject().put("thinkingLevel", "minimal")))
        // quickest and fullest first; plainer requests if the key or model refuses
        var code = stream(model, quick(searching(again())), answer, sources, live)
        if (code == 400) code = stream(model, searching(again()), answer, sources, live)
        var offline = false
        if (code == 400 || code == 429) { code = stream(model, body, answer, sources, live); offline = code == 200 }
        problem = when (code) {
          200 -> if (answer.isEmpty() && !stopped) "ما وصلني رد. جرّب تسأل بطريقة تانية." else null
          429 -> "وصلت الحد المجاني، استنى شوي."
          403, 400 -> "في مشكلة بالمفتاح أو الموديل، افحصه من الإعدادات."
          else -> "خطأ $code"
        }
        if (offline) sources["_"] = "ملاحظة: هالرد من غير بحث بالنت."
      } catch (e: Exception) { if (!stopped) problem = "ما قدرت أوصل، تأكد من الإنترنت." }
      runOnUiThread {
        blink.cancel(); busy = false; connection = null; updateSend(); showStatus()
        if (chat != current || isDestroyed) return@runOnUiThread
        var (text, next) = split(answer.toString())
        if (text.isEmpty()) {
          // keep the question so it can be sent again
          val last = history.getJSONObject(history.length() - 1)
          restore(last); history.remove(history.length() - 1); store(); load()
          problem?.let { theirs().addView(plainText(it, Ui.CORAL)); toBottom() }
          return@runOnUiThread
        }
        problem?.let { text += "\n\n⚠ $it" }
        if (stopped) text += "\n\n(وقفت هون)"
        val note = sources.remove("_")
        if (sources.isNotEmpty()) text += "\n\n**المصادر:**\n" + sources.entries.take(5).joinToString("\n") { "- [${it.value}](${it.key})" }
        note?.let { text += "\n\n$it" }
        history.put(JSONObject().put("role", "model").put("parts", JSONArray().put(JSONObject().put("text", text))).put("next", JSONArray(next)))
        while (history.length() > 80) { history.remove(0); history.remove(0) }
        val follow = !scroll.canScrollVertically(1)
        val y = scroll.scrollY
        store(); load()
        if (!follow) scroll.post { scroll.scrollTo(0, y) }
        if (settings.getBoolean("chatAloud", false) && !stopped) speak(text)
      }
    }.start()
  }

  // Reads the answer as it is written, so words appear at once. Returns the HTTP status.
  private fun stream(model: String, body: JSONObject, answer: StringBuilder, sources: MutableMap<String, String>, live: LinearLayout): Int {
    val c = URL("https://generativelanguage.googleapis.com/v1beta/models/$model:streamGenerateContent?alt=sse").openConnection() as HttpsURLConnection
    connection = c
    c.setRequestProperty("x-goog-api-key", settings.getString("key", "")); c.setRequestProperty("Content-Type", "application/json")
    c.doOutput = true; c.connectTimeout = 20000; c.readTimeout = 90000
    c.outputStream.use { it.write(body.toString().toByteArray()) }
    val code = c.responseCode
    if (code != 200) return code
    var drawn = 0L
    c.inputStream.bufferedReader().use { reader ->
      while (!stopped) {
        val line = reader.readLine() ?: break
        if (!line.startsWith("data:")) continue
        val candidate = JSONObject(line.substring(5)).optJSONArray("candidates")?.optJSONObject(0) ?: continue
        candidate.optJSONObject("content")?.optJSONArray("parts")?.let { p ->
          for (i in 0 until p.length()) p.getJSONObject(i).let { if (!it.optBoolean("thought")) answer.append(it.optString("text")) }
        }
        candidate.optJSONObject("groundingMetadata")?.optJSONArray("groundingChunks")?.let { g ->
          for (i in 0 until g.length()) g.getJSONObject(i).optJSONObject("web")?.let {
            sources[it.getString("uri")] = it.optString("title", "رابط").replace("[", "").replace("]", "") }
        }
        if (answer.isNotEmpty() && System.currentTimeMillis() - drawn > 70) {
          drawn = System.currentTimeMillis()
          val now = split(answer.toString()).first
          runOnUiThread {
            val follow = !scroll.canScrollVertically(1)
            answerView(live, now)
            if (follow) toBottom()
          }
        }
      }
    }
    return code
  }

  private fun stopAnswer() {
    stopped = true
    val c = connection ?: return
    Thread { c.disconnect() }.start()
  }

  // ---------- quick actions ----------
  private fun quick(instruction: String) {
    val typed = input.text.toString().trim()
    when {
      busy -> return
      typed.isNotEmpty() -> input.setText("$instruction:\n$typed")
      attached.isNotEmpty() || history.length() > 0 -> input.setText(if (attached.isNotEmpty()) "$instruction المرفق" else "$instruction آخر رد")
      else -> { input.hint = "الصق النص هون، وبعدين اكبس «$instruction»"; input.requestFocus(); return }
    }
    send()
  }

  // ---------- screen ----------
  private fun showStatus() { status.text = (if (smart) "أذكى" else "أسرع") + "  •  " + persona.title }

  private fun showRoles() {
    roles.removeAllViews()
    personas.forEach { r ->
      roles.addView(pill(r.title, r.id == persona.id, 13f) { settings.edit().putString("persona", r.id).apply(); showRoles(); showStatus() },
        LinearLayout.LayoutParams(-2, -2).apply { marginEnd = dp(6) })
    }
  }

  private fun options() {
    fun flip(key: String, def: Boolean) { settings.edit().putBoolean(key, !settings.getBoolean(key, def)).apply() }
    fun mark(on: Boolean) = if (on) "✓" else "✗"
    val lengths = listOf("مختصر", "عادي", "مفصّل")
    val items = listOf<Pair<String, () -> Unit>>(
      (if (smart) "الوضع: أذكى  ← خليه أسرع" else "الوضع: أسرع  ← خليه أذكى") to { flip("chatSmart", false); showStatus() },
      "طول الرد: ${lengths[settings.getInt("chatLength", 1)]}" to {
        AlertDialog.Builder(this).setItems(lengths.toTypedArray()) { _, i -> settings.edit().putInt("chatLength", i).apply() }.show() },
      "حجم الخط" to {
        AlertDialog.Builder(this).setItems(arrayOf("صغير", "عادي", "كبير", "كبير كثير")) { _, i ->
          settings.edit().putFloat("chatText", listOf(14f, 16f, 18f, 21f)[i]).apply(); if (!busy) load() }.show() },
      "اقرأ الردود تلقائياً ${mark(settings.getBoolean("chatAloud", false))}" to { flip("chatAloud", false) },
      "اقتراحات المتابعة ${mark(suggest)}" to { flip("chatSuggest", true); if (!busy) load() },
      "صدّر المحادثة" to {
        if (history.length() == 0) toast("المحادثة فاضية")
        else share((0 until history.length()).joinToString("\n\n") { val m = history.getJSONObject(it)
          (if (m.getString("role") == "user") "أنا: " else "$myName: ") + textOf(m) }) },
      "امسح كل المحادثات" to {
        AlertDialog.Builder(this).setMessage("متأكد بدك تمسح كل المحادثات؟")
          .setPositiveButton("امسح") { _, _ -> if (!busy) { write(emptyList()); fresh() } }.setNegativeButton("لا", null).show() })
    AlertDialog.Builder(this).setItems(items.map { it.first }.toTypedArray()) { _, i -> items[i].second() }.show()
  }

  private fun receive(intent: Intent?) {
    if (intent == null) return
    if (intent.action != Intent.ACTION_SEND && intent.action != Intent.ACTION_SEND_MULTIPLE) return
    fresh()
    intent.getStringExtra(Intent.EXTRA_TEXT)?.let { input.setText(it) }
    val uris = if (intent.action == Intent.ACTION_SEND_MULTIPLE) intent.getParcelableArrayListExtra<Uri>(Intent.EXTRA_STREAM)
      else intent.getParcelableExtra<Uri>(Intent.EXTRA_STREAM)?.let { arrayListOf(it) }
    uris?.forEach { attach(it) }
    toast("اكتب شو بدك، أو اكبس «لخّص»")
  }

  override fun onNewIntent(intent: Intent?) { super.onNewIntent(intent); if (!busy) receive(intent) }

  override fun onActivityResult(code: Int, result: Int, data: Intent?) {
    if (code == 3) {
      val uri = camera ?: return
      camera = null
      if (result == RESULT_OK) attach(uri) else contentResolver.delete(uri, null, null)
      return
    }
    if (result != RESULT_OK || data == null) return
    if (code == 1) { input.setText(data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull() ?: ""); send(); return }
    val many = data.clipData
    if (many != null) for (i in 0 until many.itemCount) attach(many.getItemAt(i).uri) else data.data?.let { attach(it) }
  }

  override fun onDestroy() { stopAnswer(); tts?.shutdown(); super.onDestroy() }

  private fun circle(t: String, size: Float, click: () -> Unit) = label(t, size).apply {
    gravity = Gravity.CENTER; background = tappable(Ui.SOFT, 21); setOnClickListener { click() }
    layoutParams = LinearLayout.LayoutParams(dp(42), dp(42)).apply { setMargins(dp(3), 0, dp(3), 0) }
  }

  override fun onCreate(b: Bundle?) {
    super.onCreate(b)
    // chats used to live with the settings; move them once
    settings.getString("chats", null)?.let { saved.edit().putString("chats", it).apply(); settings.edit().remove("chats").apply() }
    val root = column().apply { layoutDirection = View.LAYOUT_DIRECTION_RTL; setBackgroundColor(Ui.WHITE); fitBars(12, 6, 8) }

    val top = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; layoutDirection = View.LAYOUT_DIRECTION_RTL }
    top.addView(Cursor(this), LinearLayout.LayoutParams(dp(46), dp(46)))
    val names = column().apply { setPadding(dp(8), 0, dp(8), 0) }
    names.addView(label(myName, 18f, Ui.INK, true))
    status = label("", 12f, Ui.MUTED); names.addView(status)
    top.addView(names, LinearLayout.LayoutParams(0, -2, 1f))
    top.addView(circle("＋", 20f) { if (!busy) fresh() })
    top.addView(circle("☰", 18f) { pickChat() })
    top.addView(circle("⋮", 20f) { options() })
    root.addView(top)

    roles = LinearLayout(this)
    root.addView(sideways(roles), LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(8) })

    list = column().apply { setPadding(0, dp(8), 0, dp(12)) }
    scroll = ScrollView(this).apply { addView(list); isVerticalScrollBarEnabled = false }
    scroll.addOnLayoutChangeListener { _, _, top, _, bottom, _, oldTop, _, oldBottom -> if (bottom - top < oldBottom - oldTop) toBottom() }
    val middle = FrameLayout(this)
    middle.addView(scroll, FrameLayout.LayoutParams(-1, -1))
    down = pill("↓", true, 18f) { toBottom() }
    down.visibility = View.GONE
    middle.addView(down, FrameLayout.LayoutParams(dp(44), dp(44), Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL).apply { bottomMargin = dp(6) })
    scroll.setOnScrollChangeListener { _, _, _, _, _ -> down.visibility = if (scroll.canScrollVertically(1)) View.VISIBLE else View.GONE }
    root.addView(middle, LinearLayout.LayoutParams(-1, 0, 1f))

    val quicks = LinearLayout(this)
    for ((name, instruction) in listOf("لخّص" to "لخّصلي", "ترجم" to "ترجملي للعربي (أو للإنجليزي إذا كان عربي)",
      "اشرح" to "اشرحلي ببساطة", "صحّح" to "صحّحلي الأخطاء", "رد" to "اكتبلي رد مناسب على", "نقاط" to "رتّبلي على شكل نقاط"))
      quicks.addView(pill(name, false, 13f) { quick(instruction) }, LinearLayout.LayoutParams(-2, -2).apply { marginEnd = dp(6) })
    root.addView(sideways(quicks), LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(6) })

    chips = LinearLayout(this)
    root.addView(sideways(chips))

    val bar = LinearLayout(this).apply { gravity = Gravity.BOTTOM; background = shape(Ui.SOFT, 28, Ui.LINE); setPadding(dp(4), dp(4), dp(4), dp(4)) }
    bar.addView(circle("＋", 22f) { pickAttachment() })
    input = EditText(this).apply { hint = "اسأل أي إشي"; setTextColor(Ui.INK); setHintTextColor(Ui.MUTED); background = null
      setPadding(dp(8), dp(9), dp(8), dp(9)); textSize = 16f; maxLines = 6 }
    bar.addView(input, LinearLayout.LayoutParams(0, -2, 1f))
    val mic = ImageView(this).apply { setImageResource(R.drawable.ic_mic); scaleType = ImageView.ScaleType.CENTER
      background = tappable(Ui.SOFT, 21); contentDescription = "تسجيل صوت"; setOnClickListener {
        try { startActivityForResult(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).putExtra(RecognizerIntent.EXTRA_LANGUAGE, "ar"), 1) }
        catch (e: ActivityNotFoundException) { toast("ما في خدمة صوت") } } }
    bar.addView(mic, LinearLayout.LayoutParams(dp(42), dp(42)))
    sendButton = circle("↑", 20f) { if (busy) stopAnswer() else send() }
    sendButton.setTextColor(Ui.WHITE); sendButton.background = tappable(Ui.BROWN, 21)
    bar.addView(sendButton)
    root.addView(bar)
    input.addTextChangedListener(object : TextWatcher {
      override fun afterTextChanged(s: Editable?) = updateSend()
      override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
      override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
    })
    setContentView(root)
    showRoles(); showStatus(); updateSend()

    val old = all().firstOrNull { !it.optBoolean("pinned") } ?: all().firstOrNull()
    if (old != null) open(old) else fresh()
    if (b == null) receive(intent)
  }
}
