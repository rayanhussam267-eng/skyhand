import sys, sherpa_onnx
d="vits-piper-ar_JO-kareem-medium"
t=sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(vits=sherpa_onnx.OfflineTtsVitsModelConfig(model=d+"/ar_JO-kareem-medium.onnx",tokens=d+"/tokens.txt",data_dir=d+"/espeak-ng-data"),num_threads=2)))
a=t.generate("افتح واتساب",sid=0,speed=1.0)
sys.exit(0 if a.sample_rate>0 and len(a.samples)>1000 else 1)
