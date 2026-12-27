import struct, json, wave, math, base64, zlib, hashlib, hmac, os
import numpy as np

WAV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Joels_Tuning_Fork.wav")
SCRATCH = os.path.dirname(os.path.abspath(__file__))

def load_wav_and_cfg():
    raw = open(WAV_PATH, "rb").read()
    pos = 12
    cfg = None
    while pos + 8 <= len(raw):
        cid = raw[pos:pos+4]
        clen = struct.unpack("<I", raw[pos+4:pos+8])[0]
        cdata = raw[pos+8:pos+8+clen]
        if cid == b"qCFG":
            cfg = json.loads(cdata.decode("utf-8"))
        pos += 8 + clen + (clen & 1)
    with wave.open(WAV_PATH, "rb") as w:
        nf = w.getnframes()
        samples = np.frombuffer(w.readframes(nf), dtype="<i2").astype(np.float64)
    return cfg, samples

def make_template(mode, k, S):
    t = np.arange(S, dtype=np.float64) / S
    if mode == "two-tone":
        w = (np.sin(2 * np.pi * (3 + k // 4) * t) + np.cos(2 * np.pi * (8 + k % 4) * t)) / 2.0
    elif mode == "phase":
        w = np.cos(2 * np.pi * 5 * t + np.pi * k / 8.0)
    elif mode == "chirp":
        w = np.sin(2 * np.pi * (2 * t + (k + 2) * t * t / 2.0))
    elif mode == "position":
        w = np.where(np.floor(16 * t) == k, 1.0, -0.15)
    elif mode == "amplitude":
        w = ((k - 7.5) / 8.0) * np.sin(2 * np.pi * 4 * t)
    elif mode == "parallel":
        w = np.zeros(S, dtype=np.float64)
        for j in range(4):
            sgn = 1.0 if ((k >> j) & 1) else -1.0
            w += sgn * np.sin(2 * np.pi * (j + 2) * t)
        w /= 4.0
    else:
        raise ValueError(f"Unknown mode {mode}")
    return 1200.0 * w

def recover_token(cfg, samples):
    cal = samples[:32]
    print("Calibration frames 0..10:", cal[:10])
    h = cal[:5] / 100.0
    print("Filter h[0..4]:", h)
    # Check remaining calibration frames are ~0
    print("Max cal[5:]:", np.max(np.abs(cal[5:])))

    all_bytes = bytearray()
    for b in cfg["bursts"]:
        st = b["frame_start"]
        cnt = b["frame_count"]
        S = b["symbol_samples"]
        mode = b["mode"]
        prefix = b["known_prefix"]
        y = samples[st : st + cnt]
        # Deconvolve causal filter y[t] = sum_{d=0..4} h[d]*x[t-d], x[<0]=0
        x = np.zeros(cnt, dtype=np.float64)
        for t in range(cnt):
            acc = y[t]
            for d in range(1, 5):
                if t - d >= 0:
                    acc -= h[d] * x[t - d]
            x[t] = acc / h[0]

        n_sym = cnt // S
        assert n_sym * S == cnt
        tmpls = np.array([make_template(mode, k, S) for k in range(16)])
        ks = []
        max_err = 0.0
        for i in range(n_sym):
            seg = x[i * S : (i + 1) * S]
            errs = np.mean((tmpls - seg[None, :]) ** 2, axis=1)
            best_k = int(np.argmin(errs))
            second_err = float(np.sort(errs)[1])
            max_err = max(max_err, float(errs[best_k]))
            ks.append(best_k)
        # Solve affine map k = (a*x + b) % 16, a odd, from known_prefix
        x0, x1, x2 = prefix
        k0, k1, k2 = ks[0], ks[1], ks[2]
        found_ab = []
        for a in range(1, 16, 2):
            b_val = (k0 - a * x0) % 16
            if (a * x1 + b_val) % 16 == k1 and (a * x2 + b_val) % 16 == k2:
                found_ab.append((a, b_val))
        assert len(found_ab) == 1, f"Burst {b['burst']} affine map failed: prefix ks={ks[:3]}, found={found_ab}"
        a, b_val = found_ab[0]
        inv_a = pow(a, -1, 16)
        nibbles = [((k - b_val) * inv_a) % 16 for k in ks[len(prefix):]]
        assert len(nibbles) % 2 == 0
        b_bytes = bytes((nibbles[i] << 4) | nibbles[i + 1] for i in range(0, len(nibbles), 2))
        print(f"Burst {b['burst']} ({mode:9s}): n_sym={n_sym}, max_mse={max_err:.2f}, a={a}, b={b_val}, bytes={b_bytes.hex()}")
        all_bytes.extend(b_bytes)
    return all_bytes.hex()

def decrypt_page(notebook, page_num, prev_answer):
    salt = bytes.fromhex(notebook["salt"])
    page = notebook["pages"][page_num - 1]
    assert page["number"] == page_num
    key = hashlib.sha256(prev_answer.encode("utf-8") + salt).digest()
    ct = base64.b64decode(page["body"])
    ks = bytearray()
    ctr = 0
    while len(ks) < len(ct):
        ks.extend(hmac.new(key, struct.pack(">HI", page_num, ctr), hashlib.sha256).digest())
        ctr += 1
    pt_z = bytes(a ^ b for a, b in zip(ct, ks))
    pt = zlib.decompress(pt_z)
    if "sha256" in page:
        assert hashlib.sha256(pt).hexdigest() == page["sha256"], "SHA256 mismatch!"
    return pt

if __name__ == "__main__":
    cfg, samples = load_wav_and_cfg()
    print("Total bursts:", len(cfg["bursts"]))
    nb = cfg["notebook"]
    print("Notebook pages:", len(nb["pages"]), "page0 keys:", list(nb["pages"][0].keys()))
    token = recover_token(cfg, samples)
    print("Recovered token:", token)
    pt1 = decrypt_page(nb, 1, token)
    print(f"Page 1 decrypted! len={len(pt1)}")
    print(pt1[:2000].decode("utf-8", errors="replace"))
