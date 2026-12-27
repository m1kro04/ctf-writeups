#!/usr/bin/env python3
"""
The Last Witness (Bypass CTF 2026, 250 pts) — End-to-End 8051 Hardware & VCD Solver.

Reads directly from ../challenge/The_Last_Witness.zip and performs:
1. 27C256 EPROM address/data pinout unscrambling (verified against continuity.csv & code-probe.csv).
2. I2C (PCF8574 U6/U7) diode-matrix decoding from scope-1.vcd (inverted SDA) and scope-2.vcd.
3. Adaptive clock-tracking 9-bit UART (Mode 2, sync 0xB7 TB8=1, CRC-16/CCITT) decoding.
4. GF(2) linear elimination (8,192 BBSRAM bits) on 156 unique frames + 62 commit bytes (0x5C),
   filtering out the 7 spoofed CRC-valid duplicate frames per capture -> rank 8,144 / 8,192.
5. Joint CRC-8 + Frame 0xD2 nonlinear checksum resolution of the 12 paired masked bytes (6 pairs).
6. Forward byte-for-byte re-encode verification of all 35 Generation 0 BBSRAM slots (560/560 B)
   and SHA-256 flag computation over the 32 samples (4 complete 8-sample groups) in chronological order.
"""
import bisect
import csv
import hashlib
import io
import os
import struct
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ZIP_PATH = os.path.join(HERE, "..", "challenge", "The_Last_Witness.zip")


def parse_vcd_text(text):
    events, t, in_defs = [], 0, True
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if in_defs:
            if line == "$enddefinitions $end":
                in_defs = False
            continue
        if line.startswith("$"):
            continue
        if line.startswith("#"):
            t = int(line[1:])
        elif line[0] in "01" and len(line) == 2:
            events.append((t, line[1], int(line[0])))
    return events


def decode_i2c_matrix(events, sda_sym, scl_sym, invert_sda=False):
    st_sda, st_scl = 1, 1
    prev_rise = 0
    groups, cur = [], []
    for t, sym, val in events:
        if t == 0 or sym not in (sda_sym, scl_sym):
            continue
        v = (1 - val) if (sym == sda_sym and invert_sda) else val
        if sym == scl_sym and st_scl == 0 and v == 1:
            if cur and t - prev_rise > 30000:
                groups.append(cur)
                cur = []
            cur.append(st_sda)
            prev_rise = t
        if sym == sda_sym:
            st_sda = v
        else:
            st_scl = v
    if cur:
        groups.append(cur)

    matrix = []
    for g in groups:
        byts = []
        for k in range(0, len(g), 9):
            chunk = g[k : k + 9]
            if len(chunk) == 9:
                byts.append((sum(chunk[j] << (7 - j) for j in range(8)), chunk[8]))
        if len(byts) == 2 and byts[0][0] == 0x43:
            matrix.append(byts[1][0])
    assert len(matrix) == 8, f"Expected 8 matrix bytes, got {len(matrix)}: {[hex(x) for x in matrix]}"
    return matrix


def crc16_ccitt(data):
    crc = 0xFFFF
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = (((crc << 1) ^ 0x1021) if (crc & 0x8000) else (crc << 1)) & 0xFFFF
    return crc


def decode_uart9_frames(events, tx_sym, approx_bit_ns):
    wf = [(t, 1 - v) for t, s, v in events if s == tx_sym and t > 0]
    times = [x[0] for x in wf]
    vals = [x[1] for x in wf]

    def sample_at(ts):
        idx = bisect.bisect_right(times, ts) - 1
        return vals[idx] if idx >= 0 else 1

    by_key = {}
    for i in range(len(wf) - 6):
        if wf[i][1] != 0:
            continue
        r0 = wf[i + 1][0] - wf[i][0]
        r1 = wf[i + 2][0] - wf[i + 1][0]
        r2 = wf[i + 3][0] - wf[i + 2][0]
        r3 = wf[i + 4][0] - wf[i + 3][0]
        r4 = wf[i + 5][0] - wf[i + 4][0]
        bit = (r0 + r1 + r2 + r3) / 7.0
        if not (0.6 * approx_bit_ns <= bit <= 1.6 * approx_bit_ns):
            continue
        if not (
            abs(r0 / bit - 1) < 0.3
            and abs(r1 / bit - 3) < 0.4
            and abs(r2 / bit - 1) < 0.3
            and abs(r3 / bit - 2) < 0.35
            and abs(r4 / bit - 1) < 0.3
        ):
            continue
        cur_t = wf[i][0] + 10.2 * bit
        j = i + 5
        pay, ok = [], True
        for _ in range(15):
            while j < len(wf) and (wf[j][0] < cur_t or wf[j][1] != 0):
                j += 1
            if j >= len(wf):
                ok = False
                break
            tb = wf[j][0]
            val = 0
            for k in range(8):
                val |= sample_at(tb + (k + 1.5) * bit) << k
            if sample_at(tb + 9.5 * bit) != 0 or sample_at(tb + 10.5 * bit) != 1:
                ok = False
                break
            pay.append(val)
            cur_t = tb + 10.2 * bit
        if ok:
            pay = bytes(pay)
            if crc16_ccitt(pay[:13]) == (pay[13] | (pay[14] << 8)):
                by_key.setdefault((pay[0], pay[1]), []).append(pay)
    return by_key


