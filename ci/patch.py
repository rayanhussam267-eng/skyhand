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
        i.getStringExtra("say")?.let { t -> android.util.Log.i("SMOKE", "> $t (offline=" + offline() + ")"); start(t) }
        if (i.hasExtra("pack")) { Voice.download(this@AgentService) }
        if (i.hasExtra("packq")) android.util.Log.i("SMOKE", "pack " + Voice.status + " ready=" + Voice.ready(this@AgentService))
        if (i.hasExtra("mic")) { live = true; misses = 0; listen() }
        if (i.hasExtra("style")) prefs.edit().putInt("cursorStyle", i.getIntExtra("style", 0)).putInt("round", i.getIntExtra("round", 30)).apply()
      }
    }, android.content.IntentFilter("smoke"), android.content.Context.RECEIVER_EXPORTED)
'''
import re
s = s.replace(anchor, anchor + hook)
s, n = re.subn(r'(private fun show\((\w+): String\)[^{\n]*\{)', r'\1\n    android.util.Log.i("SMOKE", "show: $\2")\n', s)
assert n == 1, "show() not found"
def log(at, msg):
    global s
    assert s.count(at) == 1, at
    s = s.replace(at, at + '\n android.util.Log.i("SMOKE", "' + msg + '")\n')
log('override fun onError(e: Int) {', 'rec error $e live=$live misses=$misses ready=$ready')
log('if (!ready && offline()) {', 'watchdog noOnDevice=$noOnDevice')
log('closeSession()\n    rec?.destroy()', 'recognizer path off=$off')
open(p, "w", encoding="utf-8").write(s)

g = open("app/app/build.gradle", encoding="utf-8").read()
open("app/app/build.gradle", "w", encoding="utf-8").write(g.replace("'armeabi-v7a' }", "'armeabi-v7a', 'x86_64' }"))
