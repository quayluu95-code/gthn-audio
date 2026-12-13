"""Tạo file MP3 cho mọi câu trong texts.json bằng 4 giọng cố định (Microsoft Edge neural).
Chỉ tạo file còn thiếu, nên chạy lại bao nhiêu lần cũng được."""
import asyncio, json, os, subprocess, sys, shutil
import edge_tts

VOICES = {
    "f1": ("zh-CN-XiaoxiaoNeural", "Nữ 1 · Hiểu Hiểu – chuẩn, ấm, rõ"),
    "f2": ("zh-CN-XiaoyiNeural",   "Nữ 2 · Hiểu Y – trẻ, nhẹ nhàng"),
    "m1": ("zh-CN-YunyangNeural",  "Nam 1 · Vân Dương – giọng phát thanh viên chuẩn"),
    "m2": ("zh-CN-YunxiNeural",    "Nam 2 · Vân Hi – trẻ, tự nhiên"),
    "m3": ("zh-CN-YunjianNeural",  "Nam 3 · Vân Kiện – trầm, chững chạc, rõ"),
}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUDIO = os.path.join(ROOT, "audio")
CONC = int(os.environ.get("TTS_CONCURRENCY", "6"))

def fnv(bs, h=2166136261):
    for x in bs:
        h ^= x
        h = (h * 16777619) & 0xFFFFFFFF
    return h

def key(t):
    b = t.encode("utf-8")
    return "%08x%08x" % (fnv(b), fnv(b[::-1]))

async def one(sem, text, voice, path):
    async with sem:
        for attempt in range(4):
            try:
                tmp = path + ".tmp.mp3"
                await edge_tts.Communicate(text, voice).save(tmp)
                if shutil.which("ffmpeg"):
                    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", tmp, "-ac", "1", "-b:a", "40k", path], check=True)
                    os.remove(tmp)
                else:
                    os.replace(tmp, path)
                return True
            except Exception as e:
                await asyncio.sleep(2 + attempt * 3)
        print("FAILED:", voice, text, file=sys.stderr)
        return False

async def main(only=None):
    texts = json.load(open(os.path.join(ROOT, "texts.json"), encoding="utf-8"))
    texts = [t.replace("＊", "").replace("*", "").strip() for t in texts]
    sem = asyncio.Semaphore(CONC)
    for vk, (vname, _) in VOICES.items():
        if only and vk not in only:
            continue
        d = os.path.join(AUDIO, vk)
        os.makedirs(d, exist_ok=True)
        jobs = []
        for t in texts:
            p = os.path.join(d, key(t) + ".mp3")
            if not os.path.exists(p):
                jobs.append(one(sem, t, vname, p))
        print(vk, vname, "cần tạo:", len(jobs), flush=True)
        await asyncio.gather(*jobs)
    write_manifest(texts)

def write_manifest(texts):
    keys = [key(t) for t in texts]
    have = {vk: set(os.path.splitext(f)[0] for f in os.listdir(os.path.join(AUDIO, vk)) if f.endswith(".mp3"))
            for vk in VOICES if os.path.isdir(os.path.join(AUDIO, vk))}
    man = {
        "voices": {vk: {"id": VOICES[vk][0], "name": VOICES[vk][1]} for vk in have},
        "items": sorted(k for k in set(keys) if all(k in have[v] for v in have)),
    }
    json.dump(man, open(os.path.join(AUDIO, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("manifest:", len(man["items"]), "câu,", len(have), "giọng")

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or None))
