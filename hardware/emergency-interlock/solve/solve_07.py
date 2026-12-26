import json
import os
from notes_helper import load_vcd_meta, decrypt_page

SCRATCH = "/home/mikro/.gemini/antigravity/brain/711c14cd-c294-46da-a7ce-10d920a6ec1c/scratch"
PAGES_DIR = os.path.join(SCRATCH, "pages")
ctrl, notes, _ = load_vcd_meta()

with open(os.path.join(PAGES_DIR, "page_07.json")) as f:
    p7 = json.load(f)

data = p7["evidence"][0]["json"]
W = data["width"]
MASK = (1 << W) - 1
cal = data["calibration"]
main_steps = data["main_steps"]
exp_term = data["exported_terminal"]

def rol_int(x, k):
    k %= W
    return ((x << k) | (x >> (W - k))) & MASK

def ror_int(x, k):
    k %= W
    return ((x >> k) | (x << (W - k))) & MASK

# Note: if bit indices increase left-to-right (bit 0 at left, bit W-1 at right):
# left neighbor of bit i is bit (i-1)%W -> obtained by shifting x left by 1 (rol_int(x, 1))!
# Wait: check! In rol_int(x, 1), bit i of rol_int(x, 1) is bit (i-1)%W of x!
# And in ror_int(x, 1), bit i of ror_int(x, 1) is bit (i+1)%W of x!
# Let's double check: if x has bit 0 = 1 (x = 1), rol_int(1, 1) = 2 (bit 1 is 1).
# At position i=1, left neighbor is i-1=0, which is 1! YES!
# So:
#   left_bits = rol_int(x, 1)   (bit i = old bit (i-1)%W)
#   center_bits = x             (bit i = old bit i)
#   right_bits = ror_int(x, 1)  (bit i = old bit (i+1)%W)
def apply_F_fast(x, rule):
    L = rol_int(x, 1)
    C = x
    R = ror_int(x, 1)
    nL = MASK ^ L
    nC = MASK ^ C
    nR = MASK ^ R
    out = 0
    if rule & 1:   out |= nL & nC & nR
    if rule & 2:   out |= nL & nC & R
    if rule & 4:   out |= nL & C & nR
    if rule & 8:   out |= nL & C & R
    if rule & 16:  out |= L & nC & nR
    if rule & 32:  out |= L & nC & R
    if rule & 64:  out |= L & C & nR
    if rule & 128: out |= L & C & R
    return out

def step_fwd(A, B, rule):
    return B, A ^ apply_F_fast(B, rule)

def step_bwd(A, B, rule):
    return B ^ apply_F_fast(A, rule), A

# Test all 256 rules against first calibration item (up to rotation)
# Since rol_int commutes with F? Actually let's check both rol_int and ror_int for export
matches = []
for rule in range(256):
    # Check cal[0]
    A, B = cal[0]["initial"]
    for _ in range(cal[0]["steps"]):
        A, B = step_fwd(A, B, rule)
    tA, tB = cal[0]["exported"]
    found_rot = None
    for k in range(W):
        if rol_int(A, k) == tA and rol_int(B, k) == tB:
            found_rot = k
            break
    if found_rot is None:
        continue
    # Check ALL calibration items with this (rule, found_rot)
    ok = True
    for item in cal[1:]:
        a, b = item["initial"]
        for _ in range(item["steps"]):
            a, b = step_fwd(a, b, rule)
        if rol_int(a, found_rot) != item["exported"][0] or rol_int(b, found_rot) != item["exported"][1]:
            ok = False
            break
    if ok:
        matches.append((rule, found_rot))

print("Matches (with left=(i-1)%W, export=rol_int(k)):", matches)
assert len(matches) == 1
rule, k_rol = matches[0]
k_arr_left = (W - k_rol) % W

# Rewind main process
A = ror_int(exp_term[0], k_rol)
B = ror_int(exp_term[1], k_rol)
for _ in range(main_steps):
    A, B = step_bwd(A, B, rule)

# Verify forward
ca, cb = A, B
for _ in range(main_steps):
    ca, cb = step_fwd(ca, cb, rule)
assert rol_int(ca, k_rol) == exp_term[0] and rol_int(cb, k_rol) == exp_term[1]

print(f"rule={rule}, k_rol={k_rol}, k_arr_left={k_arr_left}, init=({A}, {B})")

for label, rot_val in [("rol_int", k_rol), ("arr_left", k_arr_left)]:
    ans = f"{rule},{rot_val},{A},{B}"
    try:
        p8_str = decrypt_page(notes, 8, ans)
        print(f"SUCCESS with {label}: {ans}")
        with open(os.path.join(PAGES_DIR, "page_08.json"), "w") as f:
            f.write(p8_str)
        print("\n=== PAGE 8 ===")
        print(p8_str[:4000])
        break
    except Exception as e:
        print(f"Failed with {label} ({ans}): {e}")
