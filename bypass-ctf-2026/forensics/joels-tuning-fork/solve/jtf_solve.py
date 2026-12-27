import json, os, sys, time
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "hardware", "feral-circuit", "solve")))
from jtf_harness import load_wav_and_cfg, recover_token, decrypt_page, SCRATCH
import solve as fc_solve

STATE_PATH = os.path.join(SCRATCH, "jtf_state.json")

# Map distinctive substrings of descriptions to solver names in fc_solve.SOLVERS
DESC_MATCHERS = [
    ("Two overlapping fictional spread-spectrum frames", "Quiet Carrier: Overlapping Frames"),
    ("A differential stereo receiver captured a reference pilot", "Phantom Choir: Detuned Pilot"),
    ("Forty-nine original raster tesserae form a 7-by-7 mural", "Mosaic of Salt: Damaged Tesserae"),
    ("Two fictional storage media surrendered anonymous halves", "Last Logbook: Anonymous Media"),
    ("The textile codec applied a cyclic Burrows", "Textile Codec"),
    ("An offline finite-state encoder emits one byte per input symbol", "State Echo"),
    ("A Hamming(7,4) code places even-parity bits", "Sheared Codebook"),
    ("A reversible one-dimensional binary cellular process", "Reversible Loom"),
    ("A fictional dual-tone terminal uses an unknown one-to-one mapping", "Spectrum Card"),
    ("A fictional inscription alphabet uses distinct variable-length strings", "Unglossed Register"),
    ("A fictional six-channel encoder works over the field on the calibration card", "Prism Matrix"),
    ("A fictional language has three surface words per utterance", "Sable Grammar: Fractured Dialects"),
    ("A fictional incident register preserves partial precedence", "Causal Order"),
    ("A fictional mesh records directed phase differences", "Phase Mesh"),
    ("Fourteen tasks must be performed by seven fictional crews", "Red Dispatch: Shared Rig"),
    ("The fictional reversible VM has 20 byte registers", "Clockwork Oracle: Scrambled Register Bus"),
    ("The arithmetic bench lost its modulus register", "Field of Mirrors"),
    ("Align two fictional telemetry symbol sequences", "Sequence Alignment"),
    ("Seven fictional recorder clocks implement", "Drift Register"),
    ("A fictional parser uses weighted binary rules", "Weighted Syntax"),
    ("Navigate from S to X, starting at time zero", "Locked Circuit: Clockwork Labyrinth"),
    ("Anonymous exact two-dimensional detections contain fictional objects", "Trajectory Forge"),
    ("A fictional rack stored independent polynomial-coded stripes", "Stripe Morgue"),
    ("Four shuffled plate pairs contain differential marks", "Glass Orchard: False Plates"),
    ("A fictional modular clock bank records the same nonnegative integer", "Residue Chronicle"),
    ("Move exactly the specified number of integral units", "Reservoir Relay"),
    ("Five local 3-D survey frames have signed axis permutations", "Relative Datum"),
    ("A rectangular plate with missing cells was assembled", "Polyform Foundry"),
    ("Two fictional payment exports use different transaction identifiers", "Copper Ledger: Split Settlement"),
    ("The sender used canonical Huffman coding", "Broken Telegraph: Lost Codebook"),
    ("A fictional binary encoder maps twenty input bits", "Binary Lattice"),
    ("The instrument follows exact fixed-point mechanics", "Black Pendulum: Phantom Clock"),
    ("A fictional convolutional encoder starts each experiment", "Trellis Echo"),
    ("Reconstruct a 24-by-24 nonogram", "Ivory Mosaic: Missing Runs"),
    ("An 8-by-8 grid uses every digit 1 through 8", "Cipher Cages"),
    ("A fictional inventory records two exact integer measurements", "Twofold Inventory"),
    ("Each damaged inscription had fixed original length", "Scarred Inscription"),
    ("A fictional eight-bit permutation implements eight Boolean output functions", "Nonlinear Parity"),
    ("Two unrelated degree-seven polynomials were evaluated", "Parity Cathedral: Twin Choirs"),
    ("A fictional transit network's gate schedule file was lost", "Blackout Timetable"),
    ("A monitoring decoder assigns one hidden state per observation", "Latent Channel"),
    ("A fictional hierarchical branching structure produces an ultrametric", "Hidden Dendrite"),
    ("A fictional discrete filter adds an unknown constant bias", "Resonance Kernel"),
    ("A fictional detector grid uses integer cell values zero through three", "Projection Calc"),
    ("Visit fifteen fictional inspection points exactly once", "Single-Pass Itinerary"),
    ("The archive directory was lost, leaving anonymous binary block fragments", "Archive of Echoes: Broken Directory"),
    ("Two fictional instruments share an affine integer model", "Ghost Instrument: Coupled Sensors"),
    ("Place eleven fictional instruments bijectively", "Coupled Placement"),
    ("Each independent experiment starts with eleven exact seed values", "Frozen Recurrence"),
    ("The fictional reversible VM stores instructions as a three-byte record", "Packed Oracle"),
    ("Physical opcode map unknown", "Halfword Machine"),
    ("Each physical opcode denotes one of modulus", "Predicate Machine"),
    ("Each 64-sample block contains one or two indicated positive frequency bins", "Quadrature Watermark"),
    ("Assign every fictional transmitter a channel", "Interference Spectrum"),
    ("Five fictional jobs have three ordered operations", "Factory Interlock"),
    ("Ten fictional attendees occupy distinct linear slots", "Fragmented Seating"),
    ("One unknown bit permutation and XOR mask map logical bytes", "Eight-Lane Stegogram"),
    ("A fictional postfix calculator uses unsigned eight-bit values", "Postfix Scriptorium"),
    ("A fictional optical channel emits a rational function", "Rational Refraction"),
    ("A monic degree-nine polynomial over F257", "Split Codeword"),
    ("One invertible fractional-linear map over F257", "Projective Alphabet"),
    ("A fictional compressor recursively subdivides", "Fractional Press"),
    ("Select a subset of fictional items", "Threefold Budget"),
    ("Physical four-byte instructions reorder logical opcode", "Physical Instruction Bus"),
    ("Each original row has six data bytes and bytewise XOR", "Masked Parity Volume"),
    ("Every letter denotes an unknown affine bijection", "Serial Operators"),
    ("Each row lists state,input,output,next-state", "State Bus"),
    ("Each letter updates one unknown cell i by adding", "Noncommuting Operations"),
    ("Every seven-symbol block is substituted via the same unknown bijection", "Column Cipher"),
    ("Partition the fictional graph's vertices into two sets", "Balanced Severance"),
    ("A fictional instrument has an integer intercept", "Interaction Ghost"),
    ("A damaged binary detector image has sixty-three missing cells", "Unwritten Parities"),
    ("An unknown unweighted undirected network with no self-loops", "Network Projection"),
    ("Two anonymous fictional registries describe the same", "Matching Vault"),
    ("All sequences restart with the same unknown IV", "Feedback Alphabet"),
    ("Every output bit is one distinct input bit XOR one unknown common linear parity", "Parity-Coupled Permutation"),
    ("The bases supply least-significant-first mixed-radix digits", "Mixed Radix"),
    ("One unknown modular linear state update", "Feedback Cell"),
    ("The same unknown invertible affine map over F257", "Composite Register"),
    ("Every row supplies a linear congruence", "Congruence Matrix"),
    ("Fixed unknown nonzero a, b and restart S over F257", "Carry Cipher"),
    ("A fixed unknown invertible affine map operates over GF(2^8)", "Extension Field Bus"),
    ("Position fields are x", "Numbered Shares"),
    ("Each record gives its global starting index and cyclic left rotation", "Overlapping Export"),
    ("An eight-bit word is split into nibbles L,R", "Two Half-Rounds"),
    ("A 34-bit vector with exactly 15 set bits", "Subset Transcript"),
    ("The permutation is a single cycle of 43 labels", "Adjacent Powers"),
    ("An exact monic degree-nine polynomial splits", "Root Register"),
    ("Row records contain y, exported pixels", "Serpentine Film"),
    ("Every i,j,c updates integer cell i by adding c times the square", "Integer Lifts"),
    ("Each channel has an unknown odd exponent", "Exponent Ledger"),
    ("A fixed bit permutation and XOR mask act on each 32-bit cell", "Rotated Bit Bus"),
    ("Output bit i is input bit i XOR a constant", "Triangular Function"),
    ("One unknown invertible circular-convolution kernel", "Circular Multiplication"),
]

