"""Bắt Kokoro (misaki) đọc đúng pinyin SGK cho từng chữ Hán.
Dùng: force_zh.set_queue([[chữ, 'hui4'], ...]) trước khi tổng hợp; 'R' = âm cuốn lưỡi (儿)."""
import re
from misaki import zh_frontend
from pypinyin.contrib.tone_convert import to_initials, to_finals_tone3

CJK = re.compile(r'[一-鿿]')
Q = []
ACTIVE = [False]

class Mismatch(Exception):
    pass

def set_queue(items):
    Q[:] = [list(x) for x in items]
    ACTIVE[0] = True

def remaining():
    return len(Q)

_orig_gif = zh_frontend.ZHFrontend._get_initials_finals
_orig_psg = zh_frontend.psg

class _Psg:
    @staticmethod
    def lcut(text):
        out = []
        for w, p in _orig_psg.lcut(text):
            if ACTIVE[0] and '儿' in w[:-1]:
                parts = re.findall(r'[^儿]*儿|[^儿]+', w)
                out.extend((x, p) for x in parts if x)
            else:
                out.append((w, p))
        return out
zh_frontend.psg = _Psg

def _gif(self, word):
    if not ACTIVE[0]:
        return _orig_gif(self, word)
    initials, finals = [], []
    for i, c in enumerate(word):
        if not CJK.match(c):
            a, b = _orig_gif(self, c)
            initials += a; finals += b
            continue
        if not Q or Q[0][0] != c:
            raise Mismatch(f'{c!r} != {Q[0] if Q else None}')
        p = Q.pop(0)[1]
        if p == 'R':
            initials.append(''); finals.append('er5')
            if i == len(word) - 1:
                self.must_erhua.add(word)
                self.not_erhua.discard(word[-2:])
            continue
        ini = to_initials(p, strict=True)
        v = to_finals_tone3(p, strict=True, neutral_tone_with_five=True)
        if c == '儿' and i == len(word) - 1:
            self.not_erhua.add(word[-2:]); self.not_erhua.add(word)
            self.must_erhua.discard(word)
        if re.match(r'i\d', v):
            if ini in ('z', 'c', 's'):
                v = v.replace('i', 'ii', 1)
            elif ini in ('zh', 'ch', 'sh', 'r'):
                v = v.replace('i', 'iii', 1)
        initials.append(ini); finals.append(v)
    return initials, finals
zh_frontend.ZHFrontend._get_initials_finals = _gif
