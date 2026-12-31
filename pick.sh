pip index versions sherpa-onnx 2>/dev/null | head -2
T=https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-ar_JO-kareem-medium.tar.bz2
curl -sLO $T && tar xjf vits-piper-ar_JO-kareem-medium.tar.bz2
for v in $(pip index versions sherpa-onnx 2>/dev/null | sed -n 's/.*Available versions: //p' | tr -d ',' | tr ' ' '\n' | head -14); do
  pip install -q --force-reinstall sherpa-onnx==$v soundfile >/dev/null 2>&1 || continue
  if python try.py 2>/dev/null; then echo "TTS OK $v"; break; else echo "TTS FAIL $v"; fi
done