# Extra custom solvers specific to Joel's Tuning Fork if any new types appear
def solve_serial_lanes(spec, data):
    import base64, hashlib, re
    from collections import Counter
    by_name = {f["name"]: f for f in data}
    card = by_name["card.json"]["json"]
    W = card["width"]
    size = card["size"]
    faults = card["faults"]
    exp_sha = card["archive_sha256"]
    cal = [(bytes.fromhex(a), bytes.fromhex(b)) for a, b in card["calibration"]]

    perm = []
    masks = []
    for e in range(W):
        best = None
        for src in range(W):
            cnt = Counter(em[e] ^ orig[src] for orig, em in cal)
            m, votes = cnt.most_common(1)[0]
            if best is None or votes > best[0]:
                best = (votes, src, m)
        perm.append(best[1])
        masks.append(best[2])
    assert len(set(perm)) == W
    bad = sum(1 for orig, em in cal if any((em[e] ^ masks[e]) != orig[perm[e]] for e in range(W)))
    assert bad == faults, f"Bad cal count {bad} != {faults}"

    lanes = [base64.b64decode(by_name[f"lanes/{e}.bin"]["base64"]) for e in range(W)]
    n_words = len(lanes[0])
    out = bytearray()
    for wi in range(n_words):
        word = [0] * W
        for e in range(W):
            word[perm[e]] = lanes[e][wi] ^ masks[e]
        out.extend(word)
    assert all(b == 0 for b in out[size:])
    stream = bytes(out[:size])
    assert hashlib.sha256(stream).hexdigest() == exp_sha
    m = re.search(r'the (\d+) ASCII bytes at zero-based offset (\d+)', spec)
    length, offset = (int(m.group(1)), int(m.group(2))) if m else (48, 256)
    return stream[offset : offset + length].decode("ascii")

