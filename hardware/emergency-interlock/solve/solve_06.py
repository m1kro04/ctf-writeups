import json
import os
import random
import zlib
import numpy as np
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_06.json")) as f:
    p6 = json.load(f)

ev = {e["name"]: e["json"] for e in p6["evidence"]}
cal = ev["impulse-calibration.json"]
ring = ev["shuffled-ring.json"]

trials = cal["trials"]
X = np.array([t[0][1:] + [1] for t in trials], dtype=np.float64)
X_int = np.array([t[0][1:] + [1] for t in trials], dtype=np.int64)
y = np.array([t[1] - t[0][0] for t in trials], dtype=np.int64)

cmin, cmax = cal["coefficient_range"]
bmin, bmax = cal["bias_range"]
faults_target = cal["faults"]

random.seed(1)
found = None
for it in range(5000):
    idxs = random.sample(range(len(trials)), 9)
    try:
        sol = np.linalg.solve(X[idxs], y[idxs])
    except np.linalg.LinAlgError:
        continue
    v = np.rint(sol).astype(np.int64)
    if np.any(np.abs(sol - v) > 1e-4):
        continue
    if np.any(v[:8] < cmin) or np.any(v[:8] > cmax) or v[8] < bmin or v[8] > bmax:
        continue
    pred = X_int @ v
    bad = int(np.sum(pred != y))
    if bad == faults_target:
        found = [1] + [int(x) for x in v[:8]]
        bias = int(v[8])
        print(f"Found at iter {it}: coeffs={found}, bias={bias}, faults={bad}")
        break

assert found is not None

hist = ring["history_oldest_first"]
samples = ring["samples"]
target_crc = ring["message_crc32"]
N = len(samples)

sols = []
for rot in range(N):
    seq = samples[rot:] + samples[:rot]
    buf = list(hist)
    ok = True
    for yv in seq:
        # yv = c[0]*x[t] + sum_{k=1..8} c[k]*x[t-k] + bias, with c[0]=1
        s = bias
        for k in range(1, 9):
            s += found[k] * buf[-k]
        xv = yv - s
        if not (0 <= xv <= 127):
            ok = False
            break
        buf.append(xv)
    if ok:
        msg_bytes = bytes(buf[8:])
        crc = zlib.crc32(msg_bytes) & 0xFFFFFFFF
        print(f"rot={rot}: crc={crc} (target={target_crc}) msg={msg_bytes!r}")
        if crc == target_crc:
            sols.append((rot, msg_bytes.decode("ascii")))

assert len(sols) == 1
rot, msg = sols[0]
ans = f"{msg}|" + ",".join(str(x) for x in found + [bias])
print("Page 6 answer:", ans)
p7_str = decrypt_page(notes, 7, ans)
with open(os.path.join(PAGES_DIR, "page_07.json"), "w") as f:
    f.write(p7_str)
print("\n=== PAGE 7 ===")
print(p7_str[:4000])
