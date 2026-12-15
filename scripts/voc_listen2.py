"""Trang nghe thử cách đọc Từ vựng giọng Nam 3 (từ 2 chữ trở lên bị nuốt âm cuối).
Cột: Đang dùng, A đọc 2 lần lấy lần đầu, B đọc 1 lần, C đọc 1 lần chậm hơn, D đọc 3 lần lấy lần giữa.
In thêm độ "đầy" của âm tiết cuối (tỉ lệ khung hữu thanh ở 40% cuối) cho từng file.
python scripts/voc_listen2.py "装饰,意见,..." """
import asyncio, html, json, os, subprocess, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import edge_tts
import twice_split as T
from gen_audio import key

V = "zh-CN-YunjianNeural"
OUT = os.path.join(ROOT, "listen", "cach")
os.makedirs(OUT, exist_ok=True)
words = [w for w in sys.argv[1].split(",") if w]
vf = {o["h"]: o for o in json.load(open(os.path.join(HERE, "voc_forced.json"), encoding="utf-8"))}

def runs_split3(x):
    hop = int(T.SR * 0.01); n = len(x) // hop
    rms = np.sqrt(np.mean(x[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    sil = 20 * np.log10(rms / (rms.max() + 1e-12)) < -38
    v = np.where(~sil)[0]
    a, b = v[0], v[-1]
    runs, i = [], a
    while i <= b:
        if sil[i]:
            j = i
            while j <= b and sil[j]:
                j += 1
            runs.append((j - i, i, j)); i = j
        else:
            i += 1
    big = sorted(sorted(runs)[-2:], key=lambda r: r[1])
    if len(big) < 2:
        return None
    s, e = max(0, big[0][2] - 6), min(n, big[1][1] + 15)
    y = x[s * hop: e * hop].copy()
    f = int(T.SR * 0.015); y[:f] *= np.linspace(0, 1, f); y[-f:] *= np.linspace(1, 0, f)
    return y

def trim(x):
    hop = int(T.SR * 0.01); n = len(x) // hop
    rms = np.sqrt(np.mean(x[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    v = np.where(20 * np.log10(rms / (rms.max() + 1e-12)) > -40)[0]
    y = x[max(0, v[0] * hop - 1200): min(len(x), (v[-1] + 1) * hop + 2900)].copy()
    f = int(T.SR * 0.015); y[:f] *= np.linspace(0, 1, f); y[-f:] *= np.linspace(1, 0, f)
    return y

def fullness(path):
    import parselmouth
    x = T.load(path)
    s = parselmouth.Sound(np.asarray(x, dtype=np.float64), sampling_frequency=T.SR)
    f = s.to_pitch_ac(time_step=0.01, pitch_floor=60, pitch_ceiling=420, voicing_threshold=0.45).selected_array["frequency"]
    hop = int(T.SR * 0.01); n = min(len(f), len(x) // hop)
    rms = np.sqrt(np.mean(x[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    idx = np.where(20 * np.log10(rms / (rms.max() + 1e-12)) > -35)[0]
    a, b = idx[0], idx[-1]
    seg = f[a + int((b - a) * 0.6): b + 1]
    return round(float(np.mean(seg > 0)), 2), round((b - a) / 100, 2)

async def tts(text, path, **kw):
    for t in range(5):
        try:
            await edge_tts.Communicate(text, V, **kw).save(path); return True
        except Exception:
            await asyncio.sleep(2 + 3 * t)
    return False

async def main():
    rows, stat = "", {c: [] for c in "0ABCD"}
    for i, w in enumerate(words):
        o = vf.get(w)
        k = o["k"] if o else key(w)
        cells = {"0": f"../audio/m3/{k}.mp3"}
        tmp = os.path.join(OUT, "tmp.mp3")
        if await tts(f"{w}，{w}。", tmp):
            y = T.split(T.load(tmp), "first")
            if y is not None:
                T.save(y, os.path.join(OUT, f"{i:02d}A.mp3")); cells["A"] = f"cach/{i:02d}A.mp3"
        if await tts(f"{w}。", tmp):
            T.save(trim(T.load(tmp)), os.path.join(OUT, f"{i:02d}B.mp3")); cells["B"] = f"cach/{i:02d}B.mp3"
        if await tts(f"{w}。", tmp, rate="-20%"):
            T.save(trim(T.load(tmp)), os.path.join(OUT, f"{i:02d}C.mp3")); cells["C"] = f"cach/{i:02d}C.mp3"
        if await tts(f"{w}，{w}，{w}。", tmp):
            y = runs_split3(T.load(tmp))
            if y is not None:
                T.save(y, os.path.join(OUT, f"{i:02d}D.mp3")); cells["D"] = f"cach/{i:02d}D.mp3"
        if os.path.exists(tmp):
            os.remove(tmp)
        line = []
        for c in "0ABCD":
            if c in cells:
                p = os.path.join(ROOT, "listen", cells[c])
                if os.path.exists(p):
                    fu = fullness(p); stat[c].append(fu[0]); line.append(f"{c}={fu}")
        print(w, " ".join(line), flush=True)
        py = " ".join(p for _, p in o["py"]) if o else ""
        from pypinyin.contrib.tone_convert import to_tone
        pys = " ".join(to_tone(p) for p in py.split()) if py else ""
        tds = "".join(f'<td><button data-s="{cells[c]}">▶</button></td>' if c in cells else "<td>–</td>" for c in "0ABCD")
        rows += f'<tr><td class="h">{html.escape(w)}<br><span>{html.escape(pys)}</span></td>{tds}</tr>'
    print("trung bình độ đầy âm cuối:", {c: round(float(np.mean(v)), 2) for c, v in stat.items() if v}, flush=True)
    page = f"""<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Nghe thử cách đọc Từ vựng (Nam 3)</title><style>
body{{font-family:system-ui,sans-serif;margin:0;padding:12px;background:#fafaf7;color:#222}}h1{{font-size:1.05rem}}
table{{border-collapse:collapse;width:100%;max-width:620px}}td,th{{border-bottom:1px solid #e5e2da;padding:6px 3px;text-align:center}}
th small{{display:block;font-weight:400;color:#777;font-size:.68rem}}td.h{{text-align:left;font-size:1.2rem}}td.h span{{font-size:.8rem;color:#666}}
button{{font-size:1rem;padding:6px 10px;border-radius:10px;border:1px solid #ccc;background:#fff}}</style></head><body>
<h1>Từ vựng giọng Nam 3: chọn cách đọc rõ thanh nhất</h1>
<table><tr><th>Từ</th><th>Đang dùng<small>đọc 2 lần, lấy lần sau</small></th><th>A<small>đọc 2 lần, lấy lần đầu</small></th><th>B<small>đọc 1 lần</small></th><th>C<small>đọc 1 lần, chậm hơn</small></th><th>D<small>đọc 3 lần, lấy lần giữa</small></th></tr>{rows}</table>
<script>let a=new Audio();document.addEventListener('click',e=>{{const b=e.target.closest('button[data-s]');if(!b)return;a.pause();a=new Audio(b.dataset.s+'?v=3');a.play()}})</script></body></html>"""
    open(os.path.join(ROOT, "listen", "cach.html"), "w", encoding="utf-8").write(page)

asyncio.run(main())
