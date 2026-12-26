import json, sys, base64, struct, zlib
from collections import Counter
import numpy as np
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(11)

# --- Record 0: Quiet Carrier: Overlapping Frames ---
def build_chip_spans(n_chips, base, p):
    # 1-based chip index: every p-th chip has base+1 samples, else base
    starts = np.empty(n_chips + 1, dtype=np.int64)
    starts[0] = 0
    lens = np.full(n_chips, base, dtype=np.int64)
    lens[p-1::p] = base + 1
    np.cumsum(lens, out=starts[1:])
    return starts

def decode_hamming74(bits7):
    # 1-based positions: p1=1, p2=2, d1=3, p4=4, d2=5, d3=6, d4=7
    b = list(bits7)
    s1 = b[0] ^ b[2] ^ b[4] ^ b[6]
    s2 = b[1] ^ b[2] ^ b[5] ^ b[6]
    s4 = b[3] ^ b[4] ^ b[5] ^ b[6]
    syn = s1 | (s2 << 1) | (s4 << 2)
    if syn != 0:
        b[syn - 1] ^= 1
    # data bits MSB-first at positions 3,5,6,7 -> indices 2,4,5,6
    return (b[2] << 3) | (b[4] << 2) | (b[5] << 1) | b[6]

def solve_rec0(data):
    by_name = {f["name"]: f for f in data}
    rx = by_name["receiver.json"]["json"]
    pilot = np.frombuffer(base64.b64decode(by_name["pilot.i16"]["base64"]), dtype="<i2").astype(np.float64)
    cap = np.frombuffer(base64.b64decode(by_name["capture.i16"]["base64"]), dtype="<i2").astype(np.float64)

    # Infer (base, p) from pilot
    best_bp = None
    for base in rx["base_candidates"]:
        for p in rx["extra_period_candidates"]:
            # Generate alternating +1, -1 chips up to len(pilot)
            n_chips = len(pilot) // base + 2
            spans = build_chip_spans(n_chips, base, p)
            # Fit chips within len(pilot)
            k = int(np.searchsorted(spans, len(pilot), side="right")) - 1
            if spans[k] != len(pilot):
                # Also allow partial or exact
                pass
            # Build expected pilot of length len(pilot)
            exp = np.empty(len(pilot), dtype=np.float64)
            pos = 0
            c = 0
            while pos < len(pilot):
                ln = base + (1 if ((c + 1) % p == 0) else 0)
                end = min(len(pilot), pos + ln)
                exp[pos:end] = 1.0 if (c % 2 == 0) else -1.0
                pos = end
                c += 1
            corr = abs(float(np.dot(pilot, exp))) / (np.linalg.norm(pilot) * np.linalg.norm(exp))
            if best_bp is None or corr > best_bp[0]:
                best_bp = (corr, base, p)
    corr, base, p = best_bp
    print(f"Rec0 pilot timing: base={base}, p={p}, corr={corr:.5f}")

    sync_bits = [1 if ch == "1" else -1 for ch in rx["sync"]]
    n_sync = len(sync_bits)
    n_payload_bytes = rx["payload_bytes"]
    n_nibbles = n_payload_bytes * 2
    n_payload_bits = n_nibbles * 7
    total_bits = n_sync + n_payload_bits
    chip_len = len(rx["chip_candidates"][0])
    total_chips = total_bits * chip_len

    spans = build_chip_spans(total_chips, base, p)
    frame_samples = int(spans[-1])
    print(f"Rec0 total_bits={total_bits}, frame_samples={frame_samples}, cap_len={len(cap)}")

    # Prefix sum of capture for O(1) chip integration!
    csum = np.empty(len(cap) + 1, dtype=np.float64)
    csum[0] = 0.0
    np.cumsum(cap, out=csum[1:])

    s_lo, s_hi = rx["start_interval"]
    # Ensure start + frame_samples <= len(cap)
    s_hi = min(s_hi, len(cap) - frame_samples)

    sync_chips_spans = spans[:n_sync * chip_len + 1]
    codes = [np.array(c, dtype=np.float64) for c in rx["chip_candidates"]]
    # Precompute sync chip templates for each code
    sync_tmpls = []
    for code in codes:
        tmpl = np.concatenate([sb * code for sb in sync_bits])
        sync_tmpls.append(tmpl)

    # Search all (start, code_idx) for top sync correlations
    hits = []
    for st in range(s_lo, s_hi + 1):
        # Integrate chips for sync
        chip_sums = csum[st + sync_chips_spans[1:]] - csum[st + sync_chips_spans[:-1]]
        for ci, tmpl in enumerate(sync_tmpls):
            val = float(np.dot(chip_sums, tmpl))
            hits.append((abs(val), 1 if val >= 0 else -1, st, ci))

    hits.sort(reverse=True)
    print("Rec0 top 10 sync hits:", hits[:10])

    # Try decoding top candidates
    found_msgs = set()
    for score, pol, st, ci in hits[:20]:
        code = codes[ci] * pol
        # Despread all bits
        all_chip_sums = csum[st + spans[1:]] - csum[st + spans[:-1]]
        mat = all_chip_sums.reshape((total_bits, chip_len))
        bit_scores = mat @ code
        bits = [1 if v >= 0 else 0 for v in bit_scores]
        # Verify sync
        got_sync = "".join(str(b) for b in bits[:n_sync])
        if got_sync != rx["sync"]:
            continue
        pb = bits[n_sync:]
        # Deinterleave column-major: 7 rows of n_nibbles
        # Try both byte nibble orders (MSB nibble first is standard)
        nibbles = []
        for i in range(n_nibbles):
            cw = [pb[j * n_nibbles + i] for j in range(7)]
            nibbles.append(decode_hamming74(cw))
        raw_bytes = bytes((nibbles[2*k] << 4) | nibbles[2*k + 1] for k in range(n_payload_bytes))
        msg_bytes = raw_bytes[:-4]
        crc_stored = struct.unpack(">I", raw_bytes[-4:])[0]
        crc_calc = zlib.crc32(msg_bytes) & 0xffffffff
        if crc_calc == crc_stored:
            msg = msg_bytes.decode("ascii")
            print(f"Rec0 VALID frame at st={st} ci={ci} pol={pol}: {msg}")
            found_msgs.add(msg)
        else:
            print(f"Rec0 sync ok at st={st} ci={ci} pol={pol}, CRC mismatch (decoy frame): {msg_bytes[:20]}")

    assert len(found_msgs) == 1
    return next(iter(found_msgs))

