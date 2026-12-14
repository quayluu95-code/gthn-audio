"""Tạo file MP3 cho mọi câu trong texts.json bằng các giọng cố định.
Giọng nam: Microsoft Edge (miễn phí). Giọng nữ f3, f4: Kokoro (mã nguồn mở), tạo bằng scripts/gen_kokoro.py.
Chỉ tạo file còn thiếu, nên chạy lại bao nhiêu lần cũng được."""
import asyncio, json, os, subprocess, sys, shutil, time, tempfile

VOICES = {
    "m1": ("zh-CN-YunyangNeural",  "Nam 1 · Vân Dương – giọng phát thanh viên chuẩn"),
    "m2": ("zh-CN-YunxiNeural",    "Nam 2 · Vân Hi – trẻ, tự nhiên"),
    "m3": ("zh-CN-YunjianNeural",  "Nam 3 · Vân Kiện – trầm, chững chạc, rõ"),
    "f3": ("kokoro:zf_005",        "Nữ 5 – Kokoro zf_005"),
    "f4": ("kokoro:zf_017",        "Nữ 17 – Kokoro zf_017"),
}
AZURE = set()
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
    import edge_tts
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
        if VOICES[vk][0].startswith("kokoro:"):
            continue
        d = os.path.join(AUDIO, vk)
        os.makedirs(d, exist_ok=True)
        todo = []
        for t in dict.fromkeys(texts):
            p = os.path.join(d, key(t) + ".mp3")
            if t and not os.path.exists(p):
                todo.append((t, p))
        print(vk, vname, "cần tạo:", len(todo), flush=True)
        if vk in AZURE:
            gen_azure(todo, vname)
        else:
            await asyncio.gather(*[one(sem, t, vname, p) for t, p in todo])
    write_manifest(texts)

def _esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def gen_azure(todo, vname, budget=700, max_items=30):
    """Gói nhiều câu vào một lần gọi Azure (gói miễn phí chỉ cho ~20 lần/phút),
    đánh dấu đầu mỗi câu bằng bookmark rồi cắt file ra từng câu."""
    key_, region = os.environ.get("AZURE_SPEECH_KEY"), os.environ.get("AZURE_SPEECH_REGION")
    if not key_ or not region:
        print("Bỏ qua", vname, "vì chưa có AZURE_SPEECH_KEY / AZURE_SPEECH_REGION", flush=True)
        return
    import azure.cognitiveservices.speech as sdk
    cfg = sdk.SpeechConfig(subscription=key_, region=region)
    cfg.set_speech_synthesis_output_format(sdk.SpeechSynthesisOutputFormat.Riff24Khz16BitMonoPcm)
    batches, cur, n = [], [], 0
    for item in todo:
        if cur and (n + len(item[0]) > budget or len(cur) >= max_items):
            batches.append(cur); cur, n = [], 0
        cur.append(item); n += len(item[0])
    if cur:
        batches.append(cur)
    done = 0
    for bi, batch in enumerate(batches):
        body = "".join('<bookmark mark="b%d"/>%s<break time="700ms"/>' % (i, _esc(t)) for i, (t, _) in enumerate(batch))
        ssml = ('<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="zh-CN">'
                '<voice name="%s">%s<bookmark mark="end"/></voice></speak>' % (vname, body))
        for attempt in range(5):
            marks = {}
            synth = sdk.SpeechSynthesizer(speech_config=cfg, audio_config=None)
            synth.bookmark_reached.connect(lambda e, m=marks: m.__setitem__(e.text, e.audio_offset / 1e7))
            r = synth.speak_ssml_async(ssml).get()
            if r.reason == sdk.ResultReason.SynthesizingAudioCompleted and "end" in marks:
                break
            try:
                msg = str(r.cancellation_details.error_details)
            except Exception:
                msg = str(r.reason)
            print("Azure lỗi, thử lại:", msg[:200], flush=True)
            time.sleep(65 if "429" in msg or "Too many" in msg else 10)
        else:
            print("FAILED batch", bi, file=sys.stderr)
            continue
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(r.audio_data); wav = f.name
        for i, (t, p) in enumerate(batch):
            a = marks.get("b%d" % i)
            b = marks.get("b%d" % (i + 1), marks["end"])
            if a is None:
                continue
            b = max(a + 0.2, b - 0.35)
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", "%.3f" % a, "-to", "%.3f" % b,
                            "-i", wav, "-ac", "1", "-b:a", "40k", p], check=True)
            done += 1
        os.remove(wav)
        if bi % 20 == 0:
            print(vname, "đã tạo", done, "/", len(todo), flush=True)
        time.sleep(3.2)
    print(vname, "xong", done, "/", len(todo), flush=True)

def write_manifest(texts):
    keys = [key(t) for t in texts]
    have = {vk: set(os.path.splitext(f)[0] for f in os.listdir(os.path.join(AUDIO, vk)) if f.endswith(".mp3"))
            for vk in VOICES if os.path.isdir(os.path.join(AUDIO, vk))}
    ks = set(keys)
    full = {v: h for v, h in have.items() if len(ks & h) >= 0.9 * len(ks)}  # giọng thiếu câu mới: câu đó ghi vào "miss"
    if not full:  # chưa giọng nào đủ: dùng các giọng nam để không mất câu nào đang có
        full = {v: h for v, h in have.items() if v in ("m1", "m2", "m3")}
    # Câu chuẩn lấy theo các giọng nam; giọng nữ thiếu câu nào thì ghi vào "miss" để trang dùng giọng nam thay.
    base = {v: h for v, h in full.items() if v.startswith("m")} or full
    items = sorted(k for k in ks if all(k in base[v] for v in base))
    voices = {}
    for vk in full:
        voices[vk] = {"id": VOICES[vk][0], "name": VOICES[vk][1]}
        miss = [k for k in items if k not in full[vk]]
        fb = os.path.join(AUDIO, vk, "fallback.json")  # câu máy nghe thấy đọc sai: phát giọng Nam 3 thay
        if os.path.exists(fb):
            bad = set(json.load(open(fb))) & set(items)
            miss = sorted(set(miss) | bad)
        if miss:
            voices[vk]["miss"] = miss
        av = os.path.join(AUDIO, vk, "alt_voc.json")  # từ vựng máy nghe thấy đọc sai: phát giọng khác nghe đúng
        if os.path.exists(av):
            alt = {k: a for k, a in json.load(open(av)).items() if k in set(items) and a in full and k in full[a]}
            if alt:
                voices[vk]["alt"] = alt
    man = {"voices": voices, "items": items}
    json.dump(man, open(os.path.join(AUDIO, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("manifest:", len(man["items"]), "câu,", len(have), "giọng")

if __name__ == "__main__":
    if sys.argv[1:] == ["--manifest"]:
        ts = json.load(open(os.path.join(ROOT, "texts.json"), encoding="utf-8"))
        write_manifest([t.replace("＊", "").replace("*", "").strip() for t in ts])
    else:
        asyncio.run(main(sys.argv[1:] or None))
