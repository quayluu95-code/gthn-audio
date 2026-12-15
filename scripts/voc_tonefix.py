"""Rà soát thanh điệu file đọc Từ vựng của giọng Nam 3 (m3).
Mẫu chuẩn: giọng nam Kokoro ép đúng pinyin SGK (thanh điệu đúng theo sách).
Bản thay: Edge Nam 3 đọc 2 lần lấy lần đầu, Edge Nam 3 đọc 1 lần, file Nam 1, Nam 2 đang có.
So đường cao độ (Praat) của từng bản với mẫu chuẩn bằng DTW; bản đang dùng lệch xa hơn hẳn thì đề xuất thay.

python scripts/voc_tonefix.py gen <shard> <nshard> <out>   # tạo mẫu chuẩn + bản thay
python scripts/voc_tonefix.py score <out>                   # chấm, ghi reports/tonefix.json + listen/tone.html
"""
import asyncio, html, json, os, shutil, subprocess, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

REFV = ["zm_009", "zm_010", "zm_011"]
# Thầy đã nghe chọn riêng: giữ nguyên
PIN = {"a146afbfd9adb8bf", "7bd4dd1eeeb6f9fa", "74788b7bf9b529db", "997272312fa565c1", "43512ee8d6360f00"}
PIN_CH = set("了塞瞒系种结血应待少当场数长干哦唉临无而落")
NEW = {"导": "dao3", "裆": "dang1"}
PUNCT = "，。！？、；：,.!?…"

def items():
    vf = json.load(open(os.path.join(HERE, "voc_forced.json"), encoding="utf-8"))
    tw = {o["k"]: o for o in json.load(open(os.path.join(HERE, "voc_twice.json"), encoding="utf-8"))}
    out = []
    for o in vf:
        t = tw.get(o["k"], {})
        out.append(dict(k=o["k"], h=o["h"], py=o["py"], say=t.get("say", o["h"]), keep=t.get("keep", "second")))
    return out

# ---------------- gen ----------------
def gen(shard, nsh, out):
    import soundfile as sf
    import edge_tts
    import twice_split as T
    import force_zh
    from kokoro import KModel, KPipeline
    its = [o for i, o in enumerate(items()) if i % nsh == shard]
    for d in ("ref", "cand", "new"):
        os.makedirs(os.path.join(out, d), exist_ok=True)
    repo = "hexgrad/Kokoro-82M-v1.1-zh"
    model = KModel(repo_id=repo).eval()
    pipe = KPipeline(lang_code="z", repo_id=repo, model=model, en_callable=lambda t: "")

    def synth(text, py, voice):
        force_zh.set_queue(py)
        try:
            parts = []
            for r in pipe(text, voice=voice, speed=0.95):
                if r.audio is not None:
                    a = r.audio
                    parts.append((a.numpy() if hasattr(a, "numpy") else np.asarray(a)).astype(np.float32))
            if force_zh.remaining():
                return None
            return np.concatenate(parts) if parts else None
        finally:
            force_zh.ACTIVE[0] = False

    bad = 0
    for o in its:
        for v in REFV:
            try:
                w = synth(o["h"], o["py"], v)
                if w is not None and len(w) > 2400:
                    sf.write(os.path.join(out, "ref", f"{o['k']}.{v}.wav"), w, 24000)
                else:
                    bad += 1
            except Exception as e:
                bad += 1
                print("lỗi ref", o["h"], v, e, flush=True)
    print("ref xong", len(its), "lỗi", bad, flush=True)

    # bản chữ mới (导, 裆): giọng nữ Kokoro ép pinyin
    from gen_audio import VOICES
    for o in its:
        if o["h"] in NEW:
            for vk in ("f3", "f4"):
                w = synth(o["h"], o["py"], VOICES[vk][0].split(":", 1)[1])
                if w is not None:
                    d = os.path.join(out, "new", vk)
                    os.makedirs(d, exist_ok=True)
                    T.save(w.astype(np.float32), os.path.join(d, o["k"] + ".mp3"))

    async def edge_all():
        sem = asyncio.Semaphore(6)

        async def tts(text, voice, path):
            for t in range(5):
                try:
                    await edge_tts.Communicate(text, voice).save(path)
                    return True
                except Exception:
                    await asyncio.sleep(2 + 3 * t)
            return False

        async def one(o):
            c = o["say"].strip().rstrip(PUNCT)
            async with sem:
                tmp = os.path.join(out, "cand", o["k"] + ".tw.mp3")
                if await tts(f"{c}，{c}。", "zh-CN-YunjianNeural", tmp):
                    y = T.split(T.load(tmp), "first")
                    if y is not None and len(y) > T.SR * 0.15:
                        T.save(y, os.path.join(out, "cand", o["k"] + ".first.mp3"))
                    if o["h"] in NEW:  # chữ mới: Nam 3 theo cách cũ (lấy lần sau)
                        y2 = T.split(T.load(tmp), "second")
                        if y2 is not None:
                            d = os.path.join(out, "new", "m3"); os.makedirs(d, exist_ok=True)
                            T.save(y2, os.path.join(d, o["k"] + ".mp3"))
                    os.remove(tmp)
                tmp = os.path.join(out, "cand", o["k"] + ".pl.mp3")
                if await tts(f"{c}。", "zh-CN-YunjianNeural", tmp):
                    x = T.load(tmp)
                    y = trim(x, T.SR)
                    if y is not None:
                        T.save(y, os.path.join(out, "cand", o["k"] + ".plain.mp3"))
                    os.remove(tmp)
                if o["h"] in NEW:
                    for vk, vn in (("m1", "zh-CN-YunyangNeural"), ("m2", "zh-CN-YunxiNeural")):
                        tmp = os.path.join(out, "cand", o["k"] + "." + vk + ".tw.mp3")
                        if await tts(f"{c}，{c}。", vn, tmp):
                            y2 = T.split(T.load(tmp), "second")
                            if y2 is not None:
                                d = os.path.join(out, "new", vk); os.makedirs(d, exist_ok=True)
                                T.save(y2, os.path.join(d, o["k"] + ".mp3"))
                            os.remove(tmp)
        await asyncio.gather(*(one(o) for o in its))
    asyncio.run(edge_all())
    print("edge xong", len(os.listdir(os.path.join(out, "cand"))), flush=True)

