# emulator-only hook (never in the released app): drive find() and the pointer look without a Gemini key
p = "app/app/src/main/java/com/hands/agent/AgentService.kt"
s = open(p, encoding="utf-8").read()
anchor = 'say("أهلاً، أنا $myName")\n'
assert s.count(anchor) == 1
hook = '''    registerReceiver(object : android.content.BroadcastReceiver() {
      override fun onReceive(c: android.content.Context, i: android.content.Intent) {
        i.getStringExtra("find")?.let { t -> Thread {
          android.util.Log.i("SMOKE", "find [$t] -> " + find(t) + " | " + screen().getString("text").lineSequence().first())
        }.start() }
        if (i.hasExtra("style")) prefs.edit().putInt("cursorStyle", i.getIntExtra("style", 0)).putInt("round", i.getIntExtra("round", 30)).apply()
      }
    }, android.content.IntentFilter("smoke"), android.content.Context.RECEIVER_EXPORTED)
'''
open(p, "w", encoding="utf-8").write(s.replace(anchor, anchor + hook))
