import json, sys, base64, wave, io, zlib, hashlib
import numpy as np
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(37)

# --- Record 0: Spectrum Card ---
def solve_rec0(data):
    by_name = {f["name"]: f for f in data}
    card = by_name["terminal-card.json"]["json"]
    def load_wav(nm):
        wf = wave.open(io.BytesIO(base64.b64decode(by_name[nm]["base64"])), "rb")
        return wf.getframerate(), np.frombuffer(wf.readframes(wf.getnframes()), dtype="<i2").astype(np.float64)

    sr, tr = load_wav("training.wav")
    sr2, rec = load_wav("recording.wav")
    assert sr == sr2
    tr_syms = card["training_symbols"]
    sym_len = len(tr) // len(tr_syms)
    assert len(tr) == sym_len * len(tr_syms)
    factor = sym_len / card["nominal_training_samples"]

    cands = np.array(card["nominal_frequency_candidates"], dtype=np.float64)
    actual_cands = cands / factor

    def detect_pair(seg):
        t = np.arange(len(seg)) / sr
        basis = np.exp(-2j * np.pi * np.outer(actual_cands, t))
        mags = np.abs(basis @ seg)
        top2 = np.argsort(mags)[-2:]
        f1, f2 = sorted([int(cands[top2[0]]), int(cands[top2[1]])])
        return (f1, f2)

    sym_to_pair = {}
    pair_to_sym = {}
    for i, ch in enumerate(tr_syms):
        pair = detect_pair(tr[i*sym_len : (i+1)*sym_len])
        assert pair not in pair_to_sym, (ch, pair)
        sym_to_pair[ch] = pair
        pair_to_sym[pair] = ch
    print(f"Rec0 mapped {len(sym_to_pair)} distinct tone pairs")

    # Find exact nonzero start and end of recording
    nz = np.where(np.abs(rec) > 100)[0]
    approx_start = int(nz[0])
    approx_end = int(nz[-1]) + 1
    print(f"Rec0 recording active [{approx_start}, {approx_end}), span={approx_end - approx_start}")

    alpha = card["alphabet"]
    alpha_idx = {ch: i for i, ch in enumerate(alpha)}
    sync = card["sync"]
    n_pay = card["payload_symbols"]
    total_syms = len(sync) + n_pay + 7

    # Try all combinations of (delta, short_first, base_mode) and start near approx_start
    found = []
    for delta in card["actual_duration_delta_candidates"]:
        for d0, d1 in [(sym_len, sym_len + delta), (sym_len + delta, sym_len),
                       (sym_len - delta, sym_len), (sym_len, sym_len - delta)]:
            lens = [d0 if (i % 2 == 0) else d1 for i in range(total_syms)]
            tot_len = sum(lens)
            # Check starts where active window fits
            s_lo, s_hi = card["start_interval"]
            # Check start candidates near approx_start and exact tot_len match
            cand_starts = set()
            for st in range(max(s_lo, approx_start - 30), min(s_hi, approx_start + 30) + 1):
                if st + tot_len <= len(rec):
                    cand_starts.add(st)
            if abs((approx_end - approx_start) - tot_len) > 60:
                continue
            for st in sorted(cand_starts):
                # Quick check sync first
                pos = st
                ok_sync = True
                for i in range(len(sync)):
                    seg = rec[pos + 20 : pos + lens[i] - 20]
                    pair = detect_pair(seg)
                    if pair_to_sym.get(pair) != sync[i]:
                        ok_sync = False
                        break
                    pos += lens[i]
                if not ok_sync:
                    continue
                # Decode full stream
                pos = st
                chars = []
                for i in range(total_syms):
                    seg = rec[pos + 20 : pos + lens[i] - 20]
                    pair = detect_pair(seg)
                    ch = pair_to_sym.get(pair)
                    if ch is None:
                        break
                    chars.append(ch)
                    pos += lens[i]
                if len(chars) != total_syms:
                    continue
                msg = "".join(chars[len(sync) : len(sync) + n_pay])
                crc_chars = chars[len(sync) + n_pay :]
                crc_val = 0
                for ch in crc_chars:
                    crc_val = crc_val * 32 + alpha_idx[ch]
                calc_crc = zlib.crc32(msg.encode("ascii")) & 0xffffffff
                if crc_val == calc_crc:
                    print(f"Rec0 VALID! st={st} d0={d0} d1={d1} msg={msg}")
                    found.append(msg)
                    break

    found = sorted(set(found))
    assert len(found) == 1, found
    msg = found[0]
    pairs_str = ",".join(f"{sym_to_pair[ch][0]}/{sym_to_pair[ch][1]}" for ch in alpha)
    ans = f"{msg}|{pairs_str}"
    print("Rec0 ans head:", ans[:100], "...")
    return ans

