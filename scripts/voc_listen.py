"""Tạo trang nghe thử: vài chữ đơn đọc theo 4 cách, để thầy chọn cách đúng thanh nhất.
Dùng: python scripts/voc_listen.py <giọng> <chữ,chữ...>
Ra: listen/<giọng>/*.mp3 và listen/index.html"""
import asyncio, html, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("WHISPER", "tiny")
import voc_fix as V
import twice_split as T
import edge_tts
from pypinyin.contrib.tone_convert import to_tone

ALL_STYLES = [("a", "Đọc 1 lần", "{x}。", None), ("b", "Đọc 2 lần, lấy lần 1", "{x}，{x}。", "first"),
          ("c", "Đọc 2 lần, lấy lần 2", "{x}，{x}。", "second"), ("d", "Đọc kiểu liệt kê", "{x}，", None)]
STYLES = [s for s in ALL_STYLES if s[0] in os.environ.get("STYLES", "abcd")]

async def synth(text, f, keep, voice, path):
    for a in range(6):
        try:
            await edge_tts.Communicate(f.format(x=text), voice).save(path + ".raw.mp3")
            break
        except Exception:
            await asyncio.sleep(2 + 3 * a)
    else:
        return False
    x = T.load(path + ".raw.mp3")
    os.remove(path + ".raw.mp3")
    y = T.split(x, keep) if keep else V.trim(x)
    if y is None:
        return False
    T.save(y, path)
    return True

async def main(v, chars):
    items = json.load(open(os.path.join(HERE, "voc_forced.json"), encoding="utf-8"))
    by = {}
    for o in items:
        by.setdefault(o["h"], o)
    d = os.path.join(V.ROOT, "listen", v)
    os.makedirs(d, exist_ok=True)
    rows = []
    for i, c in enumerate(chars):
        o = by.get(c)
        t = o["py"][0][1] if o else V.first_rd(c)
        text = c
        if len(V.rd(c)) > 1 and not t.endswith("5"):
            hs = V.homos(c, t, 5)
            hs = [h for h, unamb in hs if unamb] + [h for h, unamb in hs if not unamb and V.first_rd(h) == t]
            if hs:
                text = hs[0]
        cells = []
        for s, name, f, keep in STYLES:
            fn = f"{s}{i:02d}.mp3"
            ok = await synth(text, f, keep, V.VOICE[v], os.path.join(d, fn))
            cells.append(f"{v}/{fn}" if ok else None)
        cur = f"../audio/{v}/{o['k']}.mp3" if o and os.path.exists(os.path.join(V.ROOT, "audio", v, o["k"] + ".mp3")) else None
        rows.append((c, to_tone(t) if not t.endswith("5") else t[:-1], text, cur, cells))
        print(v, c, t, text, cells, flush=True)
    th = "".join(f"<th>{chr(65 + j)}<small>{html.escape(n)}</small></th>" for j, (_, n, _, _) in enumerate(STYLES))
    body = ""
    for c, py, text, cur, cells in rows:
        tds = "".join(f'<td><button data-s="{u}">▶</button></td>' if u else "<td>–</td>" for u in cells)
        curb = f'<button class="cur" data-s="{cur}">▶</button>' if cur else "–"
        note = f'<small>đọc bằng {html.escape(text)}</small>' if text != c else ""
        body += f'<tr><td class="h">{html.escape(c)}<br><span>{html.escape(py)}</span>{note}</td><td>{curb}</td>{tds}</tr>'
    page = f"""<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Nghe thử cách đọc chữ đơn</title><style>
body{{font-family:system-ui,sans-serif;margin:0;padding:16px;background:#fafaf7;color:#222}}
h1{{font-size:20px;margin:0 0 6px}}p{{margin:0 0 14px;color:#555;font-size:15px;line-height:1.45}}
table{{border-collapse:collapse;width:100%;max-width:720px;background:#fff}}
th,td{{border:1px solid #e3e1da;padding:8px 6px;text-align:center}}
th{{font-size:15px;background:#f2f0ea}}th small{{display:block;font-weight:400;font-size:11px;color:#666;margin-top:2px}}
td.h{{font-size:26px;line-height:1.2}}td.h span{{font-size:14px;color:#b4232a}}td.h small{{display:block;font-size:11px;color:#888}}
button{{font-size:18px;width:44px;height:40px;border-radius:10px;border:1px solid #ccc;background:#fff}}
button.cur{{background:#f2f0ea}}button.on{{background:#fde7c3;border-color:#e0a84b}}
</style></head><body><h1>Nghe thử cách đọc chữ đơn (giọng {html.escape(v.upper())})</h1>
<p>Mỗi hàng là một chữ. Cột "Đang dùng" là file trên trang ôn tập hiện nay.
{os.environ.get("NOTE") or ("Thầy nghe rồi nhắn lại cách nào đọc đúng thanh nhất, em sẽ làm lại toàn bộ chữ đơn theo cách đó.")}</p>
<table><tr><th>Chữ</th><th>Đang dùng</th>{th}</tr>{body}</table>
<script>let a=new Audio(),b=null;document.addEventListener('click',e=>{{const t=e.target.closest('button[data-s]');if(!t)return;
if(b)b.classList.remove('on');b=t;t.classList.add('on');a.pause();a=new Audio(t.dataset.s+'?v='+Date.now());a.onended=()=>t.classList.remove('on');a.play();}});</script>
</body></html>"""
    open(os.path.join(V.ROOT, "listen", "index.html"), "w", encoding="utf-8").write(page)

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], [c for c in sys.argv[2].split(",") if c]))
