"""Tạo MP3 bằng giọng nữ Kokoro (mã nguồn mở, không cần tài khoản).
Dùng: python scripts/gen_kokoro.py <khóa giọng> <phần> <tổng số phần> <thư mục ra>
Chỉ tạo câu còn thiếu trong audio/<khóa giọng>, chia đều theo phần để chạy song song."""
import json, os, subprocess, sys, traceback
import numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_audio import VOICES, ROOT, AUDIO, key

vk, part, parts, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
voice = VOICES[vk][0].split(":", 1)[1]
texts = json.load(open(os.path.join(ROOT, "texts.json"), encoding="utf-8"))
texts = [t.replace("＊", "").replace("*", "").strip() for t in texts]
have = os.path.join(AUDIO, vk)
todo = sorted({key(t): t for t in texts if t and not os.path.exists(os.path.join(have, key(t) + ".mp3"))}.items())
todo = todo[part::parts]
print(vk, voice, "phần", part, "cần tạo", len(todo), flush=True)
os.makedirs(os.path.join(out, vk), exist_ok=True)

from kokoro import KModel, KPipeline
repo = "hexgrad/Kokoro-82M-v1.1-zh"
model = KModel(repo_id=repo).eval()
en = KPipeline(lang_code="a", repo_id=repo, model=False)
def en_callable(t):
    try:
        return next(en(t)).phonemes
    except Exception:
        return ""
pipe = KPipeline(lang_code="z", repo_id=repo, model=model, en_callable=en_callable)
GAP = np.zeros(int(24000 * 0.12), dtype=np.float32)

def synth(t):
    parts_ = []
    for r in pipe(t, voice=voice, speed=0.95):
        a = r.audio
        if a is None:
            continue
        a = a.numpy() if hasattr(a, "numpy") else np.asarray(a)
        if parts_:
            parts_.append(GAP)
        parts_.append(a.astype(np.float32))
    return np.concatenate(parts_) if parts_ else None

fail = 0
for i, (k, t) in enumerate(todo):
    p = os.path.join(out, vk, k + ".mp3")
    try:
        w = synth(t)
        if w is None or len(w) < 2400:
            raise ValueError("không có âm thanh")
        wav = p[:-4] + ".wav"
        sf.write(wav, w, 24000)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", wav, "-ac", "1", "-b:a", "40k", p], check=True)
        os.remove(wav)
    except Exception:
        fail += 1
        print("FAILED:", t, file=sys.stderr)
        traceback.print_exc(limit=1)
    if i % 200 == 0:
        print(vk, "phần", part, i, "/", len(todo), flush=True)
print(vk, "phần", part, "xong,", fail, "câu lỗi", flush=True)
