"""Từ vựng giọng nam: keep "mid" = đọc 3 lần lấy lần giữa (thầy chọn cách D cho từ 2 chữ trở lên, 15/12).
 Edge đọc mỗi từ 2 lần ("X，X。") rồi lấy lần sau (thầy chọn cách số 4 trên trang nghe thử).
叔叔 lấy lần đầu. Mục có "say" thì đọc chữ đồng âm đó thay (vd 落 là → 辣). Ghi vào <out>/<giọng>/<key>.mp3. Từ nào không cắt được thì bỏ qua, giữ file cũ."""
import asyncio, json, os, sys
import edge_tts
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import twice_split as T

VOICE = {"m1": "zh-CN-YunyangNeural", "m2": "zh-CN-YunxiNeural", "m3": "zh-CN-YunjianNeural"}
PUNCT = "，。！？、；：,.!?…"

async def one(sem, v, o, d, fails):
    c = o.get("say", o["c"]).strip().rstrip(PUNCT)
    tmp = os.path.join(d, o["k"] + ".tmp.mp3")
    async with sem:
        for t in range(5):
            try:
                await edge_tts.Communicate(f"{c}，{c}，{c}。" if o.get("keep") == "mid" else f"{c}，{c}。", VOICE[v]).save(tmp)
                break
            except Exception:
                await asyncio.sleep(2 + 3 * t)
        else:
            fails.append((o["c"], "tts"))
            return
    try:
        y = T.split3(T.load(tmp)) if o.get("keep") == "mid" else T.split(T.load(tmp), o.get("keep", "second"))
        if y is None or len(y) < T.SR * 0.15:
            fails.append((o["c"], "cut"))
            return
        T.save(y, os.path.join(d, o["k"] + ".mp3"))
    finally:
        os.remove(tmp)

async def main(v, out, only=""):
    words = json.load(open(os.path.join(HERE, "voc_twice.json"), encoding="utf-8"))
    if only:
        ks = set(only.split(","))
        words = [o for o in words if o["k"] in ks]
    words = [o for o in words if v not in o.get("lock", [])]  # thầy đã chọn bản riêng, không đọc lại
    d = os.path.join(out, v)
    os.makedirs(d, exist_ok=True)
    sem = asyncio.Semaphore(6)
    fails = []
    await asyncio.gather(*(one(sem, v, o, d, fails) for o in words))
    print(v, "xong", len(words) - len(fails), "/", len(words), "| lỗi:", fails[:40], flush=True)

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else ""))
