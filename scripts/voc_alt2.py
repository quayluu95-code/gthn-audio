"""Bản thay cho từ (nhiều chữ) mà mọi cách đọc của Nam 3 vẫn sai thanh: Nam 1, Nam 2 đang có,
giọng nam Kokoro ép đúng pinyin SGK, và Nam 3 đọc chữ đồng âm (đọc 3 lần lấy lần giữa).
python scripts/voc_alt2.py '装饰:装式|装事;意见:意件|亿见'  -> listen/alt2/*.mp3, listen/alt2.html"""
import asyncio, html, json, os, subprocess, sys
import numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import force_zh
import twice_split as T
import edge_tts
from pypinyin.contrib.tone_convert import to_tone
from kokoro import KModel, KPipeline

spec = []
for part in sys.argv[1].split(";"):
    w, hs = part.split(":")
    spec.append((w, [h for h in hs.split("|") if h]))
vf = {o["h"]: o for o in json.load(open(os.path.join(HERE, "voc_forced.json"), encoding="utf-8"))}
repo = "hexgrad/Kokoro-82M-v1.1-zh"
model = KModel(repo_id=repo).eval()
pipe = KPipeline(lang_code="z", repo_id=repo, model=model, en_callable=lambda t: "")
ZM = ["zm_009", "zm_010", "zm_011", "zm_012", "zm_013", "zm_014"]
D = os.path.join(ROOT, "listen", "alt2")
os.makedirs(D, exist_ok=True)

def synth(w, py, voice):
    force_zh.set_queue(py)
    try:
        parts = []
        for r in pipe(w, voice=voice, speed=0.9):
            if r.audio is not None:
                a = r.audio
                parts.append((a.numpy() if hasattr(a, "numpy") else np.asarray(a)).astype(np.float32))
        return np.concatenate(parts) if parts else None
    finally:
        force_zh.ACTIVE[0] = False

async def edge_mid(text, path):
    tmp = path + ".tmp.mp3"
    for t in range(5):
        try:
            await edge_tts.Communicate(f"{text}，{text}，{text}。", "zh-CN-YunjianNeural").save(tmp)
            break
        except Exception:
            await asyncio.sleep(3)
    else:
        return False
    y = T.split3(T.load(tmp))
    os.remove(tmp)
    if y is None:
        return False
    T.save(y, path)
    return True

blocks = ""
for i, (w, homs) in enumerate(spec):
    o = vf[w]
    opts = [("Nam 3 đang dùng", f"../audio/m3/{o['k']}.mp3"), ("Nam 1", f"../audio/m1/{o['k']}.mp3"), ("Nam 2", f"../audio/m2/{o['k']}.mp3")]
    for v in ZM:
        fn = f"{i:02d}_{v}.mp3"
        try:
            a = synth(w, o["py"], v)
            if a is None or len(a) < 2400:
                raise ValueError("rỗng")
            wav = os.path.join(D, fn[:-4] + ".wav")
            sf.write(wav, a, 24000)
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", wav, "-ac", "1", "-b:a", "48k", os.path.join(D, fn)], check=True)
            os.remove(wav)
            opts.append((f"Kokoro {v[3:]}", "alt2/" + fn))
        except Exception as e:
            print("lỗi", w, v, e, flush=True)
    for j, h in enumerate(homs):
        fn = f"{i:02d}_h{j}.mp3"
        if asyncio.run(edge_mid(h, os.path.join(D, fn))):
            opts.append((f"Nam 3 đọc {h}", "alt2/" + fn))
    print(w, [x for x, _ in opts], flush=True)
    py = " ".join(to_tone(p) for _, p in o["py"])
    btns = "".join(f'<button data-s="{u}"><b>{chr(65 + n)}</b> {html.escape(lab)}</button>' for n, (lab, u) in enumerate(opts))
    blocks += f'<section><h2>{html.escape(w)} <span>{html.escape(py)}</span></h2><div class="g">{btns}</div></section>'
page = f"""<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Bản thay cho từ còn đọc sai</title><style>
body{{font-family:system-ui,sans-serif;margin:0;padding:14px;background:#fafaf7;color:#222;max-width:620px}}h1{{font-size:1.05rem}}
section{{border-bottom:1px solid #e5e2da;padding:8px 0 14px}}h2{{font-size:1.5rem;margin:6px 0}}h2 span{{font-size:.95rem;color:#666;font-weight:400}}
.g{{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:8px}}
button{{font-size:.95rem;padding:9px 10px;border-radius:10px;border:1px solid #ccc;background:#fff;text-align:left}}button b{{color:#b03a2e}}</style></head><body>
<h1>Từ còn đọc sai: nghe và chọn bản đúng (theo chữ cái)</h1>{blocks}
<script>let a=new Audio();document.addEventListener('click',e=>{{const b=e.target.closest('button[data-s]');if(!b)return;a.pause();a=new Audio(b.dataset.s+'?v=4');a.play()}})</script></body></html>"""
open(os.path.join(ROOT, "listen", "alt2.html"), "w", encoding="utf-8").write(page)
