import json, sys, base64, io, struct, zlib
from collections import defaultdict, Counter
from PIL import Image
import numpy as np
sys.path.insert(0, "/home/mikro/.gemini/antigravity/brain/bbc265ca-a02a-4078-9b32-5d59bfd22223/scratch")
import cvm

recs = cvm.get_stage(20)

# --- Record 0: Glass Orchard: False Plates ---
def solve_rec0(data):
    by_name = {f["name"]: f for f in data}
    card = by_name["plate-card.json"]["json"]
    fids = [tuple(c) for c in card["fiducial_bgr"]]
    comb_crc = card["combined_crc32"]
    frame_bytes = card["frame_bytes"]

    def load_bgr(name):
        im = Image.open(io.BytesIO(base64.b64decode(by_name[name]["base64"]))).convert("RGB")
        return np.array(im)[:, :, ::-1] # H x W x 3 in BGR

    found_parts = defaultdict(set)
    for pi in range(4):
        ref = load_bgr(f"plate-{pi}-reference.bmp")
        exp = load_bgr(f"plate-{pi}-exposed.bmp")
        H, W, _ = ref.shape
        # Find pixels matching each fiducial BGR
        pts = []
        for b, g, r in fids:
            ys, xs = np.where((ref[:, :, 0] == b) & (ref[:, :, 1] == g) & (ref[:, :, 2] == r))
            pts.append(list(zip(xs.tolist(), ys.tolist())))
        print(f"Plate {pi}: fid counts = {[len(p) for p in pts]}")
        # Find valid triads (p00, p10, p01):
        # basis u = p10 - p00, v = p01 - p00
        # axis-aligned, equal length, perpendicular, all x in 0..15, y in 0..15 in bounds!
        triads = []
        p10_set = set(pts[1])
        p01_set = set(pts[2])
        for x0, y0 in pts[0]:
            for x1, y1 in pts[1]:
                ux, uy = x1 - x0, y1 - y0
                if not ((ux == 0 and uy != 0) or (uy == 0 and ux != 0)):
                    continue
                # perpendicular equal-length v = (-uy, ux) or (uy, -ux)
                for vx, vy in [(-uy, ux), (uy, -ux)]:
                    if (x0 + vx, y0 + vy) not in p01_set:
                        continue
                    # check bounds for x=0..15, y=0..15
                    xs_end = [x0, x0 + 15*ux, x0 + 15*vx, x0 + 15*ux + 15*vx]
                    ys_end = [y0, y0 + 15*uy, y0 + 15*vy, y0 + 15*uy + 15*vy]
                    if min(xs_end) >= 0 and max(xs_end) < W and min(ys_end) >= 0 and max(ys_end) < H:
                        triads.append((x0, y0, ux, uy, vx, vy))
        print(f"  Plate {pi} valid triads: {len(triads)} {triads[:3]}")
        for x0, y0, ux, uy, vx, vy in triads:
            for c_off in range(3):
                for order in ("yx", "xy"):
                    bits = []
                    if order == "yx":
                        coords = [(x, y) for y in range(1, 16) for x in range(1, 16)]
                    else:
                        coords = [(x, y) for x in range(1, 16) for y in range(1, 16)]
                    for x, y in coords:
                        px = x0 + x * ux + y * vx
                        py = y0 + x * uy + y * vy
                        ch = (x + 2 * y + c_off) % 3
                        bit = (int(exp[py, px, ch]) ^ int(ref[py, px, ch])) & 1
                        bits.append(bit)
                    # Pack first frame_bytes*8 bits MSB-first
                    bs = bytearray()
                    for bi in range(0, frame_bytes * 8, 8):
                        val = 0
                        for k in range(8):
                            val = (val << 1) | bits[bi + k]
                        bs.append(val)
                    part_idx = bs[0]
                    mlen = bs[1]
                    if part_idx in (0, 1, 2) and mlen == 20:
                        crc_s = struct.unpack(">I", bs[22:26])[0]
                        if (zlib.crc32(bs[:22]) & 0xffffffff) == crc_s:
                            msg = bs[2:22].decode("ascii")
                            print(f"  Plate {pi} VALID part={part_idx} c={c_off} order={order}: {msg}")
                            found_parts[part_idx].add(msg)

    sols = []
    for p0 in found_parts[0]:
        for p1 in found_parts[1]:
            for p2 in found_parts[2]:
                cat = p0 + p1 + p2
                if (zlib.crc32(cat.encode("ascii")) & 0xffffffff) == comb_crc:
                    sols.append(cat)
    print("Rec0 valid combined messages:", sols)
    assert len(sols) == 1
    return sols[0]

