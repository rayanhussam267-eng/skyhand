package com.hands.agent

import android.media.*
import android.media.audiofx.AcousticEchoCanceler
import android.os.SystemClock
import android.util.Base64
import okhttp3.*
import okio.ByteString
import org.json.*
import java.util.concurrent.*

/** One open voice conversation with the Gemini Live API: audio goes up while the user
 *  talks, speech and function calls come back, and the microphone stays open meanwhile. */
class Live(private val key: String, private val host: Host) {
  interface Host {
    fun setup(): JSONObject                      // systemInstruction, tools, voice
    fun tool(name: String, args: JSONObject): Pair<String, String?>  // result, screenshot
    fun heard(words: String)
    fun said(words: String)
    fun level(v: Float)
    fun status(s: String)
    fun failed(why: String)
  }

  private val models = listOf("gemini-4-live", "gemini-3.8-live")
  private var model = 0
  private val client = OkHttpClient.Builder().pingInterval(20, TimeUnit.SECONDS).readTimeout(0, TimeUnit.SECONDS).build()
  @Volatile private var socket: WebSocket? = null
  @Volatile private var ready = false
  @Volatile private var closed = false
  @Volatile private var playUntil = 0L
  private var resume: String? = null
  private var failures = 0
  private val cancelled = ConcurrentHashMap.newKeySet<String>()
  private val tools = Executors.newSingleThreadExecutor()
  private val speaker = Executors.newSingleThreadExecutor()
  private val pending = ConcurrentLinkedQueue<String>()
  private var mic: Thread? = null
  private var track: AudioTrack? = null
  private val heard = StringBuilder()
  private val said = StringBuilder()

  fun start() {
    connect()
    mic = Thread { listen() }.also { it.start() }
  }

  fun text(t: String) { pending.add(t); flush() }

  fun close() {
    closed = true; ready = false
    socket?.close(1000, null); socket = null
    mic?.interrupt(); tools.shutdownNow(); speaker.shutdownNow()
    try { track?.pause(); track?.flush() } catch (e: Exception) {}
  }

  @Synchronized private fun flush() {
    while (ready) { val t = pending.poll() ?: return; send(JSONObject().put("realtimeInput", JSONObject().put("text", t))) }
  }

  private fun send(o: JSONObject) { socket?.send(o.toString()) }

  private fun connect() {
    if (closed) return
    ready = false
    val request = Request.Builder()
      .url("https://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent")
      .header("x-goog-api-key", key).build()
    socket = client.newWebSocket(request, object : WebSocketListener() {
      override fun onOpen(ws: WebSocket, response: Response) {
        val setup = host.setup().put("model", "models/${models[model]}")
          .put("inputAudioTranscription", JSONObject()).put("outputAudioTranscription", JSONObject())
          .put("contextWindowCompression", JSONObject().put("slidingWindow", JSONObject()))
          .put("sessionResumption", JSONObject().apply { resume?.let { put("handle", it) } })
        ws.send(JSONObject().put("setup", setup).toString())
      }
      override fun onMessage(ws: WebSocket, text: String) { if (ws === socket) receive(text) }
      override fun onMessage(ws: WebSocket, bytes: ByteString) { if (ws === socket) receive(bytes.utf8()) }
      override fun onClosing(ws: WebSocket, code: Int, reason: String) { ws.close(1000, null); lost(ws, "$code $reason") }
      override fun onFailure(ws: WebSocket, t: Throwable, response: Response?) {
        lost(ws, response?.let { "${it.code} ${it.message}" } ?: t.message ?: "انقطع الاتصال")
      }
    })
  }

  @Synchronized private fun lost(ws: WebSocket, why: String) {
    if (closed || ws !== socket) return
    socket = null
    val wasReady = ready; ready = false
    if (!wasReady) {
      if (resume != null) resume = null
      else if (model + 1 < models.size) model++
      else failures = 99
    }
    if (++failures > 4) { host.failed(why.take(160)); return }
    host.status("عم برجع أتصل...")
    connect()
  }

