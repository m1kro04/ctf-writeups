import base64
import io
import itertools
import json
import os
import struct
import zlib
import numpy as np
from PIL import Image
from sarah_helper import load_meta, decrypt_page, PAGES_DIR

meta, nb, pages = load_meta()
with open(os.path.join(PAGES_DIR, "page_01.json")) as f:
    p1 = json.load(f)

ev = {e["name"]: e for e in p1["evidence"]}
card = ev["plate-card.json"]["json"]
fid_bgr = [tuple(c) for c in card["fiducial_bgr"]]
fid_rgb = [(r, g, b) for b, g, r in fid_bgr]
target_crc = card["combined_crc32"]

def load_bmp_bgr(name):
    raw = base64.b64decode(ev[name]["base64"])
    im = Image.open(io.BytesIO(raw))
    arr_rgb = np.array(im)  # (H, W, 3) RGB
    arr_bgr = arr_rgb[:, :, ::-1]  # (H, W, 3) BGR
    return arr_bgr

def find_color_centers(arr_bgr, bgr):
    ys, xs = np.where((arr_bgr[:, :, 0] == bgr[0]) & (arr_bgr[:, :, 1] == bgr[1]) & (arr_bgr[:, :, 2] == bgr[2]))
    pts = set(zip(xs.tolist(), ys.tolist()))
    # Group connected components into integer centers (or single pixels)
    visited = set()
    centers = []
    for pt in pts:
        if pt in visited:
            continue
        comp = []
        stack = [pt]
        visited.add(pt)
        while stack:
            cx, cy = stack.pop()
            comp.append((cx, cy))
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    nbp = (cx + dx, cy + dy)
                    if nbp in pts and nbp not in visited:
                        visited.add(nbp)
                        stack.append(nbp)
        mx = int(round(sum(x for x, _ in comp) / len(comp)))
        my = int(round(sum(y for _, y in comp) / len(comp)))
        centers.append((mx, my, len(comp)))
    return centers

frames_found = []
for pid in range(4):
    ref = load_bmp_bgr(f"plate-{pid}-reference.bmp")
    exp = load_bmp_bgr(f"plate-{pid}-exposed.bmp")
    H, W, _ = ref.shape
    c0 = find_color_centers(ref, fid_bgr[0])
    c1 = find_color_centers(ref, fid_bgr[1])
    c2 = find_color_centers(ref, fid_bgr[2])
    print(f"Plate {pid} ({W}x{H}): fid counts = {len(c0)}, {len(c1)}, {len(c2)}")
    s1 = {(x, y) for x, y, _ in c1}
    s2 = {(x, y) for x, y, _ in c2}

    # Find valid axis-aligned equal-step perpendicular triads
    triads = []
    for x0, y0, _ in c0:
        for x1, y1, _ in c1:
            dx1, dy1 = x1 - x0, y1 - y0
            if dx1 != 0 and dy1 != 0:
                continue
            step = abs(dx1) + abs(dy1)
            if step == 0:
                continue
            # Perpendicular candidates for (0,1)
            for dx2, dy2 in ([(-dy1, dx1), (dy1, -dx1)]):
                x2, y2 = x0 + dx2, y0 + dy2
                if (x2, y2) in s2:
                    # Check all (x, y) for x,y in 0..15 in bounds
                    corners = [
                        (x0 + 15 * dx1, y0 + 15 * dy1),
                        (x0 + 15 * dx2, y0 + 15 * dy2),
                        (x0 + 15 * dx1 + 15 * dx2, y0 + 15 * dy1 + 15 * dy2),
                    ]
                    if all(0 <= cx < W and 0 <= cy < H for cx, cy in corners):
                        triads.append(((x0, y0), (dx1, dy1), (dx2, dy2)))
    print(f"  Valid triads: {len(triads)}")
    diff_arr = ref ^ exp
    plate_hits = []
    for (x0, y0), (dx1, dy1), (dx2, dy2) in triads:
        for c_off in (0, 1, 2):
            for order in ("yx", "xy"):
                bits = []
                if order == "yx":
                    coords = [(x, y) for y in range(1, 16) for x in range(1, 16)]
                else:
                    coords = [(x, y) for x in range(1, 16) for y in range(1, 16)]
                for x, y in coords[:208]:
                    px = x0 + x * dx1 + y * dx2
                    py = y0 + x * dy1 + y * dy2
                    ch = (x + 2 * y + c_off) % 3
                    bits.append(int(diff_arr[py, px, ch]) & 1)
                frame = bytearray()
                for i in range(0, 208, 8):
                    b = 0
                    for j in range(8):
                        b = (b << 1) | bits[i + j]
                    frame.append(b)
                part_idx, length = frame[0], frame[1]
                if part_idx in (0, 1, 2) and length == 20:
                    crc_got, = struct.unpack(">I", frame[22:26])
                    crc_calc = zlib.crc32(frame[:22]) & 0xFFFFFFFF
                    if crc_got == crc_calc:
                        msg_part = frame[2:22].decode("ascii", errors="replace")
                        print(f"    HIT plate {pid} triad={(x0,y0),(dx1,dy1),(dx2,dy2)} c={c_off} order={order}: part={part_idx} msg={msg_part!r}")
                        plate_hits.append((pid, part_idx, msg_part))
    frames_found.extend(plate_hits)

# Pick 3 ordered parts (0, 1, 2) from distinct plates matching combined_crc32
by_part = {0: [], 1: [], 2: []}
for pid, idx, m in frames_found:
    by_part[idx].append((pid, m))

sols = []
for p0, m0 in by_part[0]:
    for p1, m1 in by_part[1]:
        for p2, m2 in by_part[2]:
            if len({p0, p1, p2}) == 3:
                full = m0 + m1 + m2
                if (zlib.crc32(full.encode("ascii")) & 0xFFFFFFFF) == target_crc:
                    sols.append(full)

print("Combined solutions:", sols)
assert len(sols) == 1
ans = sols[0]
print("Page 1 answer:", ans)
p2_str = decrypt_page(nb, pages, 2, ans)
with open(os.path.join(PAGES_DIR, "page_02.json"), "w") as f:
    f.write(p2_str)
print("\n=== PAGE 2 ===")
print(p2_str[:4000])
