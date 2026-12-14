"""Đo đường cao độ (F0) của một âm tiết và chấm điểm theo thanh điệu cần có.
Dùng cho chữ đơn: máy nghe (Whisper) không nhận ra được một âm tiết đứng riêng,
nhưng đường cao độ cho biết thanh 1 (ngang), 2 (lên), 3 (xuống rồi lên), 4 (xuống)."""
import numpy as np

SR = 24000

def f0_track(x, sr=SR, fmin=70, fmax=400, hop=0.01, win=0.04):
    h, w = int(sr * hop), int(sr * win)
    lo, hi = int(sr / fmax), int(sr / fmin)
    out = []
    peak = np.max(np.abs(x)) + 1e-9
    for s in range(0, len(x) - w - hi, h):
        fr = x[s:s + w + hi]
        if np.sqrt(np.mean(fr[:w] ** 2)) < 0.03 * peak:
            out.append(np.nan)
            continue
        # YIN: hàm hiệu và chuẩn hóa tích lũy, tính từ tau=1
        seg0 = fr[:w]
        d = np.array([np.sum((seg0 - fr[t:t + w]) ** 2) for t in range(1, hi)])
        cm = d * np.arange(1, hi) / (np.cumsum(d) + 1e-12)
        cm = cm[lo - 1:]
        below = np.where(cm < 0.15)[0]
        if len(below):
            i = below[0]
            while i + 1 < len(cm) and cm[i + 1] < cm[i]:
                i += 1
        else:
            i = int(np.argmin(cm))
            if cm[i] > 0.35:
                out.append(np.nan)
                continue
        # nội suy parabol
        tau = lo + i
        if 0 < i < len(cm) - 1:
            a, b, c = cm[i - 1], cm[i], cm[i + 1]
            den = a - 2 * b + c
            if den != 0:
                tau += 0.5 * (a - c) / den
        out.append(sr / tau)
    return np.array(out)

def features(x, sr=SR):
    f = f0_track(x, sr)
    v = np.where(~np.isnan(f))[0]
    if len(v) < 6:
        return None
    # đoạn hữu thanh dài nhất
    runs, s = [], v[0]
    for a, b in zip(v, v[1:]):
        if b != a + 1:
            runs.append((s, a)); s = b
    runs.append((s, v[-1]))
    s, e = max(runs, key=lambda r: r[1] - r[0])
    seg = f[s:e + 1]
    if len(seg) < 6:
        return None
    st = 12 * np.log2(seg / np.median(seg))
    # bỏ 10% đầu và cuối, làm mượt
    n = len(st)
    a, b = int(n * 0.1), max(int(n * 0.9), int(n * 0.1) + 3)
    st = np.convolve(st[a:b], np.ones(3) / 3, mode="valid")
    if len(st) < 3:
        return None
    k = max(1, len(st) // 5)
    start, end = st[:k].mean(), st[-k:].mean()
    mi = int(np.argmin(st))
    return {"start": float(start), "end": float(end), "min": float(st.min()), "max": float(st.max()),
            "minpos": mi / (len(st) - 1), "range": float(st.max() - st.min()), "n": len(st)}

def score(ft, tone):
    """Điểm càng cao càng giống thanh cần có."""
    if ft is None:
        return -99
    d = ft["end"] - ft["start"]
    if tone == 1:
        return 3 - ft["range"] - abs(d)
    if tone == 2:
        return d + (ft["end"] - ft["min"]) * 0.5 - (ft["start"] - ft["min"]) * 0.5
    if tone == 4:
        return -d - (ft["end"] - ft["min"]) * 0.5
    if tone == 3:
        dip = min(ft["start"], ft["end"]) - ft["min"]
        return dip + (ft["start"] - ft["min"]) * 0.5 - max(0, ft["start"] - ft["end"] - 6) * 0.3 if 0.15 < ft["minpos"] < 0.95 else (ft["start"] - ft["end"]) * 0.3
    return 0  # thanh nhẹ: cách nào cũng được

def predict(ft):
    """Đoán thanh từ đường cao độ: 1 ngang, 2 lên, 3 trũng, 4 xuống; 0 nếu không rõ."""
    if ft is None:
        return 0
    d = ft["end"] - ft["start"]
    dip = min(ft["start"], ft["end"]) - ft["min"]
    if ft["range"] < 2.5 and abs(d) < 2:
        return 1
    if dip > 0.8 and 0.2 < ft["minpos"] < 0.85:
        return 3
    if d > 1.5:
        return 2
    if d < -2:
        return 4
    return 0

def ok(ft, tone):
    if tone == 5:
        return ft is not None
    return predict(ft) == tone
