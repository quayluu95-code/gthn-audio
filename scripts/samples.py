"""Tạo vài câu mẫu bằng các giọng nữ mã nguồn mở để nghe thử (không cần tài khoản)."""
import os, sys, subprocess, json, traceback
import numpy as np, soundfile as sf
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "samples")
os.makedirs(OUT, exist_ok=True)
SENT = [
    "你好！欢迎大家来学习汉语。",
    "他高兴的说：“咱们一会打滴去吧。”",
    "时间过得真快，下周考完试就要放寒假了。我打算去云南旅行。",
]
made = []

def save(name, label, wavs, sr):
    for i, w in enumerate(wavs):
        p = os.path.join(OUT, f"{name}_{i+1}")
        sf.write(p + ".wav", w, sr)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", p + ".wav", "-ac", "1", "-b:a", "64k", p + ".mp3"], check=True)
        os.remove(p + ".wav")
    made.append({"id": name, "label": label})
    print("ok", name, flush=True)

# 1) Kokoro 82M v1.1-zh (nhiều giọng nữ tiếng phổ thông)
try:
    from kokoro import KModel, KPipeline
    import torch
    repo = "hexgrad/Kokoro-82M-v1.1-zh"
    model = KModel(repo_id=repo).eval()
    en = KPipeline(lang_code="a", repo_id=repo, model=False)
    def en_callable(t):
        return next(en(t)).phonemes
    pipe = KPipeline(lang_code="z", repo_id=repo, model=model, en_callable=en_callable)
    for v in ["zf_001", "zf_002", "zf_003", "zf_004", "zf_005", "zf_017", "zf_018", "zf_019", "zf_021", "zf_022", "zf_023", "zf_024"]:
        try:
            wavs = []
            for s in SENT:
                parts = [r.audio.numpy() if hasattr(r.audio, "numpy") else np.asarray(r.audio) for r in pipe(s, voice=v, speed=0.95)]
                wavs.append(np.concatenate(parts))
            save("kokoro_" + v, "Kokoro " + v, wavs, 24000)
        except Exception:
            traceback.print_exc()
except Exception:
    traceback.print_exc()

# 2) Piper zh_CN huayan
try:
    base = "https://huggingface.co/rhasspy/piper-voices/resolve/main/zh/zh_CN/huayan/medium/"
    for f in ["zh_CN-huayan-medium.onnx", "zh_CN-huayan-medium.onnx.json"]:
        subprocess.run(["curl", "-sSL", "-o", "/tmp/" + f, base + f], check=True)
    wavs = []
    for i, s in enumerate(SENT):
        subprocess.run(["piper", "-m", "/tmp/zh_CN-huayan-medium.onnx", "-f", f"/tmp/p{i}.wav"], input=s.encode(), check=True)
        w, sr = sf.read(f"/tmp/p{i}.wav"); wavs.append(w)
    save("piper_huayan", "Piper Hoa Nghiên", wavs, sr)
except Exception:
    traceback.print_exc()

rows = "".join(
    f'<div class="v"><b>{i+1}. {m["label"]}</b>' + "".join(
        f'<div><audio controls preload="none" src="{m["id"]}_{k+1}.mp3"></audio> <span>{SENT[k]}</span></div>' for k in range(len(SENT)))
    + "</div>" for i, m in enumerate(made))
html = ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Nghe thử giọng nữ</title><style>body{font-family:system-ui;max-width:760px;margin:20px auto;padding:0 12px}'
        '.v{border:1px solid #ddd;border-radius:10px;padding:10px;margin:10px 0}audio{height:32px;vertical-align:middle}span{font-size:15px}</style>'
        '<h2>Nghe thử giọng nữ</h2><p>Nghe rồi chọn 2 giọng (theo số thứ tự).</p>' + rows)
open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(html)
json.dump(made, open(os.path.join(OUT, "list.json"), "w"), ensure_ascii=False)
print("made", len(made))