def solve_permuted_base32(spec, data):
    import base64, hashlib, zlib, re
    by_name = {f["name"]: f for f in data}
    card = by_name["card.json"]["json"]
    recs = by_name["records.json"]["json"]
    exp_sha = card["archive_sha256"]
    size = card["size"]

    # Recover rendered -> canonical base32 character bijection
    rend_to_can = {}
    for ex in card["examples"]:
        std = base64.b32encode(bytes.fromhex(ex["raw"])).decode("ascii").rstrip("=")
        enc = ex["encoded"]
        assert len(std) == len(enc)
        for c_std, c_enc in zip(std, enc):
            if c_enc in rend_to_can:
                assert rend_to_can[c_enc] == c_std
            else:
                rend_to_can[c_enc] = c_std

    # Filter CRC-valid records
    valid = {}
    for r in recs:
        content = r["content"]
        if (zlib.crc32(content.encode("ascii")) & 0xffffffff) == r["crc32"]:
            idx = r["order"]
            if idx in valid:
                assert valid[idx] == content
            else:
                valid[idx] = content

    joined = "".join(valid[i] for i in sorted(valid.keys()))
    std_str = "".join(rend_to_can[ch] for ch in joined)
    pad = (-len(std_str)) % 8
    stream = base64.b32decode(std_str + "=" * pad)
    assert len(stream) == size, f"Len {len(stream)} != {size}"
    assert hashlib.sha256(stream).hexdigest() == exp_sha
    m = re.search(r'the (\d+) ASCII bytes at zero-based offset (\d+)', spec)
    length, offset = (int(m.group(1)), int(m.group(2))) if m else (48, 256)
    return stream[offset : offset + length].decode("ascii")

def solve_dqpsk(spec, data):
    import hashlib, numpy as np
    from collections import Counter
    j = data[0]["json"]
    bs = j["block_samples"]
    fbin = j["bin"]
    ptxt = j["pilot_text"]
    pilot = np.array(j["pilot"], dtype=float)
    target = np.array(j["target"], dtype=float)
    ans_sha = j.get("answer_sha256")

    def get_phases(sig):
        n_blk = len(sig) // bs
        assert n_blk * bs == len(sig)
        zs = [np.fft.rfft(sig[i * bs : (i + 1) * bs])[fbin] for i in range(n_blk)]
        # Quarter-turn phase increments between consecutive blocks
        incs = []
        for i in range(1, n_blk):
            dphi = np.angle(zs[i] * np.conj(zs[i - 1]))
            q = int(np.round(dphi / (np.pi / 2.0))) % 4
            incs.append(q)
        return incs

    p_incs = get_phases(pilot)
    # Check if pilot has reference block at start (len == len(ptxt)+1) or not
    if len(p_incs) == len(ptxt):
        pairs = list(zip(p_incs, [int(c) for c in ptxt]))
    elif len(p_incs) == len(ptxt) - 1:
        pairs = list(zip(p_incs, [int(c) for c in ptxt[1:]]))
    else:
        raise ValueError(f"Unexpected pilot len {len(p_incs)} vs {len(ptxt)}")

    q_to_sym = {}
    for q in range(4):
        votes = Counter(sym for inc, sym in pairs if inc == q)
        assert votes, f"Missing increment {q}"
        q_to_sym[q] = votes.most_common(1)[0][0]
    assert len(set(q_to_sym.values())) == 4

    t_incs = get_phases(target)
    dibits = [q_to_sym[q] for q in t_incs]
    assert len(dibits) % 4 == 0
    out = bytearray()
    for i in range(0, len(dibits), 4):
        b = (dibits[i] << 6) | (dibits[i + 1] << 4) | (dibits[i + 2] << 2) | dibits[i + 3]
        out.append(b)
    ans = out.decode("ascii")
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha
    return ans

