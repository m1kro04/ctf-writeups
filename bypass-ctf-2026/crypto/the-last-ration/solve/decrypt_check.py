import os
import hashlib
import hmac
import json
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "the_last_ration"))
import salt_lake
import build_lattice

def try_decrypt(json_path, lll_out_path):
    data = json.load(open(json_path))
    with open(lll_out_path) as f:
        header = f.readline().split()
        n, m = int(header[0]), int(header[1])
        rows = [list(map(int, f.readline().split())) for _ in range(n)]

    W_core = 1 << 12
    W_t = 1 << 18
    N_EQ = 78

    nonce = bytes.fromhex(data["transmission"]["nonce"])
    ct = bytes.fromhex(data["transmission"]["dispatch"])
    seal = bytes.fromhex(data["transmission"]["seal"])

    for idx, row in enumerate(rows):
        t_val = row[-1]
        if abs(t_val) != W_t:
            continue
        sign = 1 if t_val == W_t else -1
        # Extract 64 core 2-byte words from cols N_EQ .. N_EQ + 127
        ledger = []
        ok = True
        for i in range(64):
            x0_scaled = sign * row[N_EQ + 2 * i]
            x1_scaled = sign * row[N_EQ + 2 * i + 1]
            if x0_scaled % W_core != 0 or x1_scaled % W_core != 0:
                ok = False
                break
            w0 = x0_scaled // W_core + 128
            w1 = x1_scaled // W_core + 128
            if not (0 <= w0 <= 255 and 0 <= w1 <= 255):
                ok = False
                break
            ledger.append(bytes([w0, w1]))
        if not ok:
            print(f"Row {idx}: t_val matches but core bytes invalid")
            continue
        key = salt_lake.digest(ledger)
        tag = hmac.digest(key, b"receipt\x00" + ct + nonce, "sha256")
        if tag == seal:
            stream = hashlib.shake_256(b"dispatch\x00" + key + nonce).digest(len(ct))
            pt = bytes(a ^ b for a, b in zip(ct, stream))
            print(f"SUCCESS on row {idx}! Flag = {pt.decode(errors='replace')}")
            return pt
        else:
            print(f"Row {idx}: valid core bytes, HMAC mismatch")
    print("No matching row found! Top 5 row norms and t_vals:")
    for idx in range(min(10, len(rows))):
        norm = sum(x * x for x in rows[idx]) ** 0.5
        print(f"  row {idx}: norm={norm:.1f}, t_val={rows[idx][-1]}")
    return None

if __name__ == "__main__":
    try_decrypt(sys.argv[1], sys.argv[2])
