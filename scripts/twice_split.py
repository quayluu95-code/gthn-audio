"""Cắt file đọc 2 lần ("X，X。") lấy 1 lần.
Tìm khoảng lặng dài nhất ở giữa file (giữa hai lần đọc), rồi giữ phần sau (hoặc phần đầu)."""
import subprocess
import numpy as np

SR = 24000

def load(path):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32)

def save(x, path, br="40k"):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                    "-b:a", br, path], input=x.astype(np.float32).tobytes(), check=True)

def split(x, keep="second", pre=0.06, post=0.15):
    """Trả về đoạn đã cắt, hoặc None nếu không tìm được chỗ ngắt chắc chắn."""
    hop = int(SR * 0.01)
    n = len(x) // hop
    if n < 20:
        return None
    rms = np.sqrt(np.mean(x[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms / (rms.max() + 1e-12))
    sil = db < -38
    voiced = np.where(~sil)[0]
    if len(voiced) < 10:
        return None
    a, b = voiced[0], voiced[-1]  # vùng có tiếng
    runs, i = [], a
    while i <= b:
        if sil[i]:
            j = i
            while j <= b and sil[j]:
                j += 1
            runs.append((i, j))
            i = j
        else:
            i += 1
    span = b - a
    best = None
    for lo, hi in ((0.3, 0.7), (0.2, 0.8)):
        c = [(j - i, i, j) for i, j in runs if j - i >= 8 and lo <= ((i + j) / 2 - a) / span <= hi]
        if c:
            best = max(c)
            break
    if not best:
        return None
    _, i, j = best
    p, q = int(pre / 0.01), int(post / 0.01)
    if keep == "second":
        s, e = max(i, j - p), min(n, b + 1 + q)
    else:
        s, e = max(0, a - p), min(j, i + q)
    y = x[s * hop: e * hop].copy()
    f = min(len(y) // 4, int(SR * 0.015))
    if f > 0:
        y[:f] *= np.linspace(0, 1, f)
        y[-f:] *= np.linspace(1, 0, f)
    return y

def split3(x, pre=0.06, post=0.15):
    """Đọc 3 lần ("X，X，X。"): lấy lần giữa, cắt ở 2 khoảng lặng dài nhất."""
    hop = int(SR * 0.01)
    n = len(x) // hop
    if n < 30:
        return None
    rms = np.sqrt(np.mean(x[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    sil = 20 * np.log10(rms / (rms.max() + 1e-12)) < -38
    v = np.where(~sil)[0]
    if len(v) < 10:
        return None
    a, b = v[0], v[-1]
    runs, i = [], a
    while i <= b:
        if sil[i]:
            j = i
            while j <= b and sil[j]:
                j += 1
            runs.append((j - i, i, j))
            i = j
        else:
            i += 1
    big = sorted(sorted(r for r in runs if r[0] >= 8)[-2:], key=lambda r: r[1])
    if len(big) < 2:
        return None
    s, e = max(0, big[0][2] - int(pre / 0.01)), min(n, big[1][1] + int(post / 0.01))
    y = x[s * hop: e * hop].copy()
    if len(y) < SR * 0.15:
        return None
    f = min(len(y) // 4, int(SR * 0.015))
    y[:f] *= np.linspace(0, 1, f)
    y[-f:] *= np.linspace(1, 0, f)
    return y