# --- Record 1: Halfword Machine ---
def apply_op16(name, reg, a, b):
    if name == "XOR":
        reg[a] ^= b
    elif name == "ADD":
        reg[a] = (reg[a] + b) & 0xffff
    elif name == "ROT":
        r = b & 15
        v = reg[a]
        reg[a] = ((v << r) | (v >> (16 - r))) & 0xffff if r else v
    elif name == "SWAP":
        reg[a], reg[b] = reg[b], reg[a]
    elif name == "MIX":
        reg[a] = (reg[a] + reg[b]) & 0xffff
    elif name == "MUL":
        reg[a] = (reg[a] * (2 * b + 1)) & 0xffff
    elif name == "ANDXOR":
        reg[a] ^= (reg[b] & 0xfff0)

def solve_rec1(data):
    j = data[0]["json"]
    R = len(j["terminal"])
    probes = j["probes"]
    prog = j["program"]
    opcodes = sorted(set(ins[0] for ins in prog) | set(ins[0] for _, il, _ in probes for ins in il))
    assert len(opcodes) == 7

    op_names = ["XOR", "ADD", "ROT", "SWAP", "MIX", "MUL", "ANDXOR"]
    possible = {op: set(op_names) for op in opcodes}
    for ins in prog:
        op, a, b = ins
        if b >= R or a == b:
            for nm in ("SWAP", "MIX", "ANDXOR"):
                possible[op].discard(nm)

    for bef, ins, aft in probes:
        for k, (op, a, b) in enumerate(ins):
            others = set()
            for k2, (op2, a2, b2) in enumerate(ins):
                if k2 != k:
                    others.add(a2)
                    if b2 < R: others.add(b2)
            if a not in others and (b >= R or b not in others):
                for nm in list(possible[op]):
                    if nm in ("SWAP", "MIX", "ANDXOR") and (b >= R or a == b):
                        possible[op].discard(nm)
                        continue
                    c = list(bef)
                    apply_op16(nm, c, a, b)
                    if c[a] != aft[a] or (nm == "SWAP" and c[b] != aft[b]):
                        possible[op].discard(nm)

    print("Rec1 possible:", possible)
    found = None
    def dfs(idx, cur_map, used):
        nonlocal found
        if idx == len(opcodes):
            for bef, ins, aft in probes:
                c = list(bef)
                for op, a, b in ins:
                    apply_op16(cur_map[op], c, a, b)
                if c != aft:
                    return
            found = dict(cur_map)
            return
        op = opcodes[idx]
        for nm in possible[op]:
            if nm not in used:
                cur_map[op] = nm
                used.add(nm)
                dfs(idx + 1, cur_map, used)
                used.remove(nm)
                if found: return
    dfs(0, {}, set())
    assert found is not None
    print("Rec1 omap:", found)

    reg = list(j["terminal"])
    for op, a, b in reversed(prog):
        nm = found[op]
        if nm == "XOR":
            reg[a] ^= b
        elif nm == "ADD":
            reg[a] = (reg[a] - b) & 0xffff
        elif nm == "ROT":
            r = b & 15
            v = reg[a]
            reg[a] = ((v >> r) | (v << (16 - r))) & 0xffff if r else v
        elif nm == "SWAP":
            reg[a], reg[b] = reg[b], reg[a]
        elif nm == "MIX":
            assert a != b
            reg[a] = (reg[a] - reg[b]) & 0xffff
        elif nm == "MUL":
            inv = pow(2 * b + 1, -1, 65536)
            reg[a] = (reg[a] * inv) & 0xffff
        elif nm == "ANDXOR":
            assert a != b
            reg[a] ^= (reg[b] & 0xfff0)

    # Forward verify
    chk = list(reg)
    for op, a, b in prog:
        apply_op16(found[op], chk, a, b)
    assert chk == j["terminal"]
    ans = ",".join(map(str, reg))
    print("Rec1 ans:", ans)
    assert hashlib.sha256(ans.encode()).hexdigest() == j["answer_sha256"]
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(37, [a0, a1])
