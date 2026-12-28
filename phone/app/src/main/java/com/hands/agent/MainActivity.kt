package com.hands.agent

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.provider.Settings
import android.view.*
import android.widget.*
import org.json.JSONObject
import java.net.URL
import javax.net.ssl.HttpsURLConnection

class MainActivity : Activity() {
  private val prefs get() = getSharedPreferences("p", MODE_PRIVATE)
  private lateinit var ready: LinearLayout
  private lateinit var mine: LinearLayout
  private lateinit var power: TextView
  private var bob: android.animation.ObjectAnimator? = null

  private fun toast(t: String) = Toast.makeText(this, t, Toast.LENGTH_LONG).show()
  private fun hasAccess() = Settings.Secure.getString(contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES)?.contains("$packageName/") == true
  private fun hasMic() = checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
  private fun askMic() = requestPermissions(arrayOf(android.Manifest.permission.RECORD_AUDIO), 1)
  private fun wide(v: View, gap: Int = 10) = v.also { it.layoutParams = LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(gap) } }
  private fun column() = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }

  private fun powerText() = if (prefs.getBoolean("on", true)) "■  وقّف كل شي" else "شغّل المساعد"
  /** Red while the assistant is on, so one tap to stop is easy to find. */
  private fun paintPower() {
    val on = prefs.getBoolean("on", true)
    power.text = powerText(); power.setTextColor(Ui.WHITE)
    power.background = tappable(if (on) 0xFFD9483B.toInt() else Ui.BROWN, 22)
  }

  private fun refresh() {
    ready.removeAllViews()
    fun missing(t: String, button: String, fix: () -> Unit) {
      val card = column().apply { background = shape(0xFFFFF1EC.toInt(), 20); setPadding(dp(16), dp(14), dp(16), dp(14)) }
      card.addView(wide(label(t, 14f)))
      card.addView(wide(pill(button, true) { fix() }, 0))
      ready.addView(wide(card))
    }
    if (!hasAccess()) missing("عشان أقدر أكبس وأتحكم بالتلفون لازم تفعّل «إمكانية الوصول» لـ SkyHand.", "فعّلها هلأ") {
      startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) }
    if (!hasMic()) missing("بدي إذن المايك عشان أسمعك.", "اسمح بالمايك") { askMic() }
    if (prefs.getString("key", "")!!.isBlank()) missing("حط مفتاح Gemini من الإعدادات تحت.", "فتح الإعدادات") { settingsDialog() }
    paintPower()
    showMine()
  }
  override fun onResume() { super.onResume(); refresh() }
  override fun onDestroy() { bob?.cancel(); super.onDestroy() }
  override fun onRequestPermissionsResult(c: Int, p: Array<out String>, r: IntArray) = refresh()

  /** Hands a request to the assistant and gets out of the way so it can see the phone. */
  private fun run(command: String) {
    val agent = AgentService.instance ?: return toast("فعّل «إمكانية الوصول» أول")
    moveTaskToBack(true)
    agent.command(command, 600)
  }

  private fun shortcuts() = JSONObject(prefs.getString("shortcuts", "{}")!!)

  private fun showMine() {
    mine.removeAllViews()
    val all = shortcuts()
    all.keys().forEach { phrase ->
      val row = pill("$phrase  ←  ${all.getString(phrase)}") { run(phrase) }
      row.setOnLongClickListener {
        AlertDialog.Builder(this).setMessage("أمسح «$phrase»؟")
          .setPositiveButton("امسح") { _, _ -> prefs.edit().putString("shortcuts", shortcuts().apply { remove(phrase) }.toString()).apply(); showMine() }
          .setNegativeButton("لا", null).show()
        true
      }
      mine.addView(wide(row, 8))
    }
    mine.addView(wide(pill("＋ أمر جديد") { addShortcut() }, 0))
  }

  private fun field(hintText: String, value: String = "", secret: Boolean = false) = EditText(this).apply {
    hint = hintText; if (secret) inputType = 0x81; isSingleLine = true; setText(value); textSize = 15f
    setTextColor(Ui.INK); setHintTextColor(Ui.MUTED); background = shape(Ui.SOFT, 14); setPadding(dp(14), dp(12), dp(14), dp(12))
  }

  private fun addShortcut() {
    val box = column().apply { setPadding(dp(20), dp(10), dp(20), 0) }
    val phrase = field("لما أقول... (مثلاً: صباح الخير)"); val command = field("اعمل... (مثلاً: افتح الأخبار)")
    box.addView(wide(phrase)); box.addView(wide(command))
    AlertDialog.Builder(this).setTitle("أمر خاص").setView(box).setPositiveButton("حفظ") { _, _ ->
      val a = phrase.text.toString().trim(); val b = command.text.toString().trim()
      if (a.isNotEmpty() && b.isNotEmpty()) { prefs.edit().putString("shortcuts", shortcuts().put(a, b).toString()).apply(); showMine() }
    }.setNegativeButton("إلغاء", null).show()
  }

  private fun memoryDialog() {
    val text = field("كل سطر معلومة، مثلاً: اسمي محمد").apply {
      isSingleLine = false; minLines = 5; gravity = Gravity.TOP
      setText(prefs.getString("facts", "")!!.split(";").map { it.trim() }.filter { it.isNotEmpty() }.joinToString("\n"))
    }
    val box = column().apply { setPadding(dp(20), dp(10), dp(20), 0); addView(wide(text)) }
    AlertDialog.Builder(this).setTitle("اللي بتذكّره عنك").setView(box).setPositiveButton("حفظ") { _, _ ->
      prefs.edit().putString("facts", text.text.toString().lines().map { it.trim() }.filter { it.isNotEmpty() }.joinToString("; ")).apply()
    }.setNegativeButton("إلغاء", null).show()
  }

  private fun test(key: String, model: String) {
    toast("عم بفحص...")
    Thread {
      val result = try {
        val c = URL("https://generativelanguage.googleapis.com/v1beta/models/$model").openConnection() as HttpsURLConnection
        c.setRequestProperty("x-goog-api-key", key); c.connectTimeout = 15000; c.readTimeout = 15000
        when (c.responseCode) {
          200 -> "المفتاح والموديل شغالين ✓"
          403 -> "Google رفضت المفتاح، اعمل مفتاح جديد"
          404 -> "اسم الموديل غلط"
          400 -> "المفتاح غلط أو ناقص"
          else -> "خطأ ${c.responseCode}"
        }
      } catch (e: Exception) { "ما في اتصال بالإنترنت" }
      runOnUiThread { toast(result) }
    }.start()
  }

  private fun settingsDialog() {
    val box = column().apply { setPadding(dp(20), dp(10), dp(20), dp(10)); layoutDirection = View.LAYOUT_DIRECTION_RTL }
    fun title(t: String) = box.addView(wide(label(t, 12f, Ui.MUTED), 4))
    fun add(v: View, gap: Int = 10) = box.addView(wide(v, gap))
    fun choice(items: List<String>, selected: Int) = Spinner(this).also {
      it.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, items); it.setSelection(selected.coerceAtLeast(0)); add(it) }
    fun toggle(t: String, k: String, def: Boolean) = Switch(this).also { it.text = t; it.isChecked = prefs.getBoolean(k, def); it.setTextColor(Ui.INK); add(it, 14) }

    title("مفتاح Gemini")
    val key = field("الصق المفتاح هون", prefs.getString("key", "")!!, true).also { add(it) }
    val models = listOf("gemini-3.5-flash-lite", "gemini-3.8-flash")
    title("العقل")
    val brain = choice(listOf("Flash-Lite (أسرع)", "3.8 Flash (أذكى)"), models.indexOf(prefs.getString("brain", models[0])))
    val custom = field("موديل آخر (اختياري)", prefs.getString("custom", "")!!).also { add(it) }
    val orKey = field("مفتاح OpenRouter (اختياري)", prefs.getString("orKey", "")!!, true).also { add(it) }
    fun model() = custom.text.toString().trim().ifBlank { models[brain.selectedItemPosition] }
    add(pill("افحص المفتاح") { test(key.text.toString().trim(), model()) })
    title("اسم المساعد")
    val name = field("سكاي", prefs.getString("name", "سكاي")!!).also { add(it) }
    val voices = listOf("Sulafat", "Kore", "Puck", "Charon")
    title("الصوت")
    val voice = choice(listOf("صوت دافي", "صوت واضح", "صوت مرح", "صوت رزين"), voices.indexOf(prefs.getString("voice", "Sulafat")))
    val barge = toggle("قاطعه وهو بيحكي", "barge", true)
    val hq = toggle("صوت Gemini للأوامر المكتوبة (أجمل وأبطأ)", "hq", false)
    val mute = toggle("رد كتابة فقط", "mute", false)
    val wake = toggle("النداء بالاسم (بيصرف بطارية)", "wake", false)
    val greet = toggle("الترحيب عند التشغيل", "greet", true)

    AlertDialog.Builder(this).setTitle("الإعدادات").setView(ScrollView(this).apply { addView(box) })
      .setPositiveButton("حفظ") { _, _ ->
        prefs.edit().putString("key", key.text.toString().trim()).putString("brain", model())
          .putString("custom", custom.text.toString().trim()).putString("orKey", orKey.text.toString().trim())
          .putString("name", name.text.toString().trim()).putString("voice", voices[voice.selectedItemPosition])
          .putBoolean("hq", hq.isChecked).putBoolean("mute", mute.isChecked).putBoolean("wake", wake.isChecked)
          .putBoolean("greet", greet.isChecked).putBoolean("barge", barge.isChecked).apply()
        toast("تم الحفظ")
        if (!hasMic()) askMic()
        recreate()
      }.setNegativeButton("إلغاء", null).show()
  }

  /** Three round-cornered glass tiles in a row: a colored mark and a short name. */
  private fun grid(items: List<Triple<Int, String, () -> Unit>>): LinearLayout {
    val box = column()
    items.chunked(3).forEach { three ->
      val row = LinearLayout(this)
      three.forEach { (color, name, click) ->
        val tile = column().apply { gravity = Gravity.CENTER; background = tappable(Ui.GLASS, 22)
          setPadding(dp(6), dp(14), dp(6), dp(12)); setOnClickListener { click() } }
        val mark = View(this).apply { background = GradientDrawable(GradientDrawable.Orientation.TL_BR, intArrayOf(Ui.WHITE, color)).apply { shape = GradientDrawable.OVAL } }
        tile.addView(mark, LinearLayout.LayoutParams(dp(30), dp(30)).apply { bottomMargin = dp(8) })
        tile.addView(label(name, 12.5f, Ui.INK, true).apply { gravity = Gravity.CENTER })
        row.addView(tile, LinearLayout.LayoutParams(0, -1, 1f).apply { setMargins(dp(4), 0, dp(4), 0) })
      }
      box.addView(wide(row, 8))
    }
    return box
  }

  override fun onCreate(b: Bundle?) {
    super.onCreate(b)
    val root = column().apply { layoutDirection = View.LAYOUT_DIRECTION_RTL; fitBars(16, 8, 24) }
    fun add(v: View, gap: Int = 10) = root.addView(wide(v, gap))
    fun heading(t: String) = add(label(t, 16f, Ui.INK, true).apply { setPadding(dp(8), dp(12), dp(8), 0) }, 8)
    val myName = prefs.getString("name", null)?.ifBlank { null } ?: "سكاي"

    val top = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
    top.addView(label("SkyHand", 20f, Ui.INK, true), LinearLayout.LayoutParams(0, -2, 1f))
    top.addView(pill("الإعدادات", false, 13f) { settingsDialog() })
    add(top, 12)

    val card = column().apply { background = shape(Ui.GLASS, 28); setPadding(dp(16), dp(8), dp(16), dp(16)) }
    val hero = FrameLayout(this)
    hero.addView(View(this).apply { background = GradientDrawable().apply { shape = GradientDrawable.OVAL
      gradientType = GradientDrawable.RADIAL_GRADIENT; gradientRadius = dp(90).toFloat(); colors = intArrayOf(0x99FFB59A.toInt(), 0x00FFB59A) } },
      FrameLayout.LayoutParams(dp(180), dp(180), Gravity.CENTER))
    val face = Cursor(this).apply { setOnClickListener { startActivity(Intent(this@MainActivity, ChatActivity::class.java)) } }
    hero.addView(face, FrameLayout.LayoutParams(dp(120), dp(120), Gravity.CENTER))
    bob = android.animation.ObjectAnimator.ofFloat(face, "translationY", -dp(6).toFloat(), dp(6).toFloat()).apply {
      duration = 1800; repeatCount = -1; repeatMode = android.animation.ValueAnimator.REVERSE; start() }
    card.addView(hero, LinearLayout.LayoutParams(-1, dp(170)))
    val hour = java.util.Calendar.getInstance().get(java.util.Calendar.HOUR_OF_DAY)
    val hello = if (hour in 5..11) "صباح الخير" else if (hour in 12..17) "نهارك سعيد" else "مساء الخير"
    card.addView(wide(label("$hello، أنا $myName", 14f, Ui.MUTED).apply { gravity = Gravity.CENTER }, 2))
    card.addView(wide(label("شو بدك أعمل؟", 26f, Ui.INK, true).apply { gravity = Gravity.CENTER }, 14))
    card.addView(wide(pill("اسأل أو اكتب طلبك", true, 16f) { startActivity(Intent(this, ChatActivity::class.java)) }, 8))
    power = pill(powerText(), false, 14f) {
      prefs.edit().putBoolean("on", !prefs.getBoolean("on", true)).apply(); paintPower() }
    card.addView(wide(power, 0))
    add(card, 12)

    ready = column(); add(ready, 0)

    heading("أوامر بكبسة")
    add(grid(listOf(
      Triple(Ui.SUN, "الفلاش", { run("شغل الفلاش") }),
      Triple(Ui.CORAL, "يوتيوب", { run("افتح يوتيوب") }),
      Triple(Ui.VIOLET, "منبّه 7", { run("حطلي منبه عالسبعة الصبح") }),
      Triple(Ui.SKY, "لقطة شاشة", { run("صور الشاشة") }),
      Triple(0xFF3CB878.toInt(), "البطارية", { run("كم البطارية") }),
      Triple(Ui.PINK, "الإشعارات", { run("الإشعارات") }))), 0)

    heading("أوامري الخاصة")
    mine = column(); add(mine, 0)

    heading("المزيد")
    add(pill("اللي بتذكّره عني", false) { memoryDialog() }, 10)

    add(label("على الشاشة: كبسة على المؤشر بتشغّل الصوت، كبسة طويلة بتفتح الكتابة.", 12f, Ui.MUTED).apply { gravity = Gravity.CENTER })

    setContentView(ScrollView(this).apply { addView(root); isVerticalScrollBarEnabled = false })
    if (b == null) for (i in 1 until root.childCount) root.getChildAt(i).apply {
      alpha = 0f; translationY = dp(14).toFloat()
      animate().alpha(1f).translationY(0f).setStartDelay(i * 20L).setDuration(200).start()
    }
    refresh()
  }
}
