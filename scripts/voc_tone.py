"""Đo thanh điệu (đường cao độ) của các cách đọc chữ đơn.
calib: in đặc trưng cao độ của từng cách đọc cho vài chữ, để chọn cách giữ đúng thanh.
Dùng: WHISPER=tiny python scripts/voc_tone.py calib <m1,m2,m3> <chữ,chữ...>"""
import asyncio, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("WHISPER", "tiny")
import voc_fix as V
import twice_split as T
import tone as TN
import edge_tts

KINDS = {"plain": ("{x}。", None), "comma": ("{x}，", None), "first": ("{x}，{x}。", "first"),
         "second": ("{x}，{x}。", "second"), "q": ("{x}？", None), "dun": ("{x}、", None)}

async def synth(text, kind, voice, path):
    f, keep = KINDS[kind]
    for a in range(5):
        try:
            await edge_tts.Communicate(f.format(x=text), voice).save(path + ".raw.mp3")
            break
        except Exception:
            await asyncio.sleep(2 + 3 * a)
    else:
        return None
    x = T.load(path + ".raw.mp3")
    os.remove(path + ".raw.mp3")
    y = T.split(x, keep) if keep else V.trim(x)
    if y is not None:
        T.save(y, path)
    return y

def target(c):
    items = json.load(open(os.path.join(HERE, "voc_forced.json"), encoding="utf-8"))
    for o in items:
        if o["h"] == c:
            return o["py"][0][1], o["k"]
    return V.first_rd(c), None

def fmt(ft):
    if ft is None:
        return "None"
    return "p%d s%+.1f e%+.1f min%+.1f@%.2f r%.1f" % (TN.predict(ft), ft["start"], ft["end"], ft["min"], ft["minpos"], ft["range"])

async def calib(voices, chars, outd):
    os.makedirs(outd, exist_ok=True)
    tally = {}
    for v in voices:
        for c in chars:
            t, k = target(c)
            tn = int(t[-1])
            if k:
                p = os.path.join(V.ROOT, "audio", v, k + ".mp3")
                if os.path.exists(p):
                    ft = TN.features(T.load(p))
                    print(v, c, t, "OLD", "-", TN.ok(ft, tn), "%.1f" % TN.score(ft, tn), fmt(ft), flush=True)
            texts = [c] + [h for h, _ in V.homos(c, t, 2)]
            for x in texts:
                for kind in KINDS:
                    p = os.path.join(outd, f"{v}_{c}_{x}_{kind}.mp3")
                    y = await synth(x, kind, V.VOICE[v], p)
                    ft = TN.features(y) if y is not None else None
                    okk = TN.ok(ft, tn)
                    tally.setdefault((v, kind), [0, 0])
                    tally[(v, kind)][0] += okk
                    tally[(v, kind)][1] += 1
                    print(v, c, t, kind, x, okk, "%.1f" % TN.score(ft, tn), fmt(ft), flush=True)
    print("== đúng thanh theo cách đọc ==")
    for (v, kind), (a, n) in sorted(tally.items()):
        print(v, kind, f"{a}/{n}")

if __name__ == "__main__":
    if sys.argv[1] == "calib":
        asyncio.run(calib(sys.argv[2].split(","), sys.argv[3].split(","), sys.argv[4] if len(sys.argv) > 4 else "tone_out"))