# --- Record 1: Black Pendulum: Phantom Clock ---
def solve_rec1(data):
    j = data[0]["json"]
    impulses = j["impulses"]
    T = len(impulses)
    xf = j["final_position"]
    vf_lo, vf_hi = j["final_velocity_bounds"]
    x0_lo, x0_hi = j["initial_x_bounds"]
    v0_lo, v0_hi = j["initial_v_bounds"]
    d_lo, d_hi = j["divisors"]
    k_lo, k_hi = j["clock_shifts"]
    gains = j["gain_options"]
    b_lo, b_hi = j["bias_bounds"]
    corrupt_cnt = j["corrupt_count"]
    readings = j["readings"]
    n_read = len(readings)
    r_ticks = [r["tick"] for r in readings]
    r_vals = [r["sensor"] for r in readings]

    # Use C++ for instant exhaustive backward search over all (d, vf)
    import subprocess
    cpp = r'''
#include <bits/stdc++.h>
using namespace std;

static inline long long floordiv(long long a, long long b) {
    long long q = a / b;
    long long r = a % b;
    if (r != 0 && ((r < 0) != (b < 0))) q--;
    return q;
}

int main() {
    int T; cin >> T;
    vector<long long> imp(T);
    for (int i = 0; i < T; i++) cin >> imp[i];
    long long xf, vf_lo, vf_hi, x0_lo, x0_hi, v0_lo, v0_hi, d_lo, d_hi, k_lo, k_hi, b_lo, b_hi;
    cin >> xf >> vf_lo >> vf_hi >> x0_lo >> x0_hi >> v0_lo >> v0_hi >> d_lo >> d_hi >> k_lo >> k_hi >> b_lo >> b_hi;
    int ng, corrupt, nr;
    cin >> ng;
    vector<long long> gains(ng);
    for (int i = 0; i < ng; i++) cin >> gains[i];
    cin >> corrupt >> nr;
    vector<int> rt(nr);
    vector<long long> rv(nr);
    for (int i = 0; i < nr; i++) cin >> rt[i] >> rv[i];

    vector<long long> xs(T);
    int surv = 0;
    for (long long d = d_lo; d <= d_hi; d++) {
        for (long long vf = vf_lo; vf <= vf_hi; vf++) {
            long long x = xf, v = vf;
            for (int t = T - 1; t >= 0; t--) {
                xs[t] = x; // position AFTER update on tick t
                x = x - v;
                v = v - imp[t] + floordiv(x, d);
            }
            if (x < x0_lo || x > x0_hi || v < v0_lo || v > v0_hi) continue;
            surv++;
            for (int k = (int)k_lo; k <= (int)k_hi; k++) {
                for (long long g : gains) {
                    // compute bias for each reading
                    long long bs[64];
                    for (int i = 0; i < nr; i++) {
                        int pt = rt[i] + k;
                        bs[i] = rv[i] - g * xs[pt];
                    }
                    // find mode
                    for (int i = 0; i < nr; i++) {
                        long long b = bs[i];
                        if (b < b_lo || b > b_hi) continue;
                        int cnt = 0;
                        for (int j = 0; j < nr; j++) if (bs[j] == b) cnt++;
                        if (cnt == nr - corrupt) {
                            cout << x << "," << v << "," << d << "," << vf << "," << k << "," << g << "," << b << "|";
                            vector<int> bad;
                            for (int j = 0; j < nr; j++) if (bs[j] != b) bad.push_back(rt[j]);
                            sort(bad.begin(), bad.end());
                            for (size_t j = 0; j < bad.size(); j++) {
                                if (j) cout << ",";
                                cout << bad[j];
                            }
                            cout << "\n";
                            break;
                        }
                    }
                }
            }
        }
    }
    cerr << "Survivors: " << surv << "\n";
    return 0;
}
'''
    cpp_path = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch/pendulum.cpp"
    bin_path = "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch/pendulum"
    open(cpp_path, "w").write(cpp)
    subprocess.run(["g++", "-O3", cpp_path, "-o", bin_path], check=True)
    inp_lines = [
        str(T),
        " ".join(map(str, impulses)),
        f"{xf} {vf_lo} {vf_hi} {x0_lo} {x0_hi} {v0_lo} {v0_hi} {d_lo} {d_hi} {k_lo} {k_hi} {b_lo} {b_hi}",
        str(len(gains)),
        " ".join(map(str, gains)),
        f"{corrupt_cnt} {n_read}",
    ]
    for r in readings:
        inp_lines.append(f"{r['tick']} {r['sensor']}")
    res = subprocess.run([bin_path], input="\n".join(inp_lines), text=True, capture_output=True, check=True)
    print(res.stderr.strip())
    sols = sorted(set(l.strip() for l in res.stdout.strip().splitlines() if l.strip()))
    print("Rec1 sols:", sols)
    assert len(sols) == 1
    return sols[0]

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(11, [a0, a1])
