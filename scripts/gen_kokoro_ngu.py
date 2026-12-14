"""Tạo lại giọng nữ Kokoro cho phần Ngữ âm, ép đọc đúng pinyin trong SGK.
Dùng: python scripts/gen_kokoro_ngu.py <khóa giọng> <thư mục ra>
Danh sách câu và pinyin từng chữ: scripts/ngu_forced.json (k = tên file, h = chữ Hán gốc)."""
import json, os, subprocess, sys, traceback
import numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gen_audio import VOICES
import force_zh

vk, out = sys.argv[1], sys.argv[2]
voice = VOICES[vk][0].split(":", 1)[1]
items = json.load(open(os.path.join(HERE, sys.argv[3] if len(sys.argv) > 3 else "ngu_forced.json"), encoding="utf-8"))
os.makedirs(os.path.join(out, vk), exist_ok=True)

from kokoro import KModel, KPipeline
repo = "hexgrad/Kokoro-82M-v1.1-zh"
model = KModel(repo_id=repo).eval()
pipe = KPipeline(lang_code="z", repo_id=repo, model=model, en_callable=lambda t: "")
GAP = np.zeros(int(24000 * 0.12), dtype=np.float32)

def synth(t, py):
    force_zh.set_queue(py)
    try:
        parts = []
        for r in pipe(t, voice=voice, speed=0.95):
            a = r.audio
            if a is None:
                continue
            a = a.numpy() if hasattr(a, "numpy") else np.asarray(a)
            if parts:
                parts.append(GAP)
            parts.append(a.astype(np.float32))
        if force_zh.remaining():
            raise force_zh.Mismatch("còn %d chữ chưa dùng" % force_zh.remaining())
        return np.concatenate(parts) if parts else None
    finally:
        force_zh.ACTIVE[0] = False

fail = 0
for i, o in enumerate(items):
    p = os.path.join(out, vk, o["k"] + ".mp3")
    try:
        w = synth(o["h"], o["py"])
        if w is None or len(w) < 2400:
            raise ValueError("không có âm thanh")
        wav = p[:-4] + ".wav"
        sf.write(wav, w, 24000)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", wav, "-ac", "1", "-b:a", "40k", p], check=True)
        os.remove(wav)
    except Exception:
        fail += 1
        print("FAILED:", o["h"], file=sys.stderr)
        traceback.print_exc(limit=2)
print(vk, "xong", len(items) - fail, "/", len(items), "câu,", fail, "lỗi", flush=True)
