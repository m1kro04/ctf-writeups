#!/usr/bin/env python3
"""
Stage 1 outer WAV decoder for 'Firefly Radio Silence' (Bypass CTF 2026 - Forensics, 150 pts).
Recovers the 2x2 stereo mixing matrix [[3, -2], [1, 4]], demodulates all 16 multi-modulation
bursts (FSK, QAM, WALSH, PPM, MULTI, PWM, PSK, CHIRP), recovers the 192-hex token, and
decrypts/inflates the inner WAV from chunk bDAT.
"""
import hashlib, hmac, json, os, struct, zlib
import numpy as np

CHALLENGE = os.path.join(os.path.dirname(__file__), "..", "challenge", "Firefly_Radio_Silence.wav")
OUT_WAV = os.path.join(os.path.dirname(__file__), "Firefly_Radio_Silence_inner.wav")

def make_template(mode, k, N):
    t = np.arange(N, dtype=np.float64) / N
    chip = np.floor(16.0 * t).astype(int)
    if mode == "FSK":
        w = np.sin(2 * np.pi * (k + 2) * t)
    elif mode == "QAM":
        w = ((2 * (k // 4) - 3) * np.sin(10 * np.pi * t) + (2 * (k % 4) - 3) * np.cos(10 * np.pi * t)) / 6.0
    elif mode == "WALSH":
        par = np.array([bin(k & int(c)).count("1") % 2 for c in chip], dtype=np.float64)
        w = 1.0 - 2.0 * par
    elif mode == "PPM":
        w = np.where(chip == k, 1.0, 0.0)
    elif mode == "MULTI":
        w = sum((1.0 if ((k >> j) & 1) else -1.0) * np.sin(2 * np.pi * (j + 3) * t) for j in range(4)) / 4.0
    elif mode == "PWM":
        w = np.where(chip <= k, 1.0, -1.0)
    elif mode == "PSK":
        w = np.sin(12 * np.pi * t + 2 * np.pi * k / 16.0)
    elif mode == "CHIRP":
        w = np.sin(2 * np.pi * (3 * t + (k + 1) * t * t / 2.0))
    else:
        raise ValueError(mode)
    return 1600.0 * w

def main():
    raw = open(CHALLENGE, "rb").read()
    pos, chunks = 12, {}
    while pos + 8 <= len(raw):
        cid = raw[pos:pos+4].decode("ascii")
        csz = struct.unpack("<I", raw[pos+4:pos+8])[0]
        chunks[cid] = raw[pos+8:pos+8+csz]
        pos += 8 + csz + (csz % 2)

    cfg = json.loads(chunks["bCFG"].decode("utf-8"))
    pcm = np.frombuffer(chunks["data"], dtype="<i2").reshape(-1, 2).astype(np.float64)
    cal = np.array(cfg["signal"]["calibration"], dtype=np.float64)
    M_int = np.round(np.linalg.lstsq(cal, pcm[:len(cal)], rcond=None)[0].T).astype(int)
    src = (pcm @ np.linalg.inv(M_int.astype(np.float64)).T)[:, 0]

    all_bytes = bytearray()
    for b in cfg["signal"]["bursts"]:
        s, e = b["frames"]
        N = b["symbol_frames"]
        templates = np.array([make_template(b["mode"], k, N) for k in range(16)])
        ks = [int(np.argmin(np.mean((templates - src[s+i*N:s+(i+1)*N])**2, axis=1))) for i in range((e - s) // N)]
        train = b["training"]
        a, off = [(a, o) for a in range(1, 16, 2) for o in range(16)
                  if all(((a * ks[i] + o) % 16) == train[i] for i in range(len(train)))][0]
        labels = [(a * k + off) % 16 for k in ks[len(train):]]
        all_bytes.extend((labels[i] << 4) | labels[i + 1] for i in range(0, len(labels), 2))

    token = all_bytes.hex()
    print("Recovered 192-hex token:", token)
    ct = chunks["bDAT"]
    key = hashlib.sha256(token.encode("ascii")).digest()
    nonce = bytes.fromhex(cfg["archive"]["nonce"])
    ks_stream = b"".join(hmac.new(key, nonce + struct.pack(">I", ctr), hashlib.sha256).digest()
                         for ctr in range((len(ct) + 31) // 32))
    pt = zlib.decompress(bytes(a ^ b for a, b in zip(ct, ks_stream)))
    assert hashlib.sha256(pt).hexdigest() == cfg["archive"]["sha256"]
    open(OUT_WAV, "wb").write(pt)
    print(f"Decrypted and verified inner WAV ({len(pt)} bytes) -> {OUT_WAV}")

if __name__ == "__main__":
    main()
