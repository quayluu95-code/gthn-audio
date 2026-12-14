"""Trang nghe thử giọng nam cho Từ vựng (vd 警察 bị Nam 3 đọc sai thanh điệu).
Mỗi từ: Nam 3 hiện tại, Nam 3 vài cách đọc khác (edge-tts), và giọng nam Kokoro ép đúng pinyin SGK."""
import asyncio, json, os, shutil, subprocess, sys, traceback
import numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
OUT = os.path.join(ROOT, "samples", "nam")
os.makedirs(OUT, exist_ok=True)
words = json.load(open(os.path.join(HERE, "samples_m_words.json"), encoding="utf-8"))
cols = []  # (id, nhãn)

def mp3(wav, p):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", wav, "-ac", "1", "-b:a", "48k", p], check=True)

# A) Nam 3 đang dùng trên trang
cols.append(("hien", "Nam 3 đang dùng"))
for o in words:
    src = os.path.join(ROOT, "audio", "m3", o["k"] + ".mp3")
    if os.path.exists(src):
        shutil.copy(src, os.path.join(OUT, f"hien_{o['k']}.mp3"))

# B) Nam 3 (edge-tts) vài cách khác
import edge_tts
EDGE = [("cham", "Nam 3 đọc chậm hơn", dict(rate="-20%"), "{}"),
        ("cham2", "Nam 3 thêm dấu chấm", {}, "{}。"),
        ("nhac", "Nam 3 đọc 2 lần, lấy lần sau", {}, "{0}，{0}。")]
async def edge_all():
    for cid, lab, kw, fmt in EDGE:
        ok = 0
        for o in words:
            p = os.path.join(OUT, f"{cid}_{o['k']}.mp3")
            for t in range(4):
                try:
                    await edge_tts.Communicate(fmt.format(o["h"]), "zh-CN-YunjianNeural", **kw).save(p)
                    ok += 1
                    break
                except Exception:
                    await asyncio.sleep(3)
        if ok:
            cols.append((cid, lab))
asyncio.run(edge_all())

# C) Giọng nam Kokoro, ép đúng pinyin SGK
try:
    import force_zh
    from kokoro import KModel, KPipeline
    repo = "hexgrad/Kokoro-82M-v1.1-zh"
    model = KModel(repo_id=repo).eval()
    pipe = KPipeline(lang_code="z", repo_id=repo, model=model, en_callable=lambda t: "")
    n = 0
    for v in ["zm_009", "zm_010", "zm_011", "zm_012", "zm_013", "zm_014", "zm_015", "zm_016", "zm_020", "zm_025", "zm_029", "zm_030", "zm_031", "zm_032"]:
        try:
            for o in words:
                force_zh.set_queue(o["py"])
                try:
                    parts = [np.asarray(r.audio.numpy() if hasattr(r.audio, "numpy") else r.audio, dtype=np.float32)
                             for r in pipe(o["h"], voice=v, speed=0.95) if r.audio is not None]
                finally:
                    force_zh.ACTIVE[0] = False
                w = os.path.join(OUT, "t.wav")
                sf.write(w, np.concatenate(parts), 24000)
                mp3(w, os.path.join(OUT, f"{v}_{o['k']}.mp3"))
                os.remove(w)
            n += 1
            cols.append((v, f"Giọng nam mới {n} (Kokoro {v}), ép pinyin SGK"))
            print("ok", v, flush=True)
        except Exception:
            traceback.print_exc()
except Exception:
    traceback.print_exc()

def py(o):
    return " ".join(p for c, p in o["py"])
rows = ""
for i, (cid, lab) in enumerate(cols):
    cells = "".join(f'<div class="w"><span class="h">{o["h"]}</span><audio controls preload="none" src="{cid}_{o["k"]}.mp3"></audio></div>'
                    for o in words if os.path.exists(os.path.join(OUT, f"{cid}_{o['k']}.mp3")))
    rows += f'<div class="v"><b>{i+1}. {lab}</b><div class="g">{cells}</div></div>'
head = " · ".join(f'{o["h"]} {py(o)}' for o in words)
html = ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Nghe thử giọng nam – Từ vựng</title><style>body{font-family:system-ui;max-width:860px;margin:20px auto;padding:0 12px}'
        '.v{border:1px solid #ddd;border-radius:10px;padding:10px;margin:10px 0}.g{display:flex;flex-wrap:wrap;gap:8px;margin-top:6px}'
        '.w{display:flex;align-items:center;gap:6px}.h{font-size:20px}audio{height:32px;width:170px}</style>'
        f'<h2>Nghe thử giọng nam – Từ vựng</h2><p>Pinyin SGK: {head}</p><p>Nghe rồi báo số thứ tự cách đọc đúng và nghe hay nhất.</p>' + rows)
open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(html)
print("cols", len(cols))
