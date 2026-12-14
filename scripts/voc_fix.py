"""Sửa Từ vựng giọng nam đọc sai phiên âm SGK.
Máy (Whisper) nghe từng file. File nào nghe không đúng pinyin SGK thì tạo lại bằng vài cách
và giữ cách đầu tiên máy nghe đúng:
  - chữ đơn có nhiều cách đọc (塞, 了...) đọc bằng chữ đồng âm chỉ có một cách đọc (腮 sāi, 瞭 liǎo...),
  - đọc 2 lần lấy lần sau, hoặc đọc 1 lần.
Dùng: python scripts/voc_fix.py <m1|m2|m3> <thư mục ra>
Ra: <out>/<giọng>/<key>.mp3 cho file đổi, <out>/report_<giọng>.json cho mọi từ."""
import asyncio, json, os, re, sys
from collections import Counter
import edge_tts
from faster_whisper import WhisperModel
from pypinyin.pinyin_dict import pinyin_dict
from pypinyin.phrases_dict import phrases_dict
from pypinyin.contrib.tone_convert import to_tone3

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import twice_split as T

VOICE = {"m1": "zh-CN-YunyangNeural", "m2": "zh-CN-YunxiNeural", "m3": "zh-CN-YunjianNeural"}
CJK = re.compile(r"[一-鿿]")
NOSUB = set("一不儿")

def rd(c):
    s = pinyin_dict.get(ord(c))
    if not s:
        return set()
    return {to_tone3(p, neutral_tone_with_five=True, v_to_u=True) for p in s.split(",")}

def first_rd(c):
    s = pinyin_dict.get(ord(c))
    return to_tone3(s.split(",")[0], neutral_tone_with_five=True, v_to_u=True) if s else None

def match(r, t):
    if r[:-1] != t[:-1]:
        return False
    return r[-1] == t[-1] or "5" in (r[-1], t[-1])

FREQ = Counter(c for w in phrases_dict for c in w)
HOMO = {}
for cp, s in pinyin_dict.items():
    c = chr(cp)
    if not CJK.match(c) or c in NOSUB or FREQ[c] < 3:
        continue
    rs = rd(c)
    if len(rs) == 1:
        HOMO.setdefault(next(iter(rs)), []).append((0, -FREQ[c], c))
    else:
        f = first_rd(c)
        HOMO.setdefault(f, []).append((1, -FREQ[c], c))
for k in HOMO:
    HOMO[k].sort()

def homos(c, t, n=3):
    out = []
    for amb, _, h in HOMO.get(t, []):
        if h != c:
            out.append((h, amb == 0))
        if len(out) >= n:
            break
    return out

model = WhisperModel(os.environ.get("WHISPER", "small"), device="cpu", compute_type="int8")

def hear(path):
    segs, _ = model.transcribe(path, language="zh", beam_size=5, condition_on_previous_text=False,
                               initial_prompt="以下是普通话的词语。")
    txt = "".join(s.text for s in segs)
    return [c for c in CJK.findall(txt) if c != "儿"], txt.strip()

def judge(heard, tg):
    """(nghe đúng âm, chắc chắn: mọi chữ nghe được chỉ có một cách đọc)"""
    if len(heard) != len(tg):
        return False, False
    ok, sure = True, True
    for h, t in zip(heard, tg):
        rs = rd(h)
        if not any(match(r, t) for r in rs):
            return False, False
        if not all(match(r, t) for r in rs):
            sure = False
    return ok, sure

async def tts(text, voice, path, twice):
    for a in range(5):
        try:
            await edge_tts.Communicate(f"{text}，{text}。" if twice else f"{text}。", voice).save(path + ".raw.mp3")
            break
        except Exception:
            await asyncio.sleep(2 + 3 * a)
    else:
        return False
    try:
        x = T.load(path + ".raw.mp3")
        if twice:
            y = T.split(x, "second")
            if y is None or len(y) < T.SR * 0.15:
                return False
        else:
            y = trim(x)
            if y is None:
                return False
        T.save(y, path)
        return True
    except Exception:
        return False
    finally:
        try:
            os.remove(path + ".raw.mp3")
        except OSError:
            pass