def swap_nib(x):
    return ((x & 0xF) << 4) | ((x >> 4) & 0xF)


def rol1(x):
    return ((x << 1) | (x >> 7)) & 0xFF


def crc8_0480(buf13, gen):
    crc = 0xA5
    for b in list(buf13) + [gen]:
        a = b ^ crc
        for _ in range(8):
            hi = (a & 0x80) != 0
            a = (a << 1) & 0xFF
            if hi:
                a ^= 0x07
        crc = a
    return crc


def main():
    with zipfile.ZipFile(ZIP_PATH) as zf:
        rom_raw = zf.read("reader.bin")
        probe_txt = zf.read("code-probe.csv").decode("utf-8")
        vcd1_txt = zf.read("scope-1.vcd").decode("utf-8")
        vcd2_txt = zf.read("scope-2.vcd").decode("utf-8")

    # 1. Unscramble 27C256 EPROM (verified against continuity.csv & code-probe.csv)
    d_map = {0: 4, 1: 2, 2: 7, 3: 0, 4: 6, 5: 1, 6: 5, 7: 3}
    a_map = {0: 3, 1: 8, 2: 0, 3: 1, 4: 4, 5: 11, 6: 6, 7: 2, 8: 5, 9: 9, 10: 12, 11: 7, 12: 13, 13: 10, 14: 14}
    rom = bytearray(32768)
    for a in range(32768):
        ra = 0
        for lb, rb in a_map.items():
            if (a >> lb) & 1:
                ra |= 1 << rb
        rb_val = rom_raw[ra]
        val = 0
        for lb, rbit in d_map.items():
            if (rb_val >> rbit) & 1:
                val |= 1 << lb
        rom[a] = val
    rom = bytes(rom)

    for row in list(csv.reader(io.StringIO(probe_txt)))[1:]:
        addr, exp = int(row[0], 16), int(row[1], 16)
        assert rom[addr] == exp, f"Probe mismatch at 0x{addr:04x}"
    assert rom[:3] == b"\x02\x01\x00" and rom[0x0B:0x0E] == b"\x02\x02\x00"
    print("[1] 27C256 EPROM unscrambled & verified against all 10 code-probe entries.")

    a2200 = list(struct.unpack("<12H", rom[0x2200:0x2218]))
    a2240_m0 = set(struct.unpack("<3H", rom[0x2240:0x2246]))
    a2240_m1 = set(struct.unpack("<3H", rom[0x2246:0x224C]))
    pair_map = {}
    for k in range(6):
        pa, pb = a2200[2 * k], a2200[2 * k + 1]
        pair_map[pa] = (pa, pb)
        pair_map[pb] = (pa, pb)

    # 2. Parse both VCD captures (I2C diode matrices + drifted 9-bit UART frames)
    ev1 = parse_vcd_text(vcd1_txt)
    ev2 = parse_vcd_text(vcd2_txt)
    m1 = decode_i2c_matrix(ev1, sda_sym="c", scl_sym="b", invert_sda=True)
    m2 = decode_i2c_matrix(ev2, sda_sym="a", scl_sym="c", invert_sda=False)
    print(f"[2] Decoded I2C matrices: M1={[hex(x) for x in m1]}, M2={[hex(x) for x in m2]}")

    b1 = decode_uart9_frames(ev1, tx_sym="a", approx_bit_ns=5333)
    b2 = decode_uart9_frames(ev2, tx_sym="b", approx_bit_ns=2667)
    print(f"[3] Decoded UART9 frames: scope-1={sum(len(v) for v in b1.values())}, scope-2={sum(len(v) for v in b2.values())}")

    # 3. Build GF(2) equations over all 8,192 bits of 1 KB BBSRAM (0x3000..0x33FF)
    def frame_eqs(m_vec, tbl_base, zero_set, fr):
        step = fr[1]
        dp = tbl_base
        out = []
        for j in range(8):
            out_byte = fr[3 + j]
            row_masks = [0] * 8
            for _ in range(3):
                c0, c1, i2, i3, c4, c5 = rom[dp : dp + 6]
                dp += 6
                r5 = ((c0 * step + c1) & 0xFF) ^ m_vec[i2]
                blk = (swap_nib(m_vec[i3]) + r5) & 0x7F
                addr = 0x3000 + blk * 8 + c4
                rot = (c5 + step) & 7
                if addr in zero_set:
                    continue
                if addr in pair_map:
                    pa, pb = pair_map[addr]
                    oa, ob = pa - 0x3000, pb - 0x3000
                    for b in range(8):
                        u = (b - rot) & 7
                        row_masks[b] ^= (1 << (oa * 8 + u)) ^ (1 << (ob * 8 + ((u - 1) & 7)))
                else:
                    oa = addr - 0x3000
                    for b in range(8):
                        u = (b - rot) & 7
                        row_masks[b] ^= 1 << (oa * 8 + u)
            for b in range(8):
                out.append(row_masks[b] | (((out_byte >> b) & 1) << 8192))
        return out

    mask_all = (1 << 8192) - 1

    def reduce_row(row, pivots):
        while True:
            m = row & mask_all
            if m == 0:
                return row
            lsb = (m & -m).bit_length() - 1
            if lsb in pivots:
                row ^= pivots[lsb]
            else:
                return row

    pivots = {}
    for m_vec, bdict, ftype, tbl_base, zero_set in [
        (m1, b1, 0x73, 0x2000, a2240_m0),
        (m2, b2, 0xB6, 0x2090, a2240_m1),
    ]:
        for (ft, step), lst in sorted(bdict.items()):
            if ft != ftype or len(lst) != 1:
                continue
            for row in frame_eqs(m_vec, tbl_base, zero_set, lst[0]):
                r = reduce_row(row, pivots)
                m = r & mask_all
                assert m != 0 or ((r >> 8192) & 1) == 0
                if m != 0:
                    pivots[(m & -m).bit_length() - 1] = r

    # Incorporate 62 known 0x5C commit bytes from Frame 0x4A bitmap
    fr4a = b1[(0x4A, 0xFF)][0]
    for bi in range(8):
        bv = fr4a[3 + bi]
        for bit in range(8):
            slot = bi * 8 + bit
            if (bv >> (7 - bit)) & 1:
                off = slot * 16 + 6
                for b in range(8):
                    row = (1 << (off * 8 + b)) | (((0x5C >> b) & 1) << 8192)
                    r = reduce_row(row, pivots)
                    m = r & mask_all
                    assert m != 0 or ((r >> 8192) & 1) == 0
                    if m != 0:
                        pivots[(m & -m).bit_length() - 1] = r

    # Filter the 14 duplicate frame pairs (7 per capture) by GF(2) consistency
    for m_vec, bdict, ftype, tbl_base, zero_set in [
        (m1, b1, 0x73, 0x2000, a2240_m0),
        (m2, b2, 0xB6, 0x2090, a2240_m1),
    ]:
        for (ft, step), lst in sorted(bdict.items()):
            if ft != ftype or len(lst) <= 1:
                continue
            good = []
            for fr in lst:
                tmp = dict(pivots)
                ok = True
                for row in frame_eqs(m_vec, tbl_base, zero_set, fr):
                    r = reduce_row(row, tmp)
                    m = r & mask_all
                    if m == 0:
                        if (r >> 8192) & 1:
                            ok = False
                            break
                    else:
                        tmp[(m & -m).bit_length() - 1] = r
                if ok:
                    good.append(tmp)
            assert len(good) == 1
            pivots = good[0]

    assert len(pivots) == 8144
    print(f"[4] GF(2) rank={len(pivots)}/8192 (0 contradictions; 14 spoofed duplicates rejected).")

    # Back-substitute to RREF
    for p in sorted(pivots.keys(), reverse=True):
        row = pivots[p]
        m = (row & mask_all) ^ (1 << p)
        while m:
            bit = (m & -m).bit_length() - 1
            if bit in pivots:
                row ^= pivots[bit]
                m = (row & mask_all) ^ (1 << p)
            else:
                m ^= 1 << bit
        pivots[p] = row

    mem = [None] * 1024
    for off in range(1024):
        val, ok = 0, True
        for b in range(8):
            bid = off * 8 + b
            if bid in pivots and (pivots[bid] & mask_all) == (1 << bid):
                val |= ((pivots[bid] >> 8192) & 1) << b
            else:
                ok = False
                break
        if ok:
            mem[off] = val
    assert sum(x is not None for x in mem) == 1012

    # Extract linear pair invariants V[k] = mem[pa] ^ ROL1(mem[pb])
    V = []
    for k in range(6):
        pa, pb = a2200[2 * k], a2200[2 * k + 1]
        oa, ob = pa - 0x3000, pb - 0x3000
        vk = 0
        for u in range(8):
            q = (1 << (oa * 8 + u)) | (1 << (ob * 8 + ((u - 1) & 7)))
            r = reduce_row(q, pivots)
            assert (r & mask_all) == 0
            vk |= ((r >> 8192) & 1) << u
        V.append(vk)

    # 4. Resolve the 12 paired bytes via Slot CRC-8 + Frame 0xD2
    P = list(rom[0x16A0:0x16B0])
    SBOX = list(rom[0x1700:0x1800])
    INV_SBOX = [0] * 256
    for i, v in enumerate(SBOX):
        INV_SBOX[v] = i

    def invert_adc_channel(enc_lo, enc_hi, ser_lo, ser_hi, ch):
        r4 = (ch * 0x11) & 0xFF
        t1 = (INV_SBOX[enc_lo] - r4) & 0xFF
        c = 1 if (t1 + r4) >= 256 else 0
        d_lo = (t1 - ser_lo) & 0xFF
        d_hi = ((INV_SBOX[enc_hi] - r4 - c) & 0xFF) ^ enc_lo ^ ser_hi
        return d_lo | (d_hi << 8)

    def read_slot(slot, arr):
        raw = [arr[slot * 16 + P[k]] for k in range(16)]
        ser = raw[1] | (raw[2] << 8)
        t1 = raw[12] | (raw[13] << 8)
        return {"slot": slot, "commit": raw[0], "serial": ser, "flag": raw[3], "raw": raw, "t1": t1, "crc8": raw[14], "gen": raw[15]}

    slots_by_ser = {}
    for slot in range(64):
        s = read_slot(slot, mem)
        if s["commit"] == 0x5C and s["gen"] == 0:
            slots_by_ser[s["serial"]] = s

    prev_before = {}
    for grp_start, target_ser in [(65528, 65535), (0, 7), (8, 15)]:
        prev_adc = [0, 0, 0, 0]
        for k in range(7):
            s = slots_by_ser[grp_start + k]
            r, ser = s["raw"], s["serial"]
            cur = [(prev_adc[ch] + invert_adc_channel(r[4 + 2 * ch], r[5 + 2 * ch], ser & 0xFF, ser >> 8, ch)) & 0xFFFF for ch in range(4)]
            assert crc8_0480(struct.pack("<HB4HH", ser, s["flag"], *cur, s["t1"]), 0) == s["crc8"]
            prev_adc = cur
        prev_before[target_ser] = prev_adc

    def find_slot_cands(ser, ch_a, va, ch_b, vb):
        s, prev = slots_by_ser[ser], prev_before[ser]
        r, ser_lo, ser_hi = s["raw"], ser & 0xFF, ser >> 8
        adc_base = [0, 0, 0, 0]
        for ch in range(4):
            if ch not in (ch_a, ch_b):
                adc_base[ch] = (prev[ch] + invert_adc_channel(r[4 + 2 * ch], r[5 + 2 * ch], ser_lo, ser_hi, ch)) & 0xFFFF
        vals_a = [(va ^ rol1(hi), hi, (prev[ch_a] + invert_adc_channel(va ^ rol1(hi), hi, ser_lo, ser_hi, ch_a)) & 0xFFFF) for hi in range(256)]
        vals_b = [(vb ^ rol1(hi), hi, (prev[ch_b] + invert_adc_channel(vb ^ rol1(hi), hi, ser_lo, ser_hi, ch_b)) & 0xFFFF) for hi in range(256)]
        out = []
        for ma_lo, ma_hi, adca in vals_a:
            adc_base[ch_a] = adca
            for mb_lo, mb_hi, adcb in vals_b:
                adc_base[ch_b] = adcb
                if crc8_0480(struct.pack("<HB4HH", ser, s["flag"], *adc_base, s["t1"]), 0) == s["crc8"]:
                    out.append((ma_lo, ma_hi, mb_lo, mb_hi))
        return out

    c_36 = find_slot_cands(65535, 0, V[0], 2, V[1])
    c_1e = find_slot_cands(7, 1, V[2], 3, V[3])
    c_06 = find_slot_cands(15, 0, V[4], 3, V[5])

    t34, t35, t36, t37, t38, t39 = b1[(0xD2, 0xFE)][0][3:9]

    def check_d2(lo1, hi1, lo2, hi2, lo3, hi3, lo4, hi4, exp_a, exp_b):
        s1 = (lo1 | (hi1 << 8)) + (lo2 | (hi2 << 8))
        r5, r6, r7 = s1 & 0xFF, (s1 >> 8) & 0xFF, (s1 >> 16) & 1
        if (rol1(r6) ^ r5) != exp_a:
            return False
        s2 = (lo3 | (hi3 << 8)) + (lo4 | (hi4 << 8)) + r7
        r5b, r6b, c2 = s2 & 0xFF, (s2 >> 8) & 0xFF, (s2 >> 16) & 1
        return (((c2 << 5) + (r7 << 4) + ((r5b ^ r6b) & 0x0F)) & 0xFF) == exp_b

    sols = []
    for m0, m1, m2, m3 in c_36:
        for m4, m5, m6, m7 in c_1e:
            if not check_d2(m0, m1, m6, m7, m2, m3, m4, m5, t34, t35):
                continue
            for m8, m9, m10, m11 in c_06:
                if check_d2(m4, m5, m10, m11, m6, m7, m8, m9, t36, t37) and check_d2(m8, m9, m2, m3, m10, m11, m0, m1, t38, t39):
                    sols.append([m0, m1, m2, m3, m4, m5, m6, m7, m8, m9, m10, m11])
    assert len(sols) == 1
    for addr, val in zip(a2200, sols[0]):
        mem[addr - 0x3000] = val
    print(f"[5] Solved 12 paired bytes uniquely via CRC-8 + Frame 0xD2: {[hex(x) for x in sols[0]]}")

    # 5. Forward re-encode check on all 35 Gen 0 slots + compute SHA-256 flag over 32 samples (4 complete groups)
    def forward_encode(ser, adcs, prev_adcs, t1, gen):
        flag = 0x80 if (ser & 7) == 0 else (ser & 7)
        if flag == 0x80:
            prev_adcs = [0, 0, 0, 0]
        c8 = crc8_0480(struct.pack("<HB4HH", ser, flag, *adcs, t1), gen)
        enc = bytearray()
        for ch in range(4):
            diff = (adcs[ch] - prev_adcs[ch]) & 0xFFFF
            d_lo, d_hi, r4 = diff & 0xFF, diff >> 8, (ch * 0x11) & 0xFF
            s = ((d_lo + (ser & 0xFF)) & 0xFF) + r4
            enc_lo = SBOX[s & 0xFF]
            enc_hi = SBOX[((d_hi ^ enc_lo ^ (ser >> 8)) + r4 + (1 if s >= 256 else 0)) & 0xFF]
            enc.extend([enc_lo, enc_hi])
        rec16 = bytes([0x5C, ser & 0xFF, ser >> 8, flag]) + bytes(enc) + struct.pack("<HBB", t1, c8, gen)
        slot_bytes = [0] * 16
        for k in range(16):
            slot_bytes[P[k]] = rec16[k]
        return slot_bytes, list(adcs)

    stream = bytearray()
    for grp_start, length, include in [(65528, 8, True), (0, 8, True), (8, 8, True), (16, 8, True), (24, 3, False)]:
        prev = [0, 0, 0, 0]
        for k in range(length):
            ser = (grp_start + k) & 0xFFFF
            sl = ((ser & 0xFF) * 0x1D + 0x13) & 0x3F
            raw = [mem[sl * 16 + P[j]] for j in range(16)]
            t1 = raw[12] | (raw[13] << 8)
            cur = [(prev[ch] + invert_adc_channel(raw[4 + 2 * ch], raw[5 + 2 * ch], ser & 0xFF, ser >> 8, ch)) & 0xFFFF for ch in range(4)]
            re_slot, prev = forward_encode(ser, cur, prev, t1, 0)
            assert re_slot == mem[sl * 16 : sl * 16 + 16]
            if include:
                stream.extend(struct.pack("<6H", ser, cur[0], cur[1], cur[2], cur[3], t1))

    digest = hashlib.sha256(stream).hexdigest()
    print(f"[6] Verified all 35/35 Gen 0 slots byte-for-byte (560/560 B); stream={len(stream)} B ({len(stream)//12} samples).")
    print(f"FLAG: BYPASS_CTF{{{digest}}}")


if __name__ == "__main__":
    main()