# --- Record 1: Sable Grammar: Fractured Dialects ---
def solve_rec1(data):
    j = data[0]["json"]
    examples = j["examples"]
    queries = j["queries"]

    # First verify our morphological hypotheses across all examples!
    # Check prefixes/suffixes and word orders by tense
    tense_word_affixes = defaultdict(lambda: [Counter(), Counter(), Counter()])
    for ex in examples:
        ws = ex["utterance"].split()
        sub, snum, verb, obj, onum, tense = ex["gloss"]
        for wi, w in enumerate(ws):
            tense_word_affixes[tense][wi][(w[:2], w[-2:])] += 1
    for t, cs in tense_word_affixes.items():
        print(f"Tense {t}:")
        for wi in range(3):
            print(f"  pos {wi} top (pre2,suf2):", cs[wi].most_common(5))

    # Automatically map roles:
    # From inspection:
    # Subject has prefix 'qu', Object has prefix 'za'; Number 'one' -> suffix 'il', 'many' -> suffix 'or'
    # Verb has no 'qu'/'za' prefix; tense suffix: future='es', present='um', past='ak'
    # Verify on EVERY example!
    noun_stem_sg = {} # stem -> lemma
    noun_stem_pl = {} # stem -> lemma (handles irregular plural stems too!)
    verb_stem = {}    # stem -> lemma
    sg_to_pl_check = defaultdict(set)
    pl_to_sg_check = defaultdict(set)

    # Identify tense -> (verb_suffix, s_pos, v_pos, o_pos) dynamically
    tense_info = {}
    for t in set(ex["gloss"][5] for ex in examples):
        # Find which word position starts with 'qu', which starts with 'za', which is verb
        pos_pre = [Counter() for _ in range(3)]
        pos_suf = [Counter() for _ in range(3)]
        for ex in examples:
            if ex["gloss"][5] != t: continue
            ws = ex["utterance"].split()
            for wi in range(3):
                pos_pre[wi][ws[wi][:2]] += 1
                pos_suf[wi][ws[wi][-2:]] += 1
        # Identify unique prefixes that appear 100% of the time in a slot
        # Wait: let's check if 'qu' and 'za' are 100%!
        s_pos = v_pos = o_pos = None
        for wi in range(3):
            top_pre, cnt_pre = pos_pre[wi].most_common(1)[0]
            total = sum(pos_pre[wi].values())
            if cnt_pre == total:
                if s_pos is None:
                    pass
        tense_info[t] = (pos_pre, pos_suf)

    # Verify exact hypothesis:
    # future: V S O, verb ends in 'es'
    # present: S O V, verb ends in 'um'
    # past: O V S, verb ends in 'ak'
    # Wait: what if there are more than 3 tenses or different lengths of affixes? Let's check!
    tenses = sorted(set(ex["gloss"][5] for ex in examples))
    print("All tenses:", tenses)
    order_map = {"future": (1, 0, 2, "es"), "present": (0, 2, 1, "um"), "past": (2, 1, 0, "ak")}
    for ex in examples:
        ws = ex["utterance"].split()
        sub, snum, verb, obj, onum, tense = ex["gloss"]
        sp, vp, op, vsuf = order_map[tense]
        sw, vw, ow = ws[sp], ws[vp], ws[op]
        assert sw.startswith("qu"), (ex, sw)
        assert ow.startswith("za"), (ex, ow)
        assert vw.endswith(vsuf), (ex, vw)
        if snum == "one": assert sw.endswith("il"), (ex, sw)
        elif snum == "many": assert sw.endswith("or"), (ex, sw)
        if onum == "one": assert ow.endswith("il"), (ex, ow)
        elif onum == "many": assert ow.endswith("or"), (ex, ow)

        s_stem = sw[2:-2]
        o_stem = ow[2:-2]
        v_stem = vw[:-2]
        if sub != "?":
            if snum == "one":
                if s_stem in noun_stem_sg: assert noun_stem_sg[s_stem] == sub
                noun_stem_sg[s_stem] = sub
            elif snum == "many":
                if s_stem in noun_stem_pl: assert noun_stem_pl[s_stem] == sub
                noun_stem_pl[s_stem] = sub
        if obj != "?":
            if onum == "one":
                if o_stem in noun_stem_sg: assert noun_stem_sg[o_stem] == obj
                noun_stem_sg[o_stem] = obj
            elif onum == "many":
                if o_stem in noun_stem_pl: assert noun_stem_pl[o_stem] == obj
                noun_stem_pl[o_stem] = obj
        if verb != "?":
            if v_stem in verb_stem: assert verb_stem[v_stem] == verb
            verb_stem[v_stem] = verb

    # Also build combined stem lookup (regular nouns share stem between sg and pl!)
    all_noun_stems = {}
    for st, lem in noun_stem_sg.items():
        all_noun_stems[st] = lem
    for st, lem in noun_stem_pl.items():
        if st in all_noun_stems:
            assert all_noun_stems[st] == lem
        all_noun_stems[st] = lem
    print(f"Known stems: sg={len(noun_stem_sg)}, pl={len(noun_stem_pl)}, combined={len(all_noun_stems)}, verbs={len(verb_stem)}")

    # Check irregular plurals
    for st, lem in noun_stem_pl.items():
        if st not in noun_stem_sg:
            sg_st = [k for k, v in noun_stem_sg.items() if v == lem]
            print(f"  Irregular/pl-only stem: {st} -> {lem} (sg={sg_st})")

    # Decode queries!
    vsuf_to_tense = {"es": "future", "um": "present", "ak": "past"}
    out = []
    for qi, q in enumerate(queries):
        ws = q.split()
        # Identify verb word (the one NOT starting with qu/za, or check order!)
        # Careful: could a verb stem ever start with 'qu' or 'za'? Better: check tense by matching (sp, vp, op, vsuf)!
        matched = []
        for tense, (sp, vp, op, vsuf) in order_map.items():
            sw, vw, ow = ws[sp], ws[vp], ws[op]
            if sw.startswith("qu") and ow.startswith("za") and vw.endswith(vsuf):
                if sw.endswith(("il", "or")) and ow.endswith(("il", "or")):
                    s_stem = sw[2:-2]
                    o_stem = ow[2:-2]
                    v_stem = vw[:-2]
                    s_num = "one" if sw.endswith("il") else "many"
                    o_num = "one" if ow.endswith("il") else "many"
                    s_lem = noun_stem_sg.get(s_stem) if s_num == "one" else noun_stem_pl.get(s_stem, all_noun_stems.get(s_stem))
                    if s_lem is None: s_lem = all_noun_stems.get(s_stem)
                    o_lem = noun_stem_sg.get(o_stem) if o_num == "one" else noun_stem_pl.get(o_stem, all_noun_stems.get(o_stem))
                    if o_lem is None: o_lem = all_noun_stems.get(o_stem)
                    v_lem = verb_stem.get(v_stem)
                    if s_lem and o_lem and v_lem:
                        matched.append(f"{s_lem}-{s_num}-{v_lem}-{o_lem}-{o_num}-{tense}")
                    else:
                        print(f"Query {qi} ({q}) partial miss under {tense}: s={s_stem}->{s_lem}, v={v_stem}->{v_lem}, o={o_stem}->{o_lem}")
        assert len(matched) == 1, f"Query {qi}: {matched}"
        out.append(matched[0])
    ans = "|".join(out)
    print("Rec1 ans head:", ans[:120], "...")
    return ans

a0 = solve_rec0(recs[0][1])
a1 = solve_rec1(recs[1][1])
cvm.submit(20, [a0, a1])