def solve_chirp_mod(spec, data):
    import hashlib, re, numpy as np
    j = data[0]["json"]
    alphabet = j["alphabet"]
    pilot = np.array(j["pilot"], dtype=float)
    rec = np.array(j["recording"], dtype=float)
    ans_sha = j.get("answer_sha256")
    n_sym = len(alphabet)
    assert len(pilot) % n_sym == 0
    S = len(pilot) // n_sym
    assert len(rec) % S == 0
    n_rec = len(rec) // S

    # Extract start bin from spec (default 14)
    m = re.search(r'starts at bin (\d+)', spec)
    f0 = int(m.group(1)) if m else 14

    # Try quadrature phase-invariant chirp slope detection across slopes [-16..16]
    # Also try direct cosine similarity against pilot blocks!
    # First: quadrature chirp bank for t = arange(S)/S and t = arange(S)/nominal_samples
    slopes = list(range(-16, 17))
    for scale_denom in (float(S), float(j["nominal_samples"])):
        t = np.arange(S, dtype=np.float64) / scale_denom
        # Phase: 2*pi*(f0*t + 0.5*slope*t^2) (also try f0*t + slope*t^2)
        for half_fac in (0.5, 1.0):
            basis_c = np.array([np.cos(2 * np.pi * (f0 * t + half_fac * sl * t * t)) for sl in slopes])
            basis_s = np.array([np.sin(2 * np.pi * (f0 * t + half_fac * sl * t * t)) for sl in slopes])
            def detect_slope(seg):
                re_v = basis_c @ seg
                im_v = basis_s @ seg
                return slopes[int(np.argmax(re_v * re_v + im_v * im_v))]
            p_slopes = [detect_slope(pilot[i * S : (i + 1) * S]) for i in range(n_sym)]
            if len(set(p_slopes)) == n_sym:
                sl_to_ch = {sl: ch for sl, ch in zip(p_slopes, alphabet)}
                chars = []
                ok = True
                for i in range(n_rec):
                    sl = detect_slope(rec[i * S : (i + 1) * S])
                    if sl not in sl_to_ch:
                        ok = False; break
                    chars.append(sl_to_ch[sl])
                if ok:
                    ans = "".join(chars)
                    if ans_sha:
                        if hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha:
                            return ans
                    else:
                        return ans

    # Fallback: direct pilot block correlation (if phase is identical)
    p_blks = np.array([pilot[i * S : (i + 1) * S] for i in range(n_sym)])
    p_norms = np.linalg.norm(p_blks, axis=1, keepdims=True) + 1e-12
    p_unit = p_blks / p_norms
    chars = []
    for i in range(n_rec):
        seg = rec[i * S : (i + 1) * S]
        sims = p_unit @ seg
        chars.append(alphabet[int(np.argmax(sims))])
    ans = "".join(chars)
    if ans_sha:
        assert hashlib.sha256(ans.encode("utf-8")).hexdigest() == ans_sha
    return ans

def solve_ppm_film(spec, data):
    import base64, hashlib, re, numpy as np
    by_name = {f["name"]: f for f in data}
    card = by_name["card.json"]["json"]
    exp_sha = card["archive_sha256"]
    size = card["size"]
    shifts = card["row_left_shifts"]
    protos = [(item["nibble"], float(np.median(item["samples"]))) for item in card["calibration"]]

    img = fc_solve.parse_ppm_p6(base64.b64decode(by_name["film.ppm"]["base64"]))
    red = img[:, :, 0]
    H, W = red.shape
    assert H == card["height"] and W == card["width"]

    # Map every red value 0..255 to nearest nibble prototype
    lut = [min(protos, key=lambda pr: abs(v - pr[1]))[0] for v in range(256)]

    m = re.search(r'the (\d+) ASCII bytes at zero-based offset (\d+)', spec)
    length, offset = (int(m.group(1)), int(m.group(2))) if m else (48, 256)

    for sgn in (1, -1):
        nibs = []
        for r in range(H):
            row_shifted = np.roll(red[r], sgn * shifts[r])
            nibs.extend(lut[int(v)] for v in row_shifted)
        raw = bytes((nibs[i] << 4) | nibs[i + 1] for i in range(0, len(nibs) - 1, 2))
        stream = raw[:size]
        if hashlib.sha256(stream).hexdigest() == exp_sha:
            return stream[offset : offset + length].decode("ascii")
    raise RuntimeError("Failed PPM film archive SHA256!")

