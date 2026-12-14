"""Từ vựng giọng nam: Edge đọc mỗi từ 2 lần ("X，X。") rồi lấy lần sau (thầy chọn cách số 4 trên trang nghe thử).
叔叔 lấy lần đầu. Ghi vào <out>/<giọng>/<key>.mp3. Từ nào không cắt được thì bỏ qua, giữ file cũ."""
import asyncio, json, os, sys
import edge_tts
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import twice_split as T

VOICE = {"m1": "zh-CN-YunyangNeural", "m2": "zh-CN-YunxiNeural", "m3": "zh-CN-YunjianNeural"}
PUNCT = "，。！？、；：,.!?…"

async def one(sem, v, o, d, fails):
    c = o["c"].strip().rstrip(PUNCT)
    tmp = os.path.join(d, o["k"] + ".tmp.mp3")
    async with sem:
        for t in range(5):
            try:
                await edge_tts.Communicate(f"{c}，{c}。", VOICE[v]).save(tmp)
                break
            except Exception:
                await asyncio.sleep(2 + 3 * t)
        else:
            fails.append((o["c"], "tts"))
            return
    try:
        y = T.split(T.load(tmp), o.get("keep", "second"))
        if y is None or len(y) < T.SR * 0.15:
            fails.append((o["c"], "cut"))
            return
        T.save(y, os.path.join(d, o["k"] + ".mp3"))
    finally:
        os.remove(tmp)

async def main(v, out):
    words = json.load(open(os.path.join(HERE, "voc_twice.json"), encoding="utf-8"))
    d = os.path.join(out, v)
    os.makedirs(d, exist_ok=True)
    sem = asyncio.Semaphore(6)
    fails = []
    await asyncio.gather(*(one(sem, v, o, d, fails) for o in words))
    print(v, "xong", len(words) - len(fails), "/", len(words), "| lỗi:", fails[:40], flush=True)

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2]))