  private fun receive(raw: String) {
    try {
      val m = JSONObject(raw)
      if (m.has("setupComplete")) { ready = true; failures = 0; host.status("عم بسمعك... 👂"); flush() }
      m.optJSONObject("sessionResumptionUpdate")?.let { if (it.optBoolean("resumable")) resume = it.optString("newHandle") }
      if (m.has("goAway")) { val old = socket; socket = null; ready = false; old?.close(1000, null); connect() }
      m.optJSONObject("serverContent")?.let { c ->
        if (c.optBoolean("interrupted")) { playUntil = 0; try { track?.pause(); track?.flush(); track?.play() } catch (e: Exception) {} }
        c.optJSONObject("inputTranscription")?.let { heard.append(it.optString("text")); host.heard(heard.toString()) }
        c.optJSONObject("outputTranscription")?.let { heard.clear(); said.append(it.optString("text")); host.said(said.toString()) }
        c.optJSONObject("modelTurn")?.optJSONArray("parts")?.let { parts ->
          for (i in 0 until parts.length()) parts.getJSONObject(i).optJSONObject("inlineData")?.let { play(Base64.decode(it.getString("data"), Base64.DEFAULT)) }
        }
        if (c.optBoolean("turnComplete")) { heard.clear(); said.clear() }
      }
      m.optJSONObject("toolCallCancellation")?.optJSONArray("ids")?.let { for (i in 0 until it.length()) cancelled.add(it.getString(i)) }
      m.optJSONObject("toolCall")?.optJSONArray("functionCalls")?.let { calls ->
        heard.clear()
        for (i in 0 until calls.length()) { val c = calls.getJSONObject(i); if (!tools.isShutdown) tools.execute { call(c) } }
      }
    } catch (e: Exception) { host.status("خطأ: ${e.message}") }
  }

  private fun call(c: JSONObject) {
    val id = c.optString("id"); val name = c.getString("name")
    if (closed || cancelled.remove(id)) return
    val (result, picture) = try { host.tool(name, c.optJSONObject("args") ?: JSONObject()) }
      catch (e: InterruptedException) { return }
      catch (e: Exception) { "failed: ${e.message}" to null }
    if (closed || cancelled.remove(id)) return
    picture?.let { send(JSONObject().put("realtimeInput", JSONObject().put("video", JSONObject().put("mimeType", "image/jpeg").put("data", it)))) }
    send(JSONObject().put("toolResponse", JSONObject().put("functionResponses", JSONArray().put(
      JSONObject().put("id", id).put("name", name).put("response", JSONObject().put("result", result))))))
  }

  private fun play(pcm: ByteArray) {
    if (speaker.isShutdown) return
    playUntil = maxOf(SystemClock.elapsedRealtime(), playUntil) + pcm.size / 48
    speaker.execute {
      try {
        val t = track ?: AudioTrack.Builder()
          .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
          .setAudioFormat(AudioFormat.Builder().setSampleRate(24000).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
          .setBufferSizeInBytes(48000).build().also { track = it; it.play() }
        t.write(pcm, 0, pcm.size)
      } catch (e: Exception) {}
    }
  }

  private fun listen() {
    var recorder: AudioRecord? = null
    var echo: AcousticEchoCanceler? = null
    try {
      val r = AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, 16000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, 32000)
      recorder = r
      if (r.state != AudioRecord.STATE_INITIALIZED) error("المايك مش جاهز")
      if (AcousticEchoCanceler.isAvailable()) echo = AcousticEchoCanceler.create(r.audioSessionId)?.apply { enabled = true }
      r.startRecording()
      val chunk = ByteArray(3200)
      while (!closed) {
        val n = r.read(chunk, 0, chunk.size)
        if (n <= 0) error("المايك وقف ($n)")
        var sum = 0.0
        for (i in 0 until n - 1 step 2) { val s = ((chunk[i + 1].toInt() shl 8) or (chunk[i].toInt() and 255)).toDouble(); sum += s * s }
        host.level((Math.sqrt(sum / (n / 2)) / 300).toFloat().coerceIn(0f, 10f))
        if (!ready) continue
        // While the assistant talks, send silence so it does not answer itself.
        val data = if (SystemClock.elapsedRealtime() < playUntil + 250) ByteArray(n) else chunk.copyOf(n)
        send(JSONObject().put("realtimeInput", JSONObject().put("audio",
          JSONObject().put("mimeType", "audio/pcm;rate=16000").put("data", Base64.encodeToString(data, Base64.NO_WRAP)))))
      }
    } catch (e: Exception) { if (!closed) host.failed("المايك: ${e.message}")
    } finally { echo?.release(); recorder?.release() }
  }
}
