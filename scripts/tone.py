"""Đường cao độ (Praat) của một âm tiết, rút 5 điểm (nửa cung, so với giọng nền),
và xếp thanh bằng tâm mẫu học từ chính giọng đó (chữ chỉ có 1 cách đọc, biết thanh)."""
import numpy as np
import parselmouth

SR = 24000

def contour(x, sr=SR):
    s = parselmouth.Sound(np.asarray(x, dtype=np.float64), sampling_frequency=sr)
    p = s.to_pitch_ac(time_step=0.01, pitch_floor=60, pitch_ceiling=400, voicing_threshold=0.5)
    f = p.selected_array["frequency"]
    v = np.where(f > 0)[0]
    if len(v) < 5:
        return None
    runs, s0 = [], v[0]
    for a, b in zip(v, v[1:]):
        if b != a + 1:
            runs.append((s0, a)); s0 = b
    runs.append((s0, v[-1]))
    a, b = max(runs, key=lambda r: r[1] - r[0])
    if b - a < 4:
        return None
    st = 12 * np.log2(f[a:b + 1])
    med = np.median(st)
    st = np.where(st - med > 7, st - 12, st)
    st = np.where(med - st > 7, st + 12, st)
    return st

def feat(x, sr=SR):
    st = contour(x, sr)
    if st is None:
        return None
    n = len(st)
    st = st[int(n * 0.1): max(int(n * 0.9), int(n * 0.1) + 5)]
    n = len(st)
    pts = [np.mean(st[int(n * i / 5): max(int(n * i / 5) + 1, int(n * (i + 1) / 5))]) for i in range(5)]
    return np.array(pts + [n / 10.0])  # 5 điểm cao độ tuyệt đối (nửa cung) + độ dài

class Model:
    def __init__(self, refs):
        """refs: list of (tone, feat)."""
        refs = [(t, f) for t, f in refs if f is not None]
        self.base = float(np.median([f[:5].mean() for _, f in refs]))
        self.c = {}
        for t in (1, 2, 3, 4):
            fs = [self.norm(f) for tt, f in refs if tt == t]
            if fs:
                self.c[t] = np.mean(fs, axis=0)

    def norm(self, f):
        g = f.copy()
        g[:5] -= self.base if hasattr(self, "base") else 0
        g[5] *= 0.5
        return g

    def dist(self, f):
        if f is None:
            return {t: 99.0 for t in self.c}
        g = self.norm(f)
        return {t: float(np.sqrt(np.mean((g - c) ** 2))) for t, c in self.c.items()}

    def predict(self, f):
        d = self.dist(f)
        return min(d, key=d.get)

    def margin(self, f, tone):
        """>0: gần thanh cần có hơn mọi thanh khác."""
        d = self.dist(f)
        if tone not in d:
            return 0.0
        other = min(v for t, v in d.items() if t != tone)
        return other - d[tone]

def loo_acc(refs):
    """Độ đúng khi bỏ ra từng mẫu (để biết cách đọc nào tách thanh rõ)."""
    refs = [(t, f) for t, f in refs if f is not None]
    ok = 0
    for i, (t, f) in enumerate(refs):
        m = Model(refs[:i] + refs[i + 1:])
        ok += m.predict(f) == t
    return ok, len(refs)
