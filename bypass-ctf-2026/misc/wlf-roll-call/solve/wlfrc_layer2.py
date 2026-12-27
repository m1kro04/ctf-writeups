#!/usr/bin/env python3
"""
WLF Roll Call (Bypass CTF 2026, 150 pts) — Full Layer 1 Verification + Layer 2 Solver.
"""
import base64
import csv
import hashlib
import io
import json
import os
import struct
import sys
import zlib

csv.field_size_limit(100_000_000)

HERE = os.path.dirname(os.path.abspath(__file__))
ANS_PATH = os.path.join(HERE, "layer2_answers.json")
EVENT_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))

sys.path.insert(0, HERE)
import helper

sys.path.insert(0, os.path.join(EVENT_ROOT, "misc", "cordyceps-census", "solve"))
import cc_solvers

sys.path.insert(0, os.path.join(EVENT_ROOT, "steganography", "dead-air-hymn", "solve"))
import dah_solver

sys.path.insert(0, os.path.join(EVENT_ROOT, "forensics", "fedra-blackout-logs", "solve"))
import fbl_runner


def solve_sudoku(grid):
    g = [list(r) for r in grid]
    rows, cols, boxes, empties = [0] * 9, [0] * 9, [0] * 9, []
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
        best_i, best_mask, best_cnt = -1, 0, 10
        for i, (r, c) in enumerate(empties):
            b = (r // 3) * 3 + (c // 3)
            avail = (~(rows[r] | cols[c] | boxes[b])) & 0x3FE
            cnt = avail.bit_count()
            if cnt == 0:
                return
            if cnt < best_cnt:
                best_cnt, best_i, best_mask = cnt, i, avail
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
    assert len(sols) == 1
    return sols[0]


def load_archive():
    tok, meta, chunks = helper.verify_layer1_and_get_token()
    print(f"Layer 1 (C01..C35) verified -> Page 36 token: {tok}")
    raw_csv = helper.unpack_archive_bytes(tok, meta, chunks).decode("utf-8")
    rows = list(csv.reader(io.StringIO(raw_csv)))[1:]

    ctrl, grid_rows, glyphs, arch_parts = None, {}, {}, {}
    for typ, idx, val in rows:
        if typ == "control":
            ctrl = json.loads(val)
        elif typ == "grid":
            grid_rows[int(idx)] = [int(ch) for ch in val.strip()]
        elif typ == "glyph":
            glyphs[int(idx)] = json.loads(val)
        elif typ == "archive":
            seq_s, part_s, tot_s = idx.split(":")
            arch_parts.setdefault(int(seq_s), {})[int(part_s)] = (int(tot_s), val)

    solved = solve_sudoku([grid_rows[i] for i in range(9)])
    dispatch = "".join(glyphs[i][2][solved[glyphs[i][0]][glyphs[i][1]] - 1] for i in sorted(glyphs))
    print("Solved Sudoku dispatch:", dispatch)

    records = []
    for seq in range(1, ctrl["count"] + 1):
        parts = arch_parts[seq]
        tot = parts[0][0]
        assert len(parts) == tot
        records.append(base64.b64decode("".join(parts[p][1] for p in range(tot))))
    return {"ctrl": ctrl, "dispatch": dispatch, "records": records}


def decrypt_record(arch, seq_num, prev_utf8):
    ct = arch["records"][seq_num - 1]
    h = hashlib.shake_256()
    h.update(arch["ctrl"]["domain"].encode("ascii"))
    h.update(struct.pack(">I", seq_num))
    h.update(prev_utf8.encode("utf-8"))
    ks = h.digest(len(ct))
    return zlib.decompress(bytes(a ^ b for a, b in zip(ct, ks)))


def solve_one(name, spec, obs):
    raw_files = {}
    for o in obs:
        if "base64" in o:
            raw_files[o["name"]] = base64.b64decode(o["base64"])
        elif "json" in o:
            raw_files[o["name"]] = json.dumps(o["json"]).encode("utf-8")
        elif "text" in o:
            raw_files[o["name"]] = o["text"].encode("utf-8")
    if name in fbl_runner.LOCAL_SOLVERS:
        return fbl_runner.LOCAL_SOLVERS[name](spec, obs, raw_files)
    if name in cc_solvers.SOLVERS:
        return cc_solvers.SOLVERS[name](spec, obs)
    if name in dah_solver.SOLVERS:
        return dah_solver.SOLVERS[name]({"record": name, "specification": spec, "observations": obs})
    return None


def main():
    arch = load_archive()
    total = arch["ctrl"]["count"]
    use_cache = "--no-cache" not in sys.argv
    answers = json.load(open(ANS_PATH)) if (use_cache and os.path.exists(ANS_PATH)) else {}

    prev = arch["dispatch"]
    for seq in range(1, total + 1):
        raw = decrypt_record(arch, seq, prev)
        if seq == total:
            print(f"\n================ TERMINAL RECORD {seq} ================")
            print("FLAG:", raw.decode("utf-8"))
            return

        rows = list(csv.reader(io.StringIO(raw.decode("utf-8"))))
        names = [r[1] for r in rows[1:]]
        if str(seq) in answers:
            print(f"Record {seq:02d} [CACHED OK]: {names}")
            prev = answers[str(seq)]
            continue

        print(f"Record {seq:02d}: {names}", flush=True)
        p_answers = []
        for idx, name, spec, obs_str in rows[1:]:
            ans = solve_one(name, spec, json.loads(obs_str))
            assert ans is not None, f"Unimplemented solver: {name}"
            p_answers.append(ans)
        full_ans = "\n".join(p_answers)
        decrypt_record(arch, seq + 1, full_ans)
        answers[str(seq)] = full_ans
        prev = full_ans


if __name__ == "__main__":
    main()
