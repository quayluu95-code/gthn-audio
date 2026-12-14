"""Nghe thử bằng máy (Whisper) các câu Ngữ âm: so pinyin máy nghe được với pinyin SGK.
Dùng: python scripts/check_ngu.py <thư mục bản mới>
So giọng Nam 3 (m3), bản cũ và bản mới của f3, f4. Câu nào bản mới vẫn sai mà Nam 3 đúng
thì ghi vào audio/<giọng>/fallback.json để trang phát Nam 3 thay."""
import json, os, re, sys
from pypinyin import lazy_pinyin, Style
from faster_whisper import WhisperModel

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NEW = sys.argv[1]
items = json.load(open(os.path.join(HERE, "ngu_forced.json"), encoding="utf-8"))
model = WhisperModel(os.environ.get("WHISPER", "small"), device="cpu", compute_type="int8")

def target(o):
    out = []
    for c, p in o["py"]:
        if p == "R" or c == "儿":
            continue
        out.append(p)
    return out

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

srcs = {"m3": os.path.join(ROOT, "audio", "m3"),
        "f3_cu": os.path.join(ROOT, "audio", "f3"), "f4_cu": os.path.join(ROOT, "audio", "f4"),
        "f3_moi": os.path.join(NEW, "f3"), "f4_moi": os.path.join(NEW, "f4")}
res = {s: {} for s in srcs}
for o in items:
    t = target(o)
    for s, d in srcs.items():
        p = os.path.join(d, o["k"] + ".mp3")
        if not os.path.exists(p):
            continue
        txt, py = hear(p)
        res[s][o["k"]] = [same(t, py), txt]
for s in srcs:
    ok = sum(1 for v in res[s].values() if v[0])
    print(f"{s}: máy nghe đúng {ok}/{len(res[s])}", flush=True)
for v in ("f3", "f4"):
    fb = [o["k"] for o in items
          if o["k"] in res[v + "_moi"] and not res[v + "_moi"][o["k"]][0] and res["m3"].get(o["k"], [False])[0]]
    os.makedirs(os.path.join(ROOT, "audio", v), exist_ok=True)
    json.dump(fb, open(os.path.join(ROOT, "audio", v, "fallback.json"), "w"))
    print(v, "chuyển sang Nam 3:", len(fb), "câu", flush=True)
    for o in items:
        if o["k"] in fb:
            print("  ", v, o["h"], "|", " ".join(target(o)), "| nghe:", res[v + "_moi"][o["k"]][1])
json.dump(res, open(os.path.join(NEW, "check.json"), "w"), ensure_ascii=False)