DESC_MATCHERS.append(("The archive traversed eight serial lanes", "Serial Lanes"))
DESC_MATCHERS.append(("An export used base32 with a permuted printable alphabet", "Permuted Base32"))
DESC_MATCHERS.append(("A symbol is transmitted as an unknown permutation of the four quarter-turn phase", "DQPSK"))
DESC_MATCHERS.append(("One unknown bijection maps 32 symbols to distinct integer chirp slopes", "Chirp Mod"))
DESC_MATCHERS.append(("A binary archive was recorded as four-bit symbols in an original PPM calibration film", "PPM Film"))

EXTRA_SOLVERS = {
    "Serial Lanes": solve_serial_lanes,
    "Permuted Base32": solve_permuted_base32,
    "DQPSK": solve_dqpsk,
    "Chirp Mod": solve_chirp_mod,
    "PPM Film": solve_ppm_film,
}

def match_solver(desc):
    for sub, name in DESC_MATCHERS:
        if sub in desc:
            return name
    return None

def load_jtf_state():
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH) as f:
            return json.load(f)
    return {"answers": {}}

def save_jtf_state(st):
    with open(STATE_PATH, "w") as f:
        json.dump(st, f, indent=2)

def inspect_note(pnum, note):
    print(f"\n================ PAGE {pnum} ================")
    print("Keys:", list(note.keys()))
    print(note["description"])
    ev = note.get("evidence", [])
    show = ev[:5] + [ev[-1]] if len(ev) > 8 else ev
    if len(ev) > 8:
        print(f"  ({len(ev)} evidence files; showing first 5 and last 1)")
    for fobj in show:
        print(f"  File: {fobj.get('name')} keys={list(fobj.keys())}")
        if "json" in fobj:
            val = fobj["json"]
            if isinstance(val, dict):
                for k, v in val.items():
                    s = json.dumps(v)
                    print(f"    {k}: {s[:200]}{'...' if len(s)>200 else ''}")
            else:
                s = json.dumps(val)
                print(f"    json: {s[:300]}{'...' if len(s)>300 else ''}")
        elif "base64" in fobj:
            print(f"    base64 ({len(fobj['base64'])} chars): {fobj['base64'][:120]}...")
        elif "text" in fobj:
            print(f"    text ({len(fobj['text'])} chars): {fobj['text'][:200]!r}")

def run():
    cfg, samples = load_wav_and_cfg()
    nb = cfg["notebook"]
    token = recover_token(cfg, samples)
    st = load_jtf_state()
    n_pages = len(nb["pages"])

    for pnum in range(1, n_pages + 1):
        prev = token if pnum == 1 else st["answers"][str(pnum - 1)]
        pt = decrypt_page(nb, pnum, prev)
        txt = pt.decode("utf-8", errors="replace")
        if not txt.lstrip().startswith("{"):
            print(f"\n*** TERMINAL PAGE {pnum} ***")
            print(txt)
            return
        note = json.loads(txt)
        desc = note["description"]
        sname = match_solver(desc)
        if str(pnum) in st["answers"]:
            print(f"[Page {pnum:2d}] cached ({sname})")
            continue
        if sname is None or (sname not in fc_solve.SOLVERS and sname not in EXTRA_SOLVERS):
            print(f"[Page {pnum:2d}] UNKNOWN puzzle type!")
            inspect_note(pnum, note)
            return
        t0 = time.time()
        solver_fn = EXTRA_SOLVERS.get(sname) or fc_solve.SOLVERS[sname]
        ans = solver_fn(desc, note["evidence"])
        print(f"[Page {pnum:2d}] {sname} -> {ans[:100]}{'...' if len(ans)>100 else ''}")
        if pnum < n_pages:
            try:
                nxt = decrypt_page(nb, pnum + 1, ans)
                print(f"[Page {pnum:2d}] VERIFIED in {time.time()-t0:.2f}s! Next preview={nxt[:40]!r}")
                st["answers"][str(pnum)] = ans
                save_jtf_state(st)
            except Exception as e:
                print(f"[Page {pnum:2d}] VERIFICATION FAILED: {e}")
                print("Answer was:", ans)
                inspect_note(pnum, note)
                return
        else:
            print(f"[Page {pnum:2d}] Last page answer:", ans)

if __name__ == "__main__":
    run()
