import base64
import csv
import hashlib
import io
import json
import os
import struct
import zlib

CSV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "challenge", "Cordyceps_Census.csv")
SCRATCH = os.path.dirname(os.path.abspath(__file__))
os.makedirs(SCRATCH, exist_ok=True)
CACHE_PATH = os.path.join(SCRATCH, "archive_cache.json")
ANS_PATH = os.path.join(SCRATCH, "answers.json")

def solve_sudoku(grid):
    # grid is 9x9 list of ints 0..9
    g = [list(r) for r in grid]
    rows = [0] * 9
    cols = [0] * 9
    boxes = [0] * 9
    empties = []
    for r in range(9):
        for c in range(9):
            v = g[r][c]
            if v:
                bit = 1 << v
                rows[r] |= bit
                cols[c] |= bit
                boxes[(r // 3) * 3 + (c // 3)] |= bit
            else:
                empties.append((r, c))

    sols = []
    def bt():
        if not empties:
            sols.append([list(r) for r in g])
            return
        # MRV
        best_i = -1
        best_mask = 0
        best_cnt = 10
        for i, (r, c) in enumerate(empties):
            b = (r // 3) * 3 + (c // 3)
            used = rows[r] | cols[c] | boxes[b]
            avail = (~used) & 0x3FE
            cnt = avail.bit_count()
            if cnt == 0:
                return
            if cnt < best_cnt:
                best_cnt = cnt
                best_i = i
                best_mask = avail
                if cnt == 1:
                    break
        r, c = empties.pop(best_i)
        b = (r // 3) * 3 + (c // 3)
        m = best_mask
        while m:
            lsb = m & -m
            v = lsb.bit_length() - 1
            g[r][c] = v
            rows[r] |= lsb
            cols[c] |= lsb
            boxes[b] |= lsb
            bt()
            if len(sols) > 1:
                return
            rows[r] ^= lsb
            cols[c] ^= lsb
            boxes[b] ^= lsb
            g[r][c] = 0
            m ^= lsb
        empties.insert(best_i, (r, c))

    bt()
    assert len(sols) == 1, f"Found {len(sols)} sudoku solutions!"
    return sols[0]

def load_archive():
    if os.path.exists(CACHE_PATH):
        with open(CACHE_PATH) as f:
            d = json.load(f)
        d["records"] = [bytes.fromhex(r) for r in d["records"]]
        return d

    with open(CSV_PATH, "r", newline="") as f:
        rows = list(csv.reader(f))[1:]

    ctrl = None
    grid_rows = {}
    glyphs = {}
    arch_parts = {}
    for typ, idx, val in rows:
        if typ == "control":
            ctrl = json.loads(val)
        elif typ == "grid":
            grid_rows[int(idx)] = [int(ch) for ch in val.strip()]
        elif typ == "glyph":
            glyphs[int(idx)] = json.loads(val)
        elif typ == "archive":
            seq_s, part_s, tot_s = idx.split(":")
            seq, part, tot = int(seq_s), int(part_s), int(tot_s)
            arch_parts.setdefault(seq, {})[part] = (tot, val)

    grid = [grid_rows[i] for i in range(9)]
    solved = solve_sudoku(grid)
    dispatch_chars = []
    for i in sorted(glyphs.keys()):
        r, c, syms = glyphs[i]
        d = solved[r][c]
        dispatch_chars.append(syms[d - 1])
    dispatch = "".join(dispatch_chars)
    print("Solved Sudoku dispatch:", dispatch)

    records = []
    for seq in range(1, ctrl["count"] + 1):
        parts = arch_parts[seq]
        tot = parts[0][0]
        assert len(parts) == tot
        b64 = "".join(parts[p][1] for p in range(tot))
        records.append(base64.b64decode(b64))

    d = {"ctrl": ctrl, "dispatch": dispatch, "records": [r.hex() for r in records]}
    with open(CACHE_PATH, "w") as f:
        json.dump(d, f)
    d["records"] = records
    return d

def decrypt_record(arch, seq_num, prev_utf8):
    ct = arch["records"][seq_num - 1]
    h = hashlib.shake_256()
    h.update(arch["ctrl"]["domain"].encode("ascii"))
    h.update(struct.pack(">I", seq_num))
    h.update(prev_utf8.encode("utf-8"))
    ks = h.digest(len(ct))
    comp = bytes(a ^ b for a, b in zip(ct, ks))
    return zlib.decompress(comp)

def parse_csv_record(raw):
    # Increase field size limit for huge CSV JSON fields
    csv.field_size_limit(100_000_000)
    text = raw.decode("utf-8")
    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    return rows

if __name__ == "__main__":
    arch = load_archive()
    print(f"Loaded {len(arch['records'])} records, lengths[:10]={[len(r) for r in arch['records'][:10]]}")
    raw1 = decrypt_record(arch, 1, arch["dispatch"])
    print(f"Record 1 decrypted! len={len(raw1)}")
    rows1 = parse_csv_record(raw1)
    print(f"Record 1 CSV rows: {len(rows1)}")
    print("Header:", rows1[0])
    for i, r in enumerate(rows1[1:]):
        print(f"--- Row {i} ({len(r)} cols) ---")
        for j, col in enumerate(r):
            print(f"  col[{j}] (len={len(col)}): {col[:300]!r}")