def trim(x, pre=0.06, post=0.15):
    import numpy as np
    hop = int(T.SR * 0.01)
    n = len(x) // hop
    if n < 10:
        return None
    rms = np.sqrt(np.mean(x[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms / (rms.max() + 1e-12))
    v = np.where(db >= -38)[0]
    if len(v) < 5:
        return None
    s, e = max(0, v[0] - int(pre / 0.01)), min(n, v[-1] + 1 + int(post / 0.01))
    return x[s * hop: e * hop].copy()

def candidates(chars, tg, heard):
    """Danh sách (văn bản, đọc 2 lần, có thay chữ đồng âm)."""
    w = "".join(chars)
    out = []
    single = len(chars) == 1
    if single:
        c, t = chars[0], tg[0]
        hs = [] if t.endswith("5") else homos(c, t)
        for h, _ in hs:
            out.append((h, True, True))
        if not hs or len(rd(c)) == 1 or all(match(r, t) for r in rd(c)):
            out += [(c, True, None), (c, False, None)]
        for h, _ in hs[:2]:
            out.append((h, False, True))
        return out
    out += [(w, True, False), (w, False, False)]
    # thay chữ nhiều cách đọc (và chữ máy nghe sai) bằng chữ đồng âm
    bad = set(range(len(chars))) if len(heard) != len(chars) else {
        i for i, (h, t) in enumerate(zip(heard, tg)) if not any(match(r, t) for r in rd(h))}
    for i, c in enumerate(chars):
        if c not in NOSUB and len(rd(c)) > 1 and not all(match(r, tg[i]) for r in rd(c)):
            bad.add(i)
    bad = {i for i in bad if chars[i] not in NOSUB}
    if bad:
        for pick in range(2):
            cs = list(chars)
            okk = True
            for i in bad:
                hs = homos(chars[i], tg[i])
                if len(hs) <= pick:
                    okk = False
                    break
                cs[i] = hs[pick][0]
            if okk:
                s = "".join(cs)
                out += [(s, True, True), (s, False, True)]
    return out

async def main(v, outd):
    items = json.load(open(os.path.join(HERE, "voc_forced.json"), encoding="utf-8"))
    if os.environ.get("ONLY"):
        items = [o for o in items if o["h"] in os.environ["ONLY"].split(",")]
    src = os.path.join(ROOT, "audio", v)
    od = os.path.join(outd, v)
    tmpd = os.path.join(outd, "tmp_" + v)
    os.makedirs(od, exist_ok=True)
    os.makedirs(tmpd, exist_ok=True)
    rep, todo, seen = {}, [], set()
    for n, o in enumerate(items):
        k = o["k"]
        if k in seen:
            continue
        seen.add(k)
        pairs = [(c, p) for c, p in o["py"] if p != "R" and c != "儿"]
        chars, tg = [c for c, _ in pairs], [p for _, p in pairs]
        p = os.path.join(src, k + ".mp3")
        if not chars or not os.path.exists(p):
            continue
        heard, txt = hear(p)
        ok, sure = judge(heard, tg)
        good = (ok and sure) if len(chars) == 1 else ok
        rep[k] = {"h": o["h"], "py": tg, "old": txt, "ok_old": ok, "sure_old": sure}
        if good:
            rep[k]["final"] = "old"
        else:
            todo.append((k, chars, tg, heard))
        if n % 100 == 0:
            print(v, "nghe", n, "/", len(items), "cần làm lại", len(todo), flush=True)
    print(v, "cần làm lại", len(todo), flush=True)
    sem = asyncio.Semaphore(6)

    async def gen(k, i, text, twice):
        p = os.path.join(tmpd, f"{k}_{i}.mp3")
        async with sem:
            r = await tts(text, VOICE[v], p, twice)
        return p if r else None

    for j, (k, chars, tg, heard) in enumerate(todo):
        cands = candidates(chars, tg, heard)
        paths = await asyncio.gather(*(gen(k, i, t, tw) for i, (t, tw, _) in enumerate(cands)))
        chosen = None
        for (t, tw, sub), p in zip(cands, paths):
            if not p:
                continue
            hh, txt = hear(p)
            ok, sure = judge(hh, tg)
            # sub None: chữ gốc khi không có chữ đồng âm, chấp nhận nếu máy nghe ra chữ khác cùng âm
            if ok and (sure or sub or len(chars) > 1 or (sub is None and hh and match(first_rd(hh[0]) or '', tg[0]))):
                chosen = (t, tw, sub, txt, p)
                break
        if chosen:
            t, tw, sub, txt, p = chosen
            os.replace(p, os.path.join(od, k + ".mp3"))
            rep[k].update(final="new", text=t, twice=tw, sub=sub, heard=txt)
        else:
            rep[k]["final"] = "keep_old_unsure" if rep[k]["ok_old"] else "fail"
        for f in os.listdir(tmpd):
            if f.startswith(k + "_"):
                os.remove(os.path.join(tmpd, f))
        if j % 20 == 0:
            print(v, "làm lại", j, "/", len(todo), flush=True)
    os.rmdir(tmpd)
    json.dump(rep, open(os.path.join(outd, f"report_{v}.json"), "w"), ensure_ascii=False, indent=0)
    c = Counter(r["final"] for r in rep.values())
    print(v, dict(c), flush=True)
    for r in rep.values():
        if r["final"] != "old":
            print(" ", r["final"], r["h"], r["py"], "| cũ:", r["old"], "| mới:", r.get("text", ""), r.get("heard", ""), flush=True)

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2]))
