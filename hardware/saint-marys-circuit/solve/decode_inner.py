import hashlib
import json
import struct
import zlib

INNER_VCD = "/home/mikro/.gemini/antigravity/brain/50b4eb49-973c-4f33-93d2-b223fa6fcd01/scratch/inner_circuit.vcd"

ctrl = None
state = {"A": 0, "B": 0, "C": 0, "D": 0, "E": 0}
prev_clk = None

mode0 = []
mode1 = []
mode2 = []

with open(INNER_VCD, "r") as f:
    cur_t = None

    def flush(t):
        global prev_clk
        if t is None:
            return
        clk = state["A"]
        if prev_clk == 0 and clk == 1:
            m = state["B"]
            if m == 0:
                mode0.append((state["C"], state["D"]))
            elif m == 1:
                mode1.append(state["D"])
            elif m == 2:
                mode2.append(state["E"])
        prev_clk = clk

    for line in f:
        line = line.strip()
        if not line:
            continue
        if line.startswith("$comment CONTROL "):
            j = line[len("$comment CONTROL "):]
            if j.endswith(" $end"):
                j = j[:-5]
            ctrl = json.loads(j)
            continue
        if line.startswith("$"):
            continue
        if line.startswith("#"):
            flush(cur_t)
            cur_t = int(line[1:])
            continue
        if line[0] in "01":
            state[line[1:]] = int(line[0])
        elif line[0] == "b":
            bits, sym = line[1:].split()
            state[sym] = int(bits, 2)
    flush(cur_t)

print(f"Control: {ctrl}")
print(f"Samples: MODE0={len(mode0)}, MODE1={len(mode1)}, MODE2={len(mode2)}")

# Recover permutation and XOR mask from mode0 (logical C -> physical D)
# For each physical bit p in 0..7, find logical bit l in 0..7 and polarity xor_bit in 0..1
# that minimizes mismatches across mode0 samples.
n = len(mode0)
mapping = {}  # phys p -> (log l, xor_bit, errs)
total_errs = 0
for p in range(8):
    best = None
    for l in range(8):
        for x in (0, 1):
            errs = sum(1 for ref, bus in mode0 if (((bus >> p) & 1) != (((ref >> l) & 1) ^ x)))
            if best is None or errs < best[0]:
                best = (errs, l, x)
    errs, l, x = best
    mapping[p] = (l, x)
    total_errs += errs
    print(f"Phys bit {p} <- Log bit {l} ^ {x} (errors={errs}/{n})")

print(f"Total probe bit errors: {total_errs}")
assert len({l for l, x in mapping.values()}) == 8

def decode_bus(bus_byte):
    out = 0
    for p, (l, x) in mapping.items():
        bit = ((bus_byte >> p) & 1) ^ x
        out |= bit << l
    return out

dispatch = bytes(decode_bus(b) for b in mode1)
crc = zlib.crc32(dispatch) & 0xffffffff
print(f"Dispatch len={len(dispatch)} (expected {ctrl['anchor_bytes']}), crc32={crc} (expected {ctrl['anchor_crc32']})")
print(f"Dispatch: {dispatch!r}")

# Extract archive
arch_buf = bytearray()
for w in mode2:
    arch_buf.extend(w.to_bytes(32, "big"))
arch_bytes = bytes(arch_buf[:ctrl["archive_bytes"]])
print(f"Archive raw len={len(arch_buf)}, truncated={len(arch_bytes)}")

# Parse u32be length-prefixed records
records = []
pos = 0
while pos < len(arch_bytes):
    (rlen,) = struct.unpack_from(">I", arch_bytes, pos)
    pos += 4
    records.append(arch_bytes[pos:pos+rlen])
    pos += rlen
assert pos == len(arch_bytes), f"pos {pos} != {len(arch_bytes)}"
print(f"Parsed {len(records)} ciphertext records, lengths: {[len(r) for r in records]}")

def decrypt_record(seq_num, prev_utf8, ct):
    h = hashlib.shake_256()
    h.update(ctrl["domain"].encode("ascii"))
    h.update(struct.pack(">I", seq_num))
    h.update(prev_utf8.encode("utf-8"))
    ks = h.digest(len(ct))
    comp = bytes(a ^ b for a, b in zip(ct, ks))
    return zlib.decompress(comp)

def parse_fwr3(raw):
    assert raw[:4] == b"FWR3", f"Bad magic: {raw[:16]!r}"
    pos = 4
    chunks = []
    while pos < len(raw):
        tag = raw[pos:pos+4].decode("ascii")
        pos += 4
        (clen,) = struct.unpack_from(">I", raw, pos)
        pos += 4
        body = raw[pos:pos+clen]
        pos += clen
        chunks.append((tag, body))
    assert pos == len(raw)
    return chunks

rec1 = decrypt_record(1, dispatch.decode("utf-8"), records[0])
chunks1 = parse_fwr3(rec1)
print(f"\nRecord 1 decoded! {len(chunks1)} chunks:")
for tag, body in chunks1:
    print(f"--- {tag} ({len(body)} bytes) ---")
    if tag == "SPEC":
        print(body.decode("utf-8"))
    else:
        print(body.decode("utf-8")[:1500])
