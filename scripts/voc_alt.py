"""Bản thay cho chữ mà giọng Edge đọc sai thanh: giọng nam Kokoro ép đúng pinyin SGK,
cộng file đang có của giọng Nam 1, Nam 2, để thầy nghe chọn.
Dùng: python scripts/voc_alt.py <chữ,chữ...>  -> listen/alt/*.mp3, listen/alt.html"""
import html, json, os, subprocess, sys
import numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import force_zh
from pypinyin.contrib.tone_convert import to_tone
from huggingface_hub import list_repo_files
from kokoro import KModel, KPipeline

repo = "hexgrad/Kokoro-82M-v1.1-zh"
zm = sorted(f.split("/")[-1][:-3] for f in list_repo_files(repo) if f.startswith("voices/zm_") and f.endswith(".pt"))
print("giọng nam Kokoro:", zm, flush=True)
pick = zm[:6]
model = KModel(repo_id=repo).eval()
pipe = KPipeline(lang_code="z", repo_id=repo, model=model, en_callable=lambda t: "")

def synth(c, py, voice):
    force_zh.set_queue([[c, py]])
    try:
        parts = []
        for r in pipe(c, voice=voice, speed=0.9):
            if r.audio is not None:
                a = r.audio
                parts.append((a.numpy() if hasattr(a, "numpy") else np.asarray(a)).astype(np.float32))
        return np.concatenate(parts) if parts else None
    finally:
        force_zh.ACTIVE[0] = False

items = json.load(open(os.path.join(HERE, "voc_forced.json"), encoding="utf-8"))
by = {}
for o in items:
    by.setdefault(o["h"], o)
d = os.path.join(ROOT, "listen", "alt")
os.makedirs(d, exist_ok=True)
chars = [c for c in sys.argv[1].split(",") if c]
cols = ["Nam 1 đang có", "Nam 2 đang có"] + [f"Kokoro {v[3:]}" for v in pick]
rows = ""
for i, c in enumerate(chars):
    o = by[c]
    py = o["py"][0][1]
    cells = []
    for v in ("m1", "m2"):
        p = os.path.join(ROOT, "audio", v, o["k"] + ".mp3")
        cells.append(f"../audio/{v}/{o['k']}.mp3" if os.path.exists(p) else None)
    for v in pick:
        fn = f"{i:02d}_{v}.mp3"
        try:
            w = synth(c, py, v)
            if w is None or len(w) < 2400:
                raise ValueError("rỗng")
            wav = os.path.join(d, fn[:-4] + ".wav")
            sf.write(wav, w, 24000)
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", wav, "-ac", "1", "-b:a", "48k",
                            os.path.join(d, fn)], check=True)
            os.remove(wav)
            cells.append("alt/" + fn)
        except Exception as e:
            print("lỗi", c, v, e, flush=True)
            cells.append(None)
    print(c, py, cells, flush=True)
    tds = "".join(f'<td><button data-s="{u}">▶</button></td>' if u else "<td>–</td>" for u in cells)
    rows += f'<tr><td class="h">{html.escape(c)}<br><span>{html.escape(to_tone(py))}</span></td><td><button class="cur" data-s="../audio/m3/{o["k"]}.mp3">▶</button></td>{tds}</tr>'
th = "".join(f"<th>{chr(65 + j)}<small>{html.escape(n)}</small></th>" for j, n in enumerate(cols))
page = f"""<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Nghe thử bản thay cho chữ đọc sai</title><style>
body{{font-family:system-ui,sans-serif;margin:0;padding:16px;background:#fafaf7;color:#222}}
h1{{font-size:20px;margin:0 0 6px}}p{{margin:0 0 14px;color:#555;font-size:15px;line-height:1.45}}
.w{{overflow-x:auto}}table{{border-collapse:collapse;background:#fff}}
th,td{{border:1px solid #e3e1da;padding:8px 6px;text-align:center}}
th{{font-size:15px;background:#f2f0ea}}th small{{display:block;font-weight:400;font-size:11px;color:#666;margin-top:2px}}
td.h{{font-size:26px;line-height:1.2}}td.h span{{font-size:14px;color:#b4232a}}
button{{font-size:18px;width:44px;height:40px;border-radius:10px;border:1px solid #ccc;background:#fff}}
button.cur{{background:#f2f0ea}}button.on{{background:#fde7c3;border-color:#e0a84b}}
</style></head><body><h1>Bản thay cho chữ giọng Nam 3 đọc sai</h1>
<p>Cột "Nam 3 hiện nay" là file đang phát trên trang. Cột A, B là file của giọng Nam 1, Nam 2. Các cột sau là giọng nam khác, được ép đọc đúng phiên âm SGK.
Thầy nhắn lại cột nào đúng cho từng chữ, em sẽ đưa bản đó vào giọng Nam 3.</p>
<div class="w"><table><tr><th>Chữ</th><th>Nam 3<small>hiện nay</small></th>{th}</tr>{rows}</table></div>
<script>let a=new Audio(),b=null;document.addEventListener('click',e=>{{const t=e.target.closest('button[data-s]');if(!t)return;
if(b)b.classList.remove('on');b=t;t.classList.add('on');a.pause();a=new Audio(t.dataset.s+'?v='+Date.now());a.onended=()=>t.classList.remove('on');a.play();}});</script>
</body></html>"""
open(os.path.join(ROOT, "listen", "alt.html"), "w", encoding="utf-8").write(page)
