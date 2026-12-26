import os
import base64
import hashlib
import hmac
import json
import struct
import zlib

VCD_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Emergency_Interlock.vcd")

def load_vcd_meta():
    with open(VCD_PATH) as f:
        lines = f.readlines()
    c4 = lines[12].strip()
    ctrl = json.loads(c4[len("$comment CONTROL4 "):-len(" $end")])
    n4 = lines[13].strip()
    notes = json.loads(base64.b64decode(n4[len("$comment NOTES4 "):-len(" $end")]).decode())
    return ctrl, notes, lines[14:]

def decode_vcd(ctrl, vcd_lines):
    mod_cfg = {m["module"]: m for m in ctrl["modules"]}
    # Parse frames by timestamp
    frames = []
    cur_t = None
    state = {"!": 0, '"': 0, "#": 0, "$": 0, "%": 0, "&": 0}
    for line in vcd_lines:
        s = line.strip()
        if not s:
            continue
        if s.startswith("#"):
            if cur_t is not None:
                frames.append((cur_t, dict(state)))
            cur_t = int(s[1:])
        elif s.startswith("b"):
            val_str, sym = s[1:].split()
            state[sym] = int(val_str, 2)
        else:
            val = int(s[0])
            sym = s[1:]
            state[sym] = val
    if cur_t is not None:
        frames.append((cur_t, dict(state)))

    # Track per-module words
    # Note: let's see how clock edges work across modules.
    # Is module switching while clk changes, or are modules sequential in time?
    prev_clk = None
    words_by_mod = {m: [] for m in mod_cfg}
    cur_word = {m: None for m in mod_cfg}

    for t, st in frames:
        clk = st["!"]
        if prev_clk is None:
            prev_clk = clk
            continue
        if clk == prev_clk:
            continue
        edge = "rising" if (prev_clk == 0 and clk == 1) else "falling"
        prev_clk = clk

        m = st["%"]
        if m not in mod_cfg:
            continue
        if edge != mod_cfg[m]["sampling_edge"]:
            continue

        reset = st["#"]
        valid = st['"']
        cal = st["$"]
        line_val = st["&"]

        if reset == 1:
            if cur_word[m] is not None and len(cur_word[m]["levels"]) > 0:
                words_by_mod[m].append(cur_word[m])
            cur_word[m] = {"cal": cal, "start": line_val, "levels": [], "cals": [cal]}
        elif valid == 1 and reset == 0:
            if cur_word[m] is not None:
                cur_word[m]["levels"].append(line_val)
                cur_word[m]["cals"].append(cal)

    for m in mod_cfg:
        if cur_word[m] is not None and len(cur_word[m]["levels"]) > 0:
            words_by_mod[m].append(cur_word[m])

    # Decode each module
    all_data_bytes = bytearray()
    for m in sorted(mod_cfg.keys()):
        cfg = mod_cfg[m]
        words = words_by_mod[m]
        cal_words = [w for w in words if w["cal"] == 1]
        data_words = [w for w in words if w["cal"] == 0]
        assert len(cal_words) == len(cfg["training_bytes"]), f"mod {m}: cal_words={len(cal_words)}"
        assert len(data_words) == cfg["data_words"], f"mod {m}: data_words={len(data_words)}"

        # Infer bit order (LSB-first vs MSB-first) and toggle_bit (0 or 1)
        matches = []
        for bit_order in ("msb", "lsb"):
            for toggle_on in (0, 1):
                ok = True
                for w, expected in zip(cal_words, cfg["training_bytes"]):
                    if len(w["levels"]) != 9:
                        ok = False
                        break
                    prev = w["start"]
                    bits = []
                    for lv in w["levels"]:
                        toggled = 1 if lv != prev else 0
                        prev = lv
                        bit = toggle_on if toggled else (1 - toggle_on)
                        bits.append(bit)
                    data_bits = bits[:8]
                    parity_bit = bits[8]
                    # Check even parity
                    if (sum(data_bits) + parity_bit) % 2 != 0:
                        ok = False
                        break
                    if bit_order == "msb":
                        val = sum(b << (7 - i) for i, b in enumerate(data_bits))
                    else:
                        val = sum(b << i for i, b in enumerate(data_bits))
                    if val != expected:
                        ok = False
                        break
                if ok:
                    matches.append((bit_order, toggle_on))
        assert len(matches) == 1, f"mod {m}: matches={matches}"
        bit_order, toggle_on = matches[0]

        mod_bytes = []
        for idx, w in enumerate(data_words):
            assert len(w["levels"]) == 9, f"mod {m} data word {idx}: len={len(w['levels'])}"
            prev = w["start"]
            bits = []
            for lv in w["levels"]:
                toggled = 1 if lv != prev else 0
                prev = lv
                bit = toggle_on if toggled else (1 - toggle_on)
                bits.append(bit)
            data_bits = bits[:8]
            parity_bit = bits[8]
            assert (sum(data_bits) + parity_bit) % 2 == 0, f"mod {m} data word {idx}: parity fail"
            if bit_order == "msb":
                val = sum(b << (7 - i) for i, b in enumerate(data_bits))
            else:
                val = sum(b << i for i, b in enumerate(data_bits))
            mod_bytes.append(val)
        print(f"mod {m}: edge={cfg['sampling_edge']:7s} order={bit_order} toggle_on={toggle_on} bytes={bytes(mod_bytes).hex()}")
        all_data_bytes.extend(mod_bytes)

    return all_data_bytes.hex()

def decrypt_page(notes, page_num, prev_answer):
    salt_bytes = bytes.fromhex(notes["salt"])
    key = hashlib.sha256(prev_answer.encode("utf-8") + salt_bytes).digest()
    page = [p for p in notes["pages"] if p["number"] == page_num][0]
    ct = base64.b64decode(page["body"])
    stream = bytearray()
    counter = 0
    while len(stream) < len(ct):
        msg = struct.pack(">HI", page_num, counter)
        stream.extend(hmac.new(key, msg, hashlib.sha256).digest())
        counter += 1
    comp = bytes(a ^ b for a, b in zip(ct, stream[:len(ct)]))
    pt = zlib.decompress(comp)
    h = hashlib.sha256(pt).hexdigest()
    assert h == page["sha256"], f"SHA256 mismatch for page {page_num}: {h} != {page['sha256']}"
    return pt.decode("utf-8")

if __name__ == "__main__":
    ctrl, notes, vcd_lines = load_vcd_meta()
    token = decode_vcd(ctrl, vcd_lines)
    print("Native token:", token)
    p1 = decrypt_page(notes, 1, token)
    print("\n=== PAGE 1 ===")
    print(p1)
