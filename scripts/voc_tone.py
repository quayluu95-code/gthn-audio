"""Chọn cách đọc chữ đơn giữ đúng thanh điệu.
ref: đọc ~70 chữ mẫu (chỉ 1 cách đọc, biết thanh) theo từng cách, in độ tách thanh của mỗi cách,
     rồi chấm vài chữ cần xem.
Dùng: WHISPER=tiny python scripts/voc_tone.py ref <giọng> <chữ,chữ...> <thư mục ra>"""
import asyncio, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("WHISPER", "tiny")
import voc_fix as V
import twice_split as T
import tone as TN
import edge_tts

KINDS = {"plain": ("{x}。", None), "comma": ("{x}，", None), "first": ("{x}，{x}。", "first"),
         "second": ("{x}，{x}。", "second"), "dun": ("{x}、", None)}
REF = {1: "他天书飞家多高开吃春山工心星风东", 2: "来人茶年门文读学白头平晴云鱼红钱",
       3: "我狗小雨买走写老早米手草马水口女", 4: "是去四电树爱坐饭路菜卖气地面菜"}

async def synth(text, kind, voice, path):
    f, keep = KINDS[kind]
    for a in range(6):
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
    if y is not None and path.endswith(".mp3"):
        T.save(y, path)
    return y

def refs_list():
    out = []
    for t, s in REF.items():
        for c in s:
            if V.CJK.match(c) and len(V.rd(c)) == 1 and int(next(iter(V.rd(c)))[-1]) == t:
                out.append((c, t))
    return out

async def build_refs(v, kind, d):
    res = []
    for c, t in refs_list():
        y = await synth(c, kind, V.VOICE[v], os.path.join(d, f"ref_{v}_{kind}_{c}.wav"))
        res.append((t, TN.feat(y) if y is not None else None, c))
    return res

def target(c):
    items = json.load(open(os.path.join(HERE, "voc_forced.json"), encoding="utf-8"))
    for o in items:
        if o["h"] == c:
            return o["py"][0][1], o["k"]
    return V.first_rd(c), None

async def ref(v, chars, outd):
    os.makedirs(outd, exist_ok=True)
    models, dump = {}, {}
    for kind in KINDS:
        r = await build_refs(v, kind, outd)
        dump[kind] = [[t, None if f is None else [round(float(a), 3) for a in f], c] for t, f, c in r]
        ok, n = TN.loo_acc([(t, f) for t, f, _ in r])
        wrong = [c + str(t) + ">" + str(TN.Model([(tt, ff) for tt, ff, cc in r if cc != c]).predict(f))
                 for t, f, c in r if f is not None and TN.Model([(tt, ff) for tt, ff, cc in r if cc != c]).predict(f) != t]
        print(v, "REF", kind, f"{ok}/{n}", " ".join(wrong), flush=True)
        models[kind] = TN.Model([(t, f) for t, f, _ in r])
    json.dump(dump, open(os.path.join(outd, f"refs_{v}.json"), "w"), ensure_ascii=False)
    for c in chars:
        t, k = target(c)
        tn = int(t[-1])
        texts = [c] + [h for h, _ in V.homos(c, t, 2)]
        if k:
            p = os.path.join(V.ROOT, "audio", v, k + ".mp3")
            if os.path.exists(p):
                f = TN.feat(T.load(p))
                print(v, c, t, "OLD", "-", " ".join(f"{kk}:{models[kk].predict(f)}/{models[kk].margin(f, tn):+.1f}" for kk in KINDS), flush=True)
        for x in texts:
            for kind in KINDS:
                y = await synth(x, kind, V.VOICE[v], os.path.join(outd, f"{v}_{c}_{x}_{kind}.mp3"))
                f = TN.feat(y) if y is not None else None
                m = models[kind]
                print(v, c, t, kind, x, f"p{m.predict(f) if f is not None else 0}", f"{m.margin(f, tn):+.1f}", flush=True)

if __name__ == "__main__":
    if sys.argv[1] == "ref":
        asyncio.run(ref(sys.argv[2], [c for c in sys.argv[3].split(",") if c], sys.argv[4]))
