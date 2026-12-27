package com.hands.agent

import android.app.Activity
import android.app.AlertDialog
import android.content.*
import android.graphics.*
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.speech.RecognizerIntent
import android.util.Base64
import android.view.*
import android.widget.*
import org.json.*
import java.io.ByteArrayOutputStream
import java.net.URL
import javax.net.ssl.HttpsURLConnection

class ChatActivity : Activity() {
  private lateinit var list: LinearLayout
  private lateinit var scroll: ScrollView
  private lateinit var input: EditText
  private var history = JSONArray()
  private var image: String? = null
  private var busy = false
  private var current = 0L
  private val ice = 0xFFBFE3FF.toInt()
  private val panel = 0xFF0A121B.toInt()
  private val prefs get() = getSharedPreferences("p", MODE_PRIVATE)
  private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
  private fun shape(fill: Int) = GradientDrawable().apply { setColor(fill); cornerRadius = dp(20).toFloat() }

  private fun chats() = JSONArray(prefs.getString("chats", "[]"))
  private fun store() {
    val old = chats(); val all = JSONArray()
    all.put(JSONObject().put("id", current).put("messages", history))
    for (i in 0 until old.length()) if (old.getJSONObject(i).getLong("id") != current && all.length() < 20) all.put(old.getJSONObject(i))
    prefs.edit().putString("chats", all.toString()).apply()
  }
  private fun open(i: Int) {
    val c = chats().getJSONObject(i); current = c.getLong("id"); history = c.getJSONArray("messages"); load()
  }
  private fun fresh() { current = System.currentTimeMillis(); history = JSONArray(); load() }
  private fun title(c: JSONObject): String =
    c.optJSONArray("messages")?.optJSONObject(0)?.optJSONArray("parts")?.optJSONObject(0)?.optString("text")?.take(40).orEmpty().ifBlank { "محادثة فاضية" }
  private fun pickChat() {
    val all = chats()
    if (all.length() == 0) { Toast.makeText(this, "ما في محادثات محفوظة", Toast.LENGTH_SHORT).show(); return }
    val titles = Array(all.length()) { title(all.getJSONObject(it)) }
    AlertDialog.Builder(this).setTitle("محادثاتك").setItems(titles) { _, i -> if (!busy) open(i) }
      .setNegativeButton("مسح الكل") { _, _ -> prefs.edit().remove("chats").apply(); fresh() }.show()
  }
  private fun type(v: TextView, full: String, n: Int) {
    v.text = full.take(n); scroll.fullScroll(View.FOCUS_DOWN)
    if (n < full.length) v.postDelayed({ type(v, full, n + 4) }, 16)
  }

  private fun button(t: String, click: () -> Unit) = TextView(this).apply {
    text = t; textSize = 14f; setTextColor(ice); gravity = Gravity.CENTER; setPadding(dp(14), dp(10), dp(14), dp(10))
    background = shape(panel); setOnClickListener { click() } }

  private fun bubble(t: String, mine: Boolean, index: Int = -1): TextView {
    val v = TextView(this).apply {
      text = t; textSize = 16f; setTextColor(if (mine) Color.BLACK else Color.WHITE)
      background = shape(if (mine) ice else panel); setPadding(dp(16), dp(12), dp(16), dp(12))
      setOnLongClickListener { menu(t, index, mine); true }
    }
    list.addView(v, LinearLayout.LayoutParams(-2, -2).apply { gravity = if (mine) Gravity.RIGHT else Gravity.LEFT; bottomMargin = dp(10) })
    scroll.post { scroll.fullScroll(View.FOCUS_DOWN) }
    v.alpha = 0f; v.translationY = dp(14).toFloat(); v.animate().alpha(1f).translationY(0f).setDuration(220).start()
    return v
  }

