import os
import base64
import hashlib
import hmac
import json
import struct
import zlib

VCD_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Saint_Marys_Circuit.vcd")
OUT_INNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "inner_circuit.vcd")

config = None
sealed_b64 = None

# Parse VCD
state = {"!": None, '"': None, "#": None, "$": None, "%": None, "&": None}
events = []  # list of (timestamp, prev_clk, state_copy)

with open(VCD_PATH, "r") as f:
    current_t = None
    prev_clk = None
    changed_in_t = False
    pending_clk_prev = None

    def flush(t):
        global prev_clk
        if t is None:
            return
        cur_clk = state["!"]
        if prev_clk is not None and cur_clk is not None and cur_clk != prev_clk:
            edge = "rising" if (prev_clk == 0 and cur_clk == 1) else "falling"
            events.append((t, edge, dict(state)))
        prev_clk = cur_clk

    for line in f:
        line = line.strip()
        if not line:
            continue
        if line.startswith("$comment CONFIG9 "):
            j = line[len("$comment CONFIG9 "):]
            if j.endswith(" $end"):
                j = j[:-5]
            config = json.loads(j)
            continue
        if line.startswith("$comment SEALED9 "):
            b = line[len("$comment SEALED9 "):]
            if b.endswith(" $end"):
                b = b[:-5]
            sealed_b64 = b.strip()
            continue
        if line.startswith("$"):
            continue
        if line.startswith("#"):
            flush(current_t)
            current_t = int(line[1:])
            continue
        if line[0] in "01xzXZ":
            val = 0 if line[0] == "0" else (1 if line[0] == "1" else None)
            sym = line[1:]
            state[sym] = val
        elif line[0] == "b":
            bits, sym = line[1:].split()
            state[sym] = int(bits, 2)
    flush(current_t)

print(f"Loaded config with {len(config['modules'])} modules, {len(events)} clock edge events.")
print(f"SEALED9 base64 length: {len(sealed_b64)}")

def gray_to_bin(g):
    b = 0
    while g:
        b ^= g
        g >>= 1
    return b

def hamming_decode(word):
    # positions 1..12 from LSB (bit index = pos - 1)
    # parity positions 1, 2, 4, 8
    # data positions 3, 5, 6, 7, 9, 10, 11, 12 from LSB of data byte
    syndrome = 0
    for p in (1, 2, 4, 8):
        parity = 0
        for pos in range(1, 13):
            if pos & p:
                parity ^= (word >> (pos - 1)) & 1
        if parity:
            syndrome |= p
    if syndrome != 0:
        if 1 <= syndrome <= 12:
            word ^= 1 << (syndrome - 1)
        else:
            raise ValueError(f"Invalid Hamming syndrome {syndrome} for word {word:012b}")
    data_positions = [3, 5, 6, 7, 9, 10, 11, 12]
    byte = 0
    for i, pos in enumerate(data_positions):
        bit = (word >> (pos - 1)) & 1
        byte |= bit << i
    return byte, syndrome

all_originals = bytearray()

for mod in config["modules"]:
    m_id = mod["module"]
    active_edge = mod["active_edge"]
    train = mod["training_words"]
    start_seq = mod["start_sequence"]
    data_count = mod["data_count"]

    cal_words = []
    data_caps = []
    for t, edge, st in events:
        if edge == active_edge and st['"'] == 1 and st["$"] == m_id:
            if st["#"] == 1:
                cal_words.append(st["&"])
            else:
                data_caps.append((st["%"], st["&"]))

    assert len(cal_words) == len(train), f"Mod {m_id}: cal len {len(cal_words)} != {len(train)}"
    assert len(data_caps) == data_count, f"Mod {m_id}: data len {len(data_caps)} != {data_count}"

    # Recover wiring: train[0] == 0 -> mask = cal_words[0]
    assert train[0] == 0
    mask = cal_words[0]
    # For logical bit i (0..11), train[i+1] == 1 << i
    # wire_pos[i] is physical bit position where logical bit i appears
    wire_pos = {}
    for i in range(12):
        assert train[i + 1] == (1 << i)
        diff = cal_words[i + 1] ^ mask
        assert diff != 0 and (diff & (diff - 1)) == 0, f"Mod {m_id} bit {i} diff={diff:012b}"
        wire_pos[i] = diff.bit_length() - 1

    assert len(set(wire_pos.values())) == 12

    def unwire(w):
        w0 = w ^ mask
        out = 0
        for i in range(12):
            if (w0 >> wire_pos[i]) & 1:
                out |= (1 << i)
        return out

    # Verify all training words
    for tw, cw in zip(train, cal_words):
        uw = unwire(cw)
        assert uw == tw, f"Mod {m_id}: unwire({cw})={uw} != {tw}"

    # Process data captures
    ordered = {}
    for g_idx, raw_w in data_caps:
        seq = gray_to_bin(g_idx)
        log_idx = (seq - start_seq) % 256
        assert log_idx not in ordered, f"Mod {m_id}: dup log_idx {log_idx}"
        ordered[log_idx] = unwire(raw_w)

    assert sorted(ordered.keys()) == list(range(data_count)), f"Mod {m_id}: indices {sorted(ordered.keys())}"

    prev = 0
    mod_orig = bytearray()
    corrupt_cnt = 0
    for idx in range(data_count):
        dec_byte, syn = hamming_decode(ordered[idx])
        if syn != 0:
            corrupt_cnt += 1
        orig = dec_byte ^ prev
        mod_orig.append(orig)
        prev = orig
    all_originals.extend(mod_orig)
    print(f"Module {m_id:2d}: OK (corrupt corrected: {corrupt_cnt}), orig={mod_orig.hex()}")

token = all_originals.hex()
print(f"\nToken ({len(token)} chars): {token}")

# Decrypt archive
arch = config["archive"]
ciphertext = base64.b64decode(sealed_b64)
key = hashlib.sha256(token.encode("ascii")).digest()
nonce = bytes.fromhex(arch["nonce"])

stream = bytearray()
counter = 0
while len(stream) < len(ciphertext):
    block = hmac.new(key, nonce + struct.pack(">I", counter), hashlib.sha256).digest()
    stream.extend(block)
    counter += 1

plain_compressed = bytes(a ^ b for a, b in zip(ciphertext, stream))
plain = zlib.decompress(plain_compressed)
sha = hashlib.sha256(plain).hexdigest()
print(f"Decompressed size: {len(plain)} (expected {arch['bytes']})")
print(f"SHA256: {sha}")
print(f"Match: {sha == arch['sha256']}")

with open(OUT_INNER, "wb") as f:
    f.write(plain)
print(f"Wrote inner VCD to {OUT_INNER}")
