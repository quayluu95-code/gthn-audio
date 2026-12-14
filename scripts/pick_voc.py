"""Gộp kết quả máy nghe của các giọng (Từ vựng). Từ nào giọng đã chọn bị nghe sai mà giọng khác nghe đúng
thì ghi vào audio/<giọng>/alt_voc.json: {tên file: giọng thay}. Giọng nam thay bằng giọng nam;
giọng nữ thay bằng giọng nữ kia, rồi mới đến giọng nam.
Dùng: python scripts/pick_voc.py <thư mục chứa check_<giọng>.json>"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
d = sys.argv[1]
items = json.load(open(os.path.join(HERE, "voc_forced.json"), encoding="utf-8"))
res = {}
for v in ("m1", "m2", "m3", "f3", "f4"):
    p = os.path.join(d, "check_%s.json" % v)
    if os.path.exists(p):
        res[v] = json.load(open(p))
PREF = {"m1": ["m3", "m2"], "m2": ["m3", "m1"], "m3": ["m1", "m2"],
        "f3": ["f4", "m3", "m1", "m2"], "f4": ["f3", "m3", "m1", "m2"]}
for v in res:
    if v.startswith("m"):  # giọng nam: Từ vựng đã làm lại bằng cách đọc 2 lần (voc_twice.py), không đổi giọng
        continue
    alt = {}
    for o in items:
        k = o["k"]
        if k not in res[v] or res[v][k][0]:
            continue
        for a in PREF[v]:
            if a in res and res[a].get(k, [False])[0]:
                alt[k] = a
                break
    os.makedirs(os.path.join(ROOT, "audio", v), exist_ok=True)
    json.dump(alt, open(os.path.join(ROOT, "audio", v, "alt_voc.json"), "w"))
    bad = sum(1 for k in res[v] if not res[v][k][0])
    print(v, "nghe sai", bad, "từ, đổi giọng", len(alt), "từ", flush=True)
    for o in items:
        if o["k"] in alt:
            print("  ", v, "→", alt[o["k"]], o["h"], "| nghe:", res[v][o["k"]][1])