  private fun menu(t: String, index: Int, mine: Boolean) {
    val items = mutableListOf<Pair<String, () -> Unit>>(
      "نسخ" to { copy(t) },
      "مشاركة" to { share(t) })
    if (index >= 0 && mine) items.add("عدّل وأعد الإرسال" to { truncate(index); input.setText(t) })
    if (index >= 0) items.add("احذف من هون" to { truncate(index) })
    AlertDialog.Builder(this).setItems(items.map { it.first }.toTypedArray()) { _, i -> items[i].second() }.show()
  }
  private fun copy(t: String) {
    (getSystemService(CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("chat", t))
    Toast.makeText(this, "اننسخ", Toast.LENGTH_SHORT).show()
  }
  private fun share(t: String) =
    startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, t), "مشاركة"))

  // remove this message and everything after it
  private fun truncate(i: Int) {
    if (busy) return
    while (history.length() > i) history.remove(history.length() - 1)
    store(); load()
  }
  private fun regenerate() {
    if (busy || history.length() < 2) return
    val last = history.getJSONObject(history.length() - 2).getJSONArray("parts").getJSONObject(0).getString("text")
    truncate(history.length() - 2)
    input.setText(last); send()
  }

  private fun load() {
    list.removeAllViews()
    if (history.length() == 0) {
      bubble("أهلين! اسألني أي إشي، أو ابعت صورة.", false)
      for (s in listOf("اشرحلي إشي ببساطة", "ساعدني أكتب رسالة", "أعطيني لغز")) list.addView(button(s) { input.setText(s); send() })
    }
    for (i in 0 until history.length()) {
      val m = history.getJSONObject(i)
      bubble(m.getJSONArray("parts").getJSONObject(0).getString("text"), m.getString("role") == "user", i)
    }
  }

  private fun turn(role: String, t: String) = JSONObject().put("role", role).put("parts", JSONArray().put(JSONObject().put("text", t)))
  private fun system() = JSONObject().put("parts", JSONArray().put(JSONObject().put("text",
    "You are ${prefs.getString("name", "سكاي")}, a helpful assistant. Answer in the user's Arabic dialect, briefly unless the user asks for detail. " +
    "Things the user asked you to remember: ${prefs.getString("facts", "")}.")))

  private fun send() {
    val t = input.text.toString().trim().ifEmpty { if (image != null) "شو في بالصورة؟" else return }
    if (busy) return
    busy = true; input.setText("")
    if (history.length() == 0) list.removeAllViews()
    val mine = history.length()
    bubble(if (image != null) "🖼 $t" else t, true, mine)
    val wait = bubble("…", false, mine + 1)
    val request = JSONArray(history.toString()).put(turn("user", t))
    image?.let { request.getJSONObject(request.length() - 1).getJSONArray("parts")
      .put(JSONObject().put("inlineData", JSONObject().put("mimeType", "image/jpeg").put("data", it))) }
    image = null
    Thread {
      var ok = false
      val answer = try {
        val c = URL("https://generativelanguage.googleapis.com/v1beta/models/${prefs.getString("brain", "gemini-3.5-flash-lite")}:generateContent").openConnection() as HttpsURLConnection
        c.setRequestProperty("x-goog-api-key", prefs.getString("key", "")); c.setRequestProperty("Content-Type", "application/json")
        c.doOutput = true; c.connectTimeout = 20000; c.readTimeout = 60000
        c.outputStream.use { it.write(JSONObject().put("contents", request).put("systemInstruction", system()).toString().toByteArray()) }
        when (c.responseCode) {
          200 -> {
            val parts = JSONObject(c.inputStream.bufferedReader().readText()).getJSONArray("candidates").getJSONObject(0).getJSONObject("content").getJSONArray("parts")
            ok = true
            (0 until parts.length()).joinToString("") { parts.getJSONObject(it).optString("text") }
          }
          429 -> "وصلت الحد المجاني، استنى شوي أو غيّر الموديل."
          403, 400 -> "في مشكلة بالمفتاح أو الموديل، افحصه من الإعدادات."
          else -> "خطأ ${c.responseCode}"
        }
      } catch (e: Exception) { "ما قدرت أوصل، تأكد من الإنترنت." }
      runOnUiThread {
        type(wait, answer, 4); busy = false
        if (ok) {
          history.put(turn("user", t)).put(turn("model", answer))
          while (history.length() > 30) history.remove(0)
          store()
        }
      }
    }.start()
  }

  override fun onActivityResult(code: Int, result: Int, data: Intent?) {
    if (result != RESULT_OK || data == null) return
    if (code == 1) input.setText(data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull() ?: "")
    else data.data?.let { uri ->
      val options = BitmapFactory.Options().apply { inSampleSize = 3 }
      val b = contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, options) } ?: return
      val out = ByteArrayOutputStream(); b.compress(Bitmap.CompressFormat.JPEG, 70, out)
      image = Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP)
      Toast.makeText(this, "انضافت الصورة، اكتب سؤالك وأرسل", Toast.LENGTH_SHORT).show()
    }
  }

  override fun onCreate(b: Bundle?) {
    super.onCreate(b)
    actionBar?.hide()
    val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.BLACK); setPadding(dp(14), dp(40), dp(14), dp(14)); fitsSystemWindows = true }
    val top = LinearLayout(this)
    top.addView(button("＋ جديدة") { if (!busy) fresh() }, LinearLayout.LayoutParams(0, -2, 1f))
    top.addView(button("☰ محادثاتي") { pickChat() }, LinearLayout.LayoutParams(0, -2, 1f))
    top.addView(button("🔁 أعد") { regenerate() }, LinearLayout.LayoutParams(0, -2, 1f))
    root.addView(top)
    list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, dp(12), 0, 0) }
    scroll = ScrollView(this).apply { addView(list) }
    root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
    input = EditText(this).apply { hint = "اسأل أي إشي"; setTextColor(Color.WHITE); setHintTextColor(Color.GRAY); background = shape(panel); setPadding(dp(16), dp(12), dp(16), dp(12)); maxLines = 4 }
    root.addView(input)
    val row = LinearLayout(this)
    fun cell(t: String, click: () -> Unit) = row.addView(button(t, click), LinearLayout.LayoutParams(0, -2, 1f).apply { setMargins(dp(3), dp(8), dp(3), 0) })
    cell("إرسال") { send() }
    cell("🎤 احكي") { try { startActivityForResult(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).putExtra(RecognizerIntent.EXTRA_LANGUAGE, "ar"), 1) } catch (e: ActivityNotFoundException) { Toast.makeText(this, "ما في خدمة صوت", Toast.LENGTH_SHORT).show() } }
    cell("🖼 صورة") { startActivityForResult(Intent(Intent.ACTION_GET_CONTENT).setType("image/*"), 2) }
    root.addView(row)
    setContentView(root)
    if (chats().length() > 0) open(0) else fresh()
  }
}
