"""Thử nhiều cách đọc cho vài từ, máy nghe từng cách, lưu hết để so.
Dùng: ONLY=塞,了 WHISPER=medium python scripts/voc_sample.py <giọng> <thư mục ra>"""
import asyncio, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import voc_fix as V
import twice_split as T
import edge_tts

KINDS = [("plain", "{x}。", None), ("comma", "{x}，", None), ("first", "{x}，{x}。", "first"),
         ("second", "{x}，{x}。", "second"), ("q", "{x}？", None)]

async def make(text, kind, voice, path):
    fmt = dict((k, (f, keep)) for k, f, keep in KINDS)[kind]
    t = fmt[0].format(x=text)
    for a in range(5):
        try:
            await edge_tts.Communicate(t, voice).save(path + ".raw.mp3")
            break
        except Exception:
            await asyncio.sleep(2 + 3 * a)
    else:
        return False
    x = T.load(path + ".raw.mp3")
    os.remove(path + ".raw.mp3")
    y = T.split(x, fmt[1]) if fmt[1] else V.trim(x)
    if y is None:
        return False
    T.save(y, path)
    return True

async def main(v, outd):
    items = json.load(open(os.path.join(HERE, "voc_forced.json"), encoding="utf-8"))
    only = os.environ["ONLY"].split(",")
    d = os.path.join(outd, "samples_" + v)
    os.makedirs(d, exist_ok=True)
    res = []
    seen = set()
    for o in items:
        if o["h"] not in only or o["h"] in seen:
            continue
        seen.add(o["h"])
        pairs = [(c, p) for c, p in o["py"] if p != "R" and c != "儿"]
        chars, tg = [c for c, _ in pairs], [p for _, p in pairs]
        texts = [o["h"]]
        if len(chars) == 1:
            texts += [h for h, _ in V.homos(chars[0], tg[0], 2)]
        old = os.path.join(V.ROOT, "audio", v, o["k"] + ".mp3")
        hh, txt = V.hear(old)
        res.append([o["h"], tg, "old", "", txt, V.judge(hh, tg)])
        for t in texts:
            for kind, _, _ in KINDS:
                p = os.path.join(d, f"{o['h']}_{t}_{kind}.mp3")
                if not await make(t, kind, V.VOICE[v], p):
                    res.append([o["h"], tg, kind, t, "(lỗi)", None])
                    continue
                hh, txt = V.hear(p)
                res.append([o["h"], tg, kind, t, txt, V.judge(hh, tg)])
    for r in res:
        print(v, *r, flush=True)
    json.dump(res, open(os.path.join(outd, f"samples_{v}.json"), "w"), ensure_ascii=False)

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2]))
