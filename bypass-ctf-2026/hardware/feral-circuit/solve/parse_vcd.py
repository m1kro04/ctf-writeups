import os
import json, struct, zlib, hashlib
from collections import Counter

VCD_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Feral_Circuit.vcd")

def parse_vcd(path):
    state = {'A': 0, 'B': 0, 'C': 0, 'D': 0, 'E': 0}
    prev_A = 0
    mode0 = []
    mode1 = []
    mode2 = []
    control = None
    in_defs = True
    with open(path, 'r') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            if in_defs:
                if line.startswith('$comment CONTROL '):
                    j = line[len('$comment CONTROL '):]
                    if j.endswith('$end'):
                        j = j[:-4].strip()
                    control = json.loads(j)
                elif line == '$enddefinitions $end':
                    in_defs = False
                continue
            if line.startswith('#'):
                continue
            if line[0] in '01':
                val = int(line[0])
                sym = line[1:]
                if sym == 'A':
                    if prev_A == 0 and val == 1:
                        m = state['B']
                        if m == 0:
                            mode0.append((state['C'], state['D']))
                        elif m == 1:
                            mode1.append(state['D'])
                        elif m == 2:
                            mode2.append(state['E'])
                    prev_A = val
                state[sym] = val
            elif line[0] == 'b':
                bits, sym = line[1:].split()
                state[sym] = int(bits, 2)
    return control, mode0, mode1, mode2

control, mode0, mode1, mode2 = parse_vcd(VCD_PATH)
print("Control:", json.dumps(control, indent=2))
print(f"Samples: mode0={len(mode0)}, mode1={len(mode1)}, mode2={len(mode2)}")

# Solve MODE 0: REF (logical byte) -> BUS (physical byte)
# Fixed bit permutation / XOR, with 11 faulty probe bits.
# For each physical bit j (0..7) of BUS, find logical bit i (0..7) of REF and polarity p (0 or 1)
# such that BUS_j == (REF_i ^ p) for almost all samples.
mapping = {} # phys_bit -> (log_bit, xor_val, mismatches)
for pb in range(8):
    best = None
    for lb in range(8):
        for pol in (0, 1):
            mismatches = sum(1 for ref, bus in mode0 if ((bus >> pb) & 1) != (((ref >> lb) & 1) ^ pol))
            if best is None or mismatches < best[0]:
                best = (mismatches, lb, pol)
    mapping[pb] = best
    print(f"BUS bit {pb} <- REF bit {best[1]} ^ {best[2]} (mismatches={best[0]})")

total_mismatches = sum(v[0] for v in mapping.values())
print("Total mismatches:", total_mismatches)
assert len(set(v[1] for v in mapping.values())) == 8, "Not a bijection!"

def decode_bus(bus_byte):
    ref = 0
    for pb, (_, lb, pol) in mapping.items():
        bit = ((bus_byte >> pb) & 1) ^ pol
        ref |= (bit << lb)
    return ref

# Decode MODE 1
dispatch_bytes = bytes(decode_bus(b) for b in mode1)
print(f"Dispatch len={len(dispatch_bytes)}, crc32={zlib.crc32(dispatch_bytes) & 0xffffffff} (expected {control['anchor_crc32']})")
print("Dispatch raw:", dispatch_bytes)
if (zlib.crc32(dispatch_bytes) & 0xffffffff) == control['anchor_crc32']:
    print("CRC32 MATCH! Dispatch UTF-8:")
    print(dispatch_bytes.decode('utf-8'))

# Extract MODE 2 archive
archive_chunks = [w.to_bytes(32, 'big') for w in mode2]
archive_raw = b''.join(archive_chunks)[:control['archive_bytes']]
print(f"Archive raw len={len(archive_raw)} (expected {control['archive_bytes']})")

records = []
pos = 0
while pos < len(archive_raw):
    ln = struct.unpack('>I', archive_raw[pos:pos+4])[0]
    pos += 4
    records.append(archive_raw[pos:pos+ln])
    pos += ln
print(f"Extracted {len(records)} ciphertext records, pos={pos}/{len(archive_raw)}")

def decrypt_record(domain, seq, prev_utf8, ct):
    seed = domain.encode('ascii') + struct.pack('>I', seq) + prev_utf8.encode('utf-8')
    keystream = hashlib.shake_256(seed).digest(len(ct))
    pt_z = bytes(a ^ b for a, b in zip(ct, keystream))
    return zlib.decompress(pt_z)

def parse_fwr3(blob):
    assert blob[:4] == b'FWR3', f"Bad magic: {blob[:16]}"
    pos = 4
    items = []
    while pos < len(blob):
        tag = blob[pos:pos+4].decode('ascii')
        ln = struct.unpack('>I', blob[pos+4:pos+8])[0]
        data = blob[pos+8:pos+8+ln]
        pos += 8 + ln
        items.append((tag, data))
    return items

rec1_blob = decrypt_record(control['domain'], 1, dispatch_bytes.decode('utf-8'), records[0])
print(f"Record 1 decrypted len={len(rec1_blob)}, magic={rec1_blob[:4]}")
items1 = parse_fwr3(rec1_blob)
for tag, data in items1:
    print(f"--- {tag} ({len(data)} bytes) ---")
    if tag == 'SPEC':
        print(data.decode('utf-8'))
    else:
        print(data[:1000].decode('utf-8'))
