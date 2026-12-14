"""Nghe thử bằng máy (Whisper) các từ trong phần Từ vựng, một giọng mỗi lần.
Dùng: python scripts/check_voc.py <giọng> <thư mục file mp3 của giọng đó> <file kết quả .json>
So pinyin máy nghe được với pinyin SGK (scripts/voc_forced.json)."""
import json, os, re, sys
from pypinyin import lazy_pinyin, Style
from faster_whisper import WhisperModel

HERE = os.path.dirname(os.path.abspath(__file__))
vk, d, outp = sys.argv[1], sys.argv[2], sys.argv[3]
items = json.load(open(os.path.join(HERE, "voc_forced.json"), encoding="utf-8"))
model = WhisperModel(os.environ.get("WHISPER", "small"), device="cpu", compute_type="int8")

def target(o):
    return [p for c, p in o["py"] if p != "R" and c != "儿"]

def hear(path):
    segs, _ = model.transcribe(path, language="zh", beam_size=5, condition_on_previous_text=False,
                               initial_prompt="以下是普通话的词语。")
    txt = "".join(s.text for s in segs)
    hz = "".join(re.findall(r"[一-鿿]", txt)).replace("儿", "")
    py = lazy_pinyin(hz, style=Style.TONE3, neutral_tone_with_five=True, tone_sandhi=True, v_to_u=True)
    return txt.strip(), py

def same(t, h):
    if len(t) != len(h):
        return False
    for a, b in zip(t, h):
        if a[:-1] != b[:-1]:
            return False
        if a[-1] != b[-1] and "5" not in (a[-1], b[-1]):
            return False
    return True

res = {}
for i, o in enumerate(items):
    p = os.path.join(d, o["k"] + ".mp3")
    if not os.path.exists(p):
        continue
    txt, py = hear(p)
    res[o["k"]] = [same(target(o), py), txt]
    if i % 100 == 0:
        print(vk, i, "/", len(items), flush=True)
ok = sum(1 for v in res.values() if v[0])
print(f"{vk}: máy nghe đúng {ok}/{len(res)}", flush=True)
for o in items:
    if o["h"] == "警察":
        print("警察", vk, res.get(o["k"]), flush=True)
json.dump(res, open(outp, "w"), ensure_ascii=False)
