package com.hands.agent

import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.provider.Settings
import android.view.*
import android.widget.*
import java.net.URL
import javax.net.ssl.HttpsURLConnection

class MainActivity : Activity() {
  private val ice = 0xFFBFE3FF.toInt()
  private val dim = 0xFF7F93A6.toInt()
  private val panelColor = 0xFF0A121B.toInt()
  private var checks: TextView? = null
  private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
  private val prefs get() = getSharedPreferences("p", MODE_PRIVATE)
  private fun shape(fill: Int) = GradientDrawable().apply { setColor(fill); cornerRadius = dp(26).toFloat(); if (fill == panelColor) setStroke(dp(1), 0x33BFE3FF) }

  private fun refresh() {
    val access = Settings.Secure.getString(contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES)?.contains("$packageName/") == true
    val mic = checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
    fun mark(ok: Boolean) = if (ok) "✓" else "✗"
    checks?.text = "${mark(prefs.getString("key", "")!!.isNotBlank())}  مفتاح Gemini\n${mark(mic)}  المايك\n${mark(access)}  إمكانية الوصول"
  }
  override fun onResume() { super.onResume(); refresh() }
  override fun onRequestPermissionsResult(c: Int, p: Array<out String>, r: IntArray) = refresh()

  private fun test(key: String, model: String) {
    Toast.makeText(this, "عم بفحص...", Toast.LENGTH_SHORT).show()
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
      runOnUiThread { Toast.makeText(this, result, Toast.LENGTH_LONG).show() }
    }.start()
  }

  override fun onCreate(b: Bundle?) {
    super.onCreate(b)
    actionBar?.hide()
    window.decorView.setBackgroundColor(Color.BLACK)
    val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(20), dp(48), dp(20), dp(32)); layoutDirection = View.LAYOUT_DIRECTION_RTL }
    var box = root
    fun add(v: View, gap: Int = 10) = box.addView(v, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(gap) })
    fun label(t: String, size: Float, color: Int) = TextView(this).apply { text = t; textSize = size; setTextColor(color); gravity = Gravity.CENTER; setLineSpacing(0f, 1.3f) }
    fun card(title: String) {
      val c = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; background = shape(panelColor); setPadding(dp(18), dp(16), dp(18), dp(10)) }
      box = root; add(c, 14); box = c
      add(label(title, 13f, dim).apply { gravity = Gravity.START })
    }
    fun button(t: String, solid: Boolean, click: (Button) -> Unit) = add(Button(this).apply {
      text = t; textSize = 16f; isAllCaps = false; stateListAnimator = null
      background = shape(if (solid) ice else Color.BLACK).apply { setStroke(dp(1), ice) }
      setTextColor(if (solid) Color.BLACK else ice); setOnClickListener { click(this) } })
    fun field(h: String, value: String, secret: Boolean = false) = EditText(this).apply {
      hint = h; isSingleLine = true; if (secret) inputType = 0x81; setText(value); textSize = 14f
      setTextColor(Color.WHITE); setHintTextColor(dim); background = shape(Color.BLACK); setPadding(dp(16), dp(14), dp(16), dp(14)) }.also { add(it) }
    fun choice(items: List<String>, selected: Int) = Spinner(this).also {
      it.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, items); it.setSelection(selected.coerceAtLeast(0)); add(it) }
    fun toggle(t: String, k: String, def: Boolean) = Switch(this).also { it.text = t; it.isChecked = prefs.getBoolean(k, def); it.setTextColor(Color.WHITE); add(it, 16) }

    val hero = FrameLayout(this)
    hero.addView(Orb(this).apply { style = 2; speed = 0.5f; alpha = 0.6f }, FrameLayout.LayoutParams(dp(170), dp(170), Gravity.CENTER))
    hero.addView(ImageView(this).apply { setImageResource(R.drawable.cursor) }, FrameLayout.LayoutParams(dp(64), dp(64), Gravity.CENTER))
    add(hero, 6)
    add(label(prefs.getString("name", "سكاي")!!, 34f, Color.WHITE), 2)
    add(label("اطلب، وأنا بعمل", 14f, ice), 20)
    fun powerText() = if (prefs.getBoolean("on", true)) "إيقاف المساعد" else "تشغيل المساعد"
    button(powerText(), true) { prefs.edit().putBoolean("on", !prefs.getBoolean("on", true)).apply(); it.text = powerText() }

    button("💬 المحادثة", false) { startActivity(Intent(this, ChatActivity::class.java)) }

    card("الجاهزية")
    checks = label("", 15f, Color.WHITE).apply { gravity = Gravity.START }
    add(checks!!)
    button("تفعيل إمكانية الوصول", false) { startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) }

    card("جرّب تحكي")
    add(label("افتح يوتيوب ودوّر على وصفة كبسة\nحطلي منبه عالسبعة\nوين بغيّر الخلفية؟\nكم البطارية\nتذكّر إني بحب القهوة", 14f, Color.WHITE).apply { gravity = Gravity.START })

    card("الاتصال")
    val key = field("مفتاح Gemini", prefs.getString("key", "")!!, true)
    val models = listOf("gemini-3.5-flash-lite", "gemini-3.8-flash")
    val brain = choice(listOf("Flash-Lite (أسرع)", "3.8 Flash (أذكى)"), models.indexOf(prefs.getString("brain", models[0])))
    val custom = field("موديل آخر (اختياري)", prefs.getString("custom", "")!!)
    val orKey = field("مفتاح OpenRouter (اختياري)", prefs.getString("orKey", "")!!, true)
    fun model() = custom.text.toString().trim().ifBlank { models[brain.selectedItemPosition] }
    button("فحص المفتاح", false) { test(key.text.toString().trim(), model()) }

    card("المساعد")
    val name = field("اسم المساعد", prefs.getString("name", "سكاي")!!)
    val voices = listOf("Sulafat", "Kore", "Puck", "Charon")
    val voice = choice(listOf("صوت دافي", "صوت واضح", "صوت مرح", "صوت رزين"), voices.indexOf(prefs.getString("voice", "Sulafat")))
    val hq = toggle("صوت Gemini (أجمل وأبطأ)", "hq", false)
    val mute = toggle("رد كتابة فقط", "mute", false)
    val wake = toggle("النداء بالاسم (بيصرف بطارية)", "wake", false)
    val greet = toggle("الترحيب عند التشغيل", "greet", true)
    val barge = toggle("قاطعه وهو بيحكي", "barge", true)

    box = root
    button("حفظ", true) {
      prefs.edit().putString("key", key.text.toString().trim()).putString("brain", model())
        .putString("custom", custom.text.toString().trim()).putString("orKey", orKey.text.toString().trim())
        .putString("name", name.text.toString().trim()).putString("voice", voices[voice.selectedItemPosition])
        .putBoolean("hq", hq.isChecked).putBoolean("mute", mute.isChecked).putBoolean("wake", wake.isChecked)
        .putBoolean("greet", greet.isChecked).putBoolean("barge", barge.isChecked).apply()
      Toast.makeText(this, "تم الحفظ", Toast.LENGTH_SHORT).show()
      requestPermissions(arrayOf(android.Manifest.permission.RECORD_AUDIO), 1)
      refresh()
    }
    setContentView(ScrollView(this).apply { addView(root) })
    for (i in 0 until root.childCount) root.getChildAt(i).apply {
      alpha = 0f; translationY = dp(30).toFloat()
      animate().alpha(1f).translationY(0f).setStartDelay(i * 60L).setDuration(350).start()
    }
    refresh()
  }
}
