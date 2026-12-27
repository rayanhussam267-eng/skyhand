package com.hands.agent

import android.app.Activity
import android.app.AlertDialog
import android.content.*
import android.graphics.*
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Bundle
import android.provider.MediaStore
import android.provider.OpenableColumns
import android.speech.RecognizerIntent
import android.speech.tts.TextToSpeech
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

  private lateinit var list: LinearLayout
  private lateinit var scroll: ScrollView
  private lateinit var input: EditText
  private lateinit var chips: LinearLayout
  private lateinit var sendButton: TextView
  private var history = JSONArray()
  private var current = 0L
  private val attached = ArrayList<Attachment>()
  private var reading = 0                       // files still being read
  @Volatile private var connection: HttpsURLConnection? = null
  @Volatile private var stopped = false
  private var busy = false
  private var camera: Uri? = null
  private var tts: TextToSpeech? = null

  private val ice = 0xFFBFE3FF.toInt()
  private val dim = 0xFF7F93A6.toInt()
  private val panel = 0xFF0F1A26.toInt()
  private val settings get() = getSharedPreferences("p", MODE_PRIVATE)
  private val saved get() = getSharedPreferences("chat", MODE_PRIVATE)
  private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
  private fun shape(fill: Int) = GradientDrawable().apply { setColor(fill); cornerRadius = dp(20).toFloat() }
  private fun toast(t: String) = Toast.makeText(this, t, Toast.LENGTH_SHORT).show()

  // ---------- saved chats ----------
  private fun chats() = JSONArray(saved.getString("chats", "[]"))
  private fun store() {
    val old = chats(); val all = JSONArray()
    if (history.length() > 0) all.put(JSONObject().put("id", current).put("messages", history))
    for (i in 0 until old.length()) if (old.getJSONObject(i).getLong("id") != current && all.length() < 40) all.put(old.getJSONObject(i))
    saved.edit().putString("chats", all.toString()).apply()
    // delete attachment files that no chat points to any more
    val text = all.toString()
    filesDir.listFiles()?.filter { it.name.startsWith("att_") && !text.contains(it.name) }?.forEach { it.delete() }
  }
  private fun parts(m: JSONObject) = m.getJSONArray("parts")
  private fun textOf(m: JSONObject) = (0 until parts(m).length()).joinToString("") { parts(m).getJSONObject(it).optString("text") }
  private fun labelsOf(m: JSONObject) = (0 until parts(m).length()).mapNotNull { parts(m).getJSONObject(it).optJSONObject("fileRef")?.optString("label") }

  private fun fresh() { current = System.currentTimeMillis(); history = JSONArray(); load() }
  private fun open(c: JSONObject) { current = c.getLong("id"); history = c.getJSONArray("messages"); load() }
  private fun pickChat() {
    val all = chats()
    if (all.length() == 0) return toast("ما في محادثات محفوظة")
    val titles = Array(all.length()) { i ->
      val first = all.getJSONObject(i).getJSONArray("messages").optJSONObject(0)
      first?.let { textOf(it).take(40) }.orEmpty().ifBlank { "محادثة" }
    }
    AlertDialog.Builder(this).setTitle("محادثاتك").setItems(titles) { _, i -> if (!busy) open(all.getJSONObject(i)) }
      .setNegativeButton("مسح الكل") { _, _ ->
        AlertDialog.Builder(this).setMessage("متأكد بدك تمسح كل المحادثات؟")
          .setPositiveButton("امسح") { _, _ -> if (!busy) { saved.edit().remove("chats").apply(); current = 0; history = JSONArray(); store(); fresh() } }
          .setNegativeButton("لا", null).show()
      }.show()
  }

  // ---------- messages ----------
  private fun button(t: String, click: () -> Unit) = TextView(this).apply {
    text = t; textSize = 14f; setTextColor(ice); gravity = Gravity.CENTER; setPadding(dp(14), dp(10), dp(14), dp(10))
    background = shape(panel); setOnClickListener { click() } }

  private fun bubble(mine: Boolean): TextView {
    val v = TextView(this).apply {
      textSize = 16f; setTextColor(if (mine) Color.BLACK else Color.WHITE); setLinkTextColor(0xFF4FD8FF.toInt())
      background = shape(if (mine) ice else panel); setPadding(dp(16), dp(12), dp(16), dp(12))
      textDirection = View.TEXT_DIRECTION_FIRST_STRONG
      maxWidth = resources.displayMetrics.widthPixels - dp(if (mine) 70 else 44)
    }
    list.addView(v, LinearLayout.LayoutParams(-2, -2).apply { gravity = if (mine) Gravity.RIGHT else Gravity.LEFT; bottomMargin = dp(6) })
    return v
  }

  private fun show(v: TextView, text: String, labels: List<String> = emptyList()) {
    val head = labels.joinToString("") { "📎 $it\n" }
    v.text = if (head.isEmpty()) Markdown.render(text) else android.text.SpannableStringBuilder(head).append(Markdown.render(text))
    v.movementMethod = LinkMovementMethod.getInstance()
  }

  private fun toBottom() = scroll.post { scroll.fullScroll(View.FOCUS_DOWN) }

  private fun load() {
    list.removeAllViews()
    if (history.length() == 0) {
      show(bubble(false), "أهلين! اسألني أي إشي، أو أرفق صورة أو ملف PDF، أو ابعتلي رابط لألخصه.")
      for (s in listOf("اشرحلي إشي ببساطة", "ساعدني أكتب رسالة", "شو أهم أخبار اليوم؟"))
        list.addView(button(s) { input.setText(s); send() }, LinearLayout.LayoutParams(-2, -2).apply { bottomMargin = dp(8) })
    }
    for (i in 0 until history.length()) {
      val m = history.getJSONObject(i); val mine = m.getString("role") == "user"
      val v = bubble(mine)
      show(v, textOf(m), labelsOf(m))
      v.setOnLongClickListener { menu(i, mine); true }
      if (!mine) actions(i)
    }
    toBottom()
  }

  private fun actions(i: Int) {
    val text = textOf(history.getJSONObject(i))
    val row = LinearLayout(this)
    fun small(t: String, click: () -> Unit) = row.addView(TextView(this).apply {
      this.text = t; textSize = 12f; setTextColor(dim); setPadding(dp(10), dp(4), dp(10), dp(8)); setOnClickListener { click() } })
    small("📋 نسخ") { copy(text) }
    small("🔊 اقرأ") { speak(text) }
    small("↗ مشاركة") { share(text) }
    val code = Regex("```[^\n]*\n([\\s\\S]*?)```").findAll(text).joinToString("\n") { it.groupValues[1] }
    if (code.isNotBlank()) small("⌨ الكود") { copy(code) }
    if (i == history.length() - 1) small("🔁 أعد") { regenerate() }
    list.addView(row)
  }

  private fun menu(i: Int, mine: Boolean) {
    val text = textOf(history.getJSONObject(i))
    val items = mutableListOf<Pair<String, () -> Unit>>("نسخ" to { copy(text) }, "مشاركة" to { share(text) })
    if (mine) items.add("عدّل وأعد الإرسال" to { if (!busy) { restore(history.getJSONObject(i)); truncate(i) } })
    items.add("احذف من هون" to { truncate(i - if (mine) 0 else 1) })
    AlertDialog.Builder(this).setItems(items.map { it.first }.toTypedArray()) { _, k -> items[k].second() }.show()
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
    while (history.length() > 0 && history.getJSONObject(history.length() - 1).getString("role") != "user") history.remove(history.length() - 1)
    history.remove(history.length() - 1); load(); send()
  }

  // ---------- attachments ----------
  private fun showAttached() {
    chips.removeAllViews()
    attached.toList().forEach { a ->
      chips.addView(button("📎 ${a.label.take(18)}  ✕") { attached.remove(a); showAttached() },
        LinearLayout.LayoutParams(-2, -2).apply { marginEnd = dp(6); bottomMargin = dp(6) })
    }
  }

  private fun pickAttachment() {
    AlertDialog.Builder(this).setItems(arrayOf("🖼 صور", "📷 كاميرا", "📄 ملف PDF أو نص")) { _, i ->
      try {
        when (i) {
          0 -> startActivityForResult(Intent(Intent.ACTION_GET_CONTENT).setType("image/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true), 2)
          1 -> {
            camera = contentResolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, ContentValues().apply {
              put(MediaStore.Images.Media.DISPLAY_NAME, "skyhand_${System.currentTimeMillis()}.jpg"); put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg") })
            startActivityForResult(Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, camera), 3)
          }
          else -> startActivityForResult(Intent(Intent.ACTION_GET_CONTENT).setType("*/*")
            .putExtra(Intent.EXTRA_MIME_TYPES, arrayOf("application/pdf", "text/*", "application/json")), 2)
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

  private fun system() = JSONObject().put("parts", JSONArray().put(JSONObject().put("text",
    "You are ${settings.getString("name", "سكاي")}, a helpful assistant in a chat app. Answer in the language and dialect the user writes in. " +
    "Be clear and direct, as long as the question needs. Use simple Markdown. When asked to summarize, give the main points first. " +
    "If you are not sure, say so. Today: ${java.util.Date()}. Things the user asked you to remember: ${settings.getString("facts", "")}.")))

  private val smart get() = settings.getBoolean("chatSmart", false)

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
    if (history.length() == 0) list.removeAllViews()
    history.put(JSONObject().put("role", "user").put("parts", p))
    attached.clear(); showAttached(); input.setText("")
    load()
    ask()
  }

  private fun ask() {
    busy = true; stopped = false; sendButton.text = "■"
    store()
    val live = bubble(false); live.text = "…"; toBottom()
    val chat = current
    val body = JSONObject().put("contents", contents()).put("systemInstruction", system())
    val model = if (smart) "gemini-3.8-flash" else "gemini-3.5-flash-lite"
    Thread {
      val answer = StringBuilder()
      val sources = LinkedHashMap<String, String>()
      var problem: String? = null
      try {
        // first with web search and link reading; without them if the key or model refuses
        var code = stream(model, JSONObject(body.toString()).put("tools", JSONArray()
          .put(JSONObject().put("googleSearch", JSONObject())).put(JSONObject().put("urlContext", JSONObject()))), answer, sources, live)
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
        busy = false; sendButton.text = "➤"; connection = null
        if (chat != current || isDestroyed) return@runOnUiThread
        if (answer.isEmpty()) {
          // keep the question so it can be sent again
          val last = history.getJSONObject(history.length() - 1)
          restore(last); history.remove(history.length() - 1); store(); load()
          problem?.let { show(bubble(false), it); toBottom() }
          return@runOnUiThread
        }
        problem?.let { answer.append("\n\n⚠ $it") }
        if (stopped) answer.append("\n\n(وقفت هون)")
        val note = sources.remove("_")
        if (sources.isNotEmpty()) answer.append("\n\n**المصادر:**\n" + sources.entries.take(5).joinToString("\n") { "- [${it.value}](${it.key})" })
        note?.let { answer.append("\n\n$it") }
        history.put(JSONObject().put("role", "model").put("parts", JSONArray().put(JSONObject().put("text", answer.toString()))))
        while (history.length() > 60) { history.remove(0); history.remove(0) }
        store(); load()
      }
    }.start()
  }

  // Reads the answer as it is written, so words appear at once. Returns the HTTP status.
  private fun stream(model: String, body: JSONObject, answer: StringBuilder, sources: MutableMap<String, String>, live: TextView): Int {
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
        if (answer.isNotEmpty() && System.currentTimeMillis() - drawn > 120) {
          drawn = System.currentTimeMillis()
          val now = answer.toString()
          runOnUiThread {
            val follow = !scroll.canScrollVertically(1)
            live.text = Markdown.render(now)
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
    if (code == 1) { input.setText(data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull() ?: ""); return }
    val many = data.clipData
    if (many != null) for (i in 0 until many.itemCount) attach(many.getItemAt(i).uri) else data.data?.let { attach(it) }
  }

  override fun onDestroy() { stopAnswer(); tts?.shutdown(); super.onDestroy() }

  override fun onCreate(b: Bundle?) {
    super.onCreate(b)
    actionBar?.hide()
    // chats used to live with the settings; move them once
    settings.getString("chats", null)?.let { saved.edit().putString("chats", it).apply(); settings.edit().remove("chats").apply() }
    val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.BLACK); setPadding(dp(12), dp(40), dp(12), dp(10)); fitsSystemWindows = true }

    val top = LinearLayout(this)
    fun tab(v: View) = top.addView(v, LinearLayout.LayoutParams(0, -2, 1f).apply { setMargins(dp(3), 0, dp(3), 0) })
    tab(button("＋ جديدة") { if (!busy) fresh() })
    tab(button("☰ محادثاتي") { pickChat() })
    fun mode() = if (smart) "🧠 أذكى" else "⚡ أسرع"
    val brain = button(mode()) {}
    brain.setOnClickListener { settings.edit().putBoolean("chatSmart", !smart).apply(); brain.text = mode() }
    tab(brain)
    root.addView(top)

    list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, dp(12), 0, dp(8)) }
    scroll = ScrollView(this).apply { addView(list) }
    root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))

    val actions = LinearLayout(this)
    for ((label, instruction) in listOf("📝 لخّص" to "لخّصلي", "🌍 ترجم" to "ترجملي للعربي (أو للإنجليزي إذا كان عربي)",
      "💡 اشرح" to "اشرحلي ببساطة", "✅ صحّح" to "صحّحلي الأخطاء", "✉️ رد" to "اكتبلي رد مناسب على"))
      actions.addView(button(label) { quick(instruction) }, LinearLayout.LayoutParams(-2, -2).apply { marginEnd = dp(6) })
    root.addView(HorizontalScrollView(this).apply { isHorizontalScrollBarEnabled = false; addView(actions) },
      LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(6) })

    chips = LinearLayout(this)
    root.addView(HorizontalScrollView(this).apply { addView(chips) })

    val row = LinearLayout(this).apply { gravity = Gravity.BOTTOM }
    row.addView(button("📎") { pickAttachment() })
    input = EditText(this).apply { hint = "اسأل أي إشي"; setTextColor(Color.WHITE); setHintTextColor(Color.GRAY); background = shape(panel)
      setPadding(dp(16), dp(10), dp(16), dp(10)); textSize = 16f; maxLines = 5 }
    row.addView(input, LinearLayout.LayoutParams(0, -2, 1f).apply { setMargins(dp(6), 0, dp(6), 0) })
    row.addView(button("🎤") {
      try { startActivityForResult(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).putExtra(RecognizerIntent.EXTRA_LANGUAGE, "ar"), 1) }
      catch (e: ActivityNotFoundException) { toast("ما في خدمة صوت") }
    })
    sendButton = button("➤") { if (busy) stopAnswer() else send() }
    sendButton.setTextColor(Color.BLACK); sendButton.background = shape(ice)
    row.addView(sendButton, LinearLayout.LayoutParams(-2, -2).apply { marginStart = dp(6) })
    root.addView(row)
    setContentView(root)

    val all = chats()
    if (all.length() > 0) open(all.getJSONObject(0)) else fresh()
    if (b == null) receive(intent)
  }
}
