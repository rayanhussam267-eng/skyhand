import json, os, subprocess, tarfile, time, urllib.request, glob
import numpy as np, sherpa_onnx
R = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
def get(url):
    n = url.split("/")[-1]
    urllib.request.urlretrieve(url, n); return n
def api(u): return json.load(urllib.request.urlopen(u))
v = sherpa_onnx.__version__.split("+")[0]
print("VERSION", v)
try:
    rel = api("https://api.github.com/repos/k2-fsa/sherpa-onnx/releases/tags/v" + v)
    print("AAR", [(a["name"], a["size"]) for a in rel["assets"] if a["name"].endswith(".aar")])
except Exception as e: print("AAR?", e)
def unpack(url):
    n = get(url); t = tarfile.open(n); top = t.getnames()[0].split("/")[0]; t.extractall(); print(n, os.path.getsize(n))
    for f in sorted(glob.glob(top + "/*")): print("   ", f, os.path.getsize(f))
    return top
tts_dir = unpack(R + "tts-models/vits-piper-ar_JO-kareem-medium.tar.bz2")
for repo in ["csukuangfj/vits-piper-ar_JO-kareem-medium", "mah92/sherpa-onnx-nemo-ctc-ar-fastconformer-hybrid-large-pcd-v1.0-non-streaming-2024-12-25"]:
    try:
        print(repo, [(f["path"], f.get("size")) for f in api("https://huggingface.co/api/models/%s/tree/main" % repo)])
    except Exception as e: print(repo, e)
tts = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(
    vits=sherpa_onnx.OfflineTtsVitsModelConfig(model=glob.glob(tts_dir + "/*.onnx")[0], tokens=tts_dir + "/tokens.txt", data_dir=tts_dir + "/espeak-ng-data"), num_threads=2)))
said = ["افتح واتساب", "شغل الفلاش", "علي الصوت", "قديش البطارية", "رن على أمي", "افتح الإعدادات", "ارجع", "منبه عالسبعة", "افتح يوتيوب", "طفي الضو"]
waves = []
for s in said:
    a = tts.generate(s, sid=0, speed=1.0); waves.append((np.array(a.samples, dtype=np.float32), a.sample_rate))
def run(name, rec):
    print("=====", name)
    for s, (w, sr) in zip(said, waves):
        st = rec.create_stream(); st.accept_waveform(sr, np.concatenate([np.zeros(sr // 3, np.float32), w, np.zeros(sr // 3, np.float32)]))
        t = time.time(); rec.decode_stream(st); print("  %-22s -> %-30s %.2fs" % (s, st.result.text, time.time() - t))
def attempt(name, make):
    try: run(name, make())
    except Exception as e: print(name, "FAILED", e)
def moon(kind):
    d = unpack(R + "asr-models/sherpa-onnx-moonshine-%s-ar-quantized-2026-02-27.tar.bz2" % kind)
    return sherpa_onnx.OfflineRecognizer.from_moonshine_v2(encoder=glob.glob(d + "/encoder*")[0], decoder=glob.glob(d + "/decoder*")[0], tokens=d + "/tokens.txt", num_threads=2)
def whisper(size):
    d = unpack(R + "asr-models/sherpa-onnx-whisper-%s.tar.bz2" % size)
    return sherpa_onnx.OfflineRecognizer.from_whisper(encoder=glob.glob(d + "/*encoder.int8.onnx")[0], decoder=glob.glob(d + "/*decoder.int8.onnx")[0], tokens=glob.glob(d + "/*tokens.txt")[0], language="ar", num_threads=2)
attempt("moonshine-base", lambda: moon("base"))
attempt("whisper-base", lambda: whisper("base"))
attempt("whisper-small", lambda: whisper("small"))