def trim(x, sr, db=-40, pad=0.05):
    hop = int(sr * 0.01)
    n = len(x) // hop
    if n < 5:
        return None
    rms = np.sqrt(np.mean(x[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    v = np.where(20 * np.log10(rms / (rms.max() + 1e-12)) > db)[0]
    if not len(v):
        return None
    a = max(0, v[0] * hop - int(pad * sr)); b = min(len(x), (v[-1] + 1) * hop + int(0.12 * sr))
    y = x[a:b].copy()
    f = min(len(y) // 4, int(sr * 0.015))
    y[:f] *= np.linspace(0, 1, f); y[-f:] *= np.linspace(1, 0, f)
    return y

# ---------------- score ----------------
SR = 16000

def load(path):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32)

def curve(path, npts=60):
    """Đường cao độ (nửa cung so với trung vị) trên trục thời gian chuẩn hóa từ đầu đến cuối phần có tiếng."""
    import parselmouth
    x = load(path)
    if len(x) < SR * 0.1:
        return None
    s = parselmouth.Sound(np.asarray(x, dtype=np.float64), sampling_frequency=SR)
    p = s.to_pitch_ac(time_step=0.01, pitch_floor=60, pitch_ceiling=420, voicing_threshold=0.45)
    f = p.selected_array["frequency"]
    hop = int(SR * 0.01)
    n = min(len(f), len(x) // hop)
    rms = np.sqrt(np.mean(x[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    loud = 20 * np.log10(rms / (rms.max() + 1e-12)) > -35
    idx = np.where(loud)[0]
    if len(idx) < 5:
        return None
    a, b = idx[0], idx[-1]
    f = f[a:b + 1]
    v = np.where(f > 0)[0]
    if len(v) < 5:
        return None
    st = 12 * np.log2(f[v])
    med = np.median(st)
    st = np.where(st - med > 7, st - 12, st)
    st = np.where(med - st > 7, st + 12, st)
    st = st - med
    t = v / max(1, len(f) - 1)
    g = np.linspace(0, 1, npts)
    y = np.interp(g, t, st)
    # vùng không có tiếng hữu thanh (phụ âm vô thanh, khoảng lặng) giữ trọng số thấp
    w = np.array([1.0 if np.min(np.abs(t - gi)) < 0.04 else 0.3 for gi in g])
    dur = (b - a + 1) / 100.0
    return y, w, dur

def dtw(a, b, band=8):
    (ya, wa, _), (yb, wb, _) = a, b
    n, m = len(ya), len(yb)
    D = np.full((n + 1, m + 1), np.inf)
    D[0, 0] = 0
    for i in range(1, n + 1):
        lo, hi = max(1, i - band), min(m, i + band)
        for j in range(lo, hi + 1):
            c = abs(ya[i - 1] - yb[j - 1]) * min(wa[i - 1], wb[j - 1])
            D[i, j] = c + min(D[i - 1, j], D[i, j - 1], D[i - 1, j - 1])
    return D[n, m] / (n + m)

def score(out):
    import twice_split  # noqa
    its = items()
    rep, chosen = [], []
    for o in its:
        k = o["k"]
        refs = [curve(os.path.join(out, "ref", f"{k}.{v}.wav")) for v in REFV if os.path.exists(os.path.join(out, "ref", f"{k}.{v}.wav"))]
        refs = [r for r in refs if r is not None]
        if len(refs) < 2:
            continue
        noise = np.mean([dtw(refs[i], refs[j]) for i in range(len(refs)) for j in range(i + 1, len(refs))])
        cands = {"cur": os.path.join(ROOT, "audio", "m3", k + ".mp3"),
                 "first": os.path.join(out, "cand", k + ".first.mp3"),
                 "plain": os.path.join(out, "cand", k + ".plain.mp3"),
                 "m1": os.path.join(ROOT, "audio", "m1", k + ".mp3"),
                 "m2": os.path.join(ROOT, "audio", "m2", k + ".mp3")}
        d = {}
        for c, p in cands.items():
            if os.path.exists(p):
                cv = curve(p)
                if cv is not None:
                    d[c] = float(np.mean([dtw(cv, r) for r in refs]))
        if "cur" not in d:
            continue
        r = dict(k=k, h=o["h"], py=" ".join(p for _, p in o["py"]), noise=round(float(noise), 3), d={c: round(x, 3) for c, x in d.items()})
        pin = k in PIN or (len(o["h"]) == 1 and o["h"] in PIN_CH)
        cur = d["cur"]
        m3 = {c: x for c, x in d.items() if c in ("first", "plain")}
        pick = None
        if not pin:
            if m3:
                c, x = min(m3.items(), key=lambda kv: kv[1])
                if cur - x > max(0.35, 0.3 * cur):
                    pick = c
            if pick is None:
                oth = {c: x for c, x in d.items() if c in ("m1", "m2")}
                if oth:
                    c, x = min(oth.items(), key=lambda kv: kv[1])
                    if cur - x > max(0.5, 0.4 * cur):
                        pick = c
        r["pick"] = pick
        r["pin"] = pin
        rep.append(r)
        if pick:
            chosen.append((o, pick, cands[pick]))
    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    json.dump(rep, open(os.path.join(ROOT, "reports", "tonefix.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    # thống kê
    cur = np.array([r["d"]["cur"] for r in rep]); noi = np.array([r["noise"] for r in rep])
    print("số từ chấm:", len(rep), "| lệch Nam 3 hiện tại: trung vị %.2f, p90 %.2f | lệch giữa các mẫu chuẩn: trung vị %.2f" %
          (np.median(cur), np.percentile(cur, 90), np.median(noi)), flush=True)
    from collections import Counter
    print("đề xuất thay:", len(chosen), Counter(c for _, c, _ in chosen), flush=True)
    for w in ["主持人", "主持", "意见", "装饰", "倒", "警察", "检查", "打扮", "心理", "友谊", "叔叔"]:
        for r in rep:
            if r["h"] == w:
                print("  ", w, r["py"], r["d"], "noise", r["noise"], "->", r["pick"], flush=True)
    worst = sorted(rep, key=lambda r: -r["d"]["cur"])[:40]
    print("40 từ lệch nhất:", [(r["h"], r["d"]["cur"], r["pick"]) for r in worst], flush=True)
    # trang nghe thử
    dd = os.path.join(ROOT, "listen", "tone")
    shutil.rmtree(dd, ignore_errors=True)
    os.makedirs(dd)
    from pypinyin.contrib.tone_convert import to_tone
    LAB = {"first": "Nam 3 (đọc lại)", "plain": "Nam 3 (đọc 1 lần)", "m1": "Nam 1", "m2": "Nam 2"}
    rows = ""
    for o, c, p in sorted(chosen, key=lambda t: t[0]["h"]):
        fn = f"{o['k']}.new.mp3"
        shutil.copy(p, os.path.join(dd, fn))
        shutil.copy(os.path.join(ROOT, "audio", "m3", o["k"] + ".mp3"), os.path.join(dd, f"{o['k']}.old.mp3"))
        py = " ".join(to_tone(x) for _, x in o["py"])
        rows += (f'<tr><td class="h">{html.escape(o["h"])}<br><span>{html.escape(py)}</span></td>'
                 f'<td><button data-s="tone/{o["k"]}.old.mp3">▶</button></td>'
                 f'<td><button data-s="tone/{fn}">▶</button><small>{LAB[c]}</small></td></tr>')
    page = f"""<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Từ vựng Nam 3: bản cũ và bản sửa thanh điệu</title><style>
body{{font-family:system-ui,sans-serif;margin:0;padding:16px;background:#fafaf7;color:#222}}h1{{font-size:1.1rem}}
table{{border-collapse:collapse;width:100%;max-width:560px}}td,th{{border-bottom:1px solid #e5e2da;padding:8px;text-align:center}}
td.h{{text-align:left;font-size:1.3rem}}td.h span{{font-size:.85rem;color:#666}}button{{font-size:1.1rem;padding:6px 14px;border-radius:10px;border:1px solid #ccc;background:#fff}}
small{{display:block;color:#888;font-size:.7rem;margin-top:2px}}</style></head><body>
<h1>Từ vựng giọng Nam 3: {len(chosen)} từ đã sửa thanh điệu</h1><p>Cột “Bản cũ” là file trước khi sửa, cột “Bản mới” là file sau khi sửa.</p>
<table><tr><th>Từ</th><th>Bản cũ</th><th>Bản mới</th></tr>{rows}</table>
<script>let a=new Audio();document.addEventListener('click',e=>{{const b=e.target.closest('button[data-s]');if(!b)return;a.pause();a=new Audio(b.dataset.s+'?v=2');a.play()}})</script></body></html>"""
    open(os.path.join(ROOT, "listen", "tone.html"), "w", encoding="utf-8").write(page)

if __name__ == "__main__":
    if sys.argv[1] == "gen":
        gen(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4])
    else:
        score(sys.argv[2])
