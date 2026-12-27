#!/usr/bin/env python3
"""The Shifting Transmission (Bypass CTF 2026, 150 pts) — 5x5 shifting-row exposure plate solver."""
import os

EXPOSURES = [
    ("G9", "BL", {(0, 0): "Z", (0, 3): "W", (1, 1): "E", (2, 0): "G", (2, 4): "C", (4, 1): "B"}),
    ("M1", None, {(0, 2): "B", (1, 1): "R", (2, 0): "C", (3, 0): "I", (3, 4): "H"}),
    ("W2", None, {(1, 4): "N", (3, 4): "L", (4, 2): "X", (4, 3): "V", (4, 4): "K"}),
    ("Q3", "BL", {(0, 3): "O", (1, 3): "T", (2, 1): "X", (2, 3): "V", (3, 1): "P", (4, 0): "L"}),
    ("H5", None, {(0, 2): "B", (1, 3): "A", (2, 0): "C", (2, 3): "G", (3, 1): "T", (3, 4): "M", (4, 3): "Z"}),
    ("K6", None, {(0, 3): "N", (2, 3): "C", (3, 1): "E", (4, 2): "Z", (4, 3): "F"}),
    ("F2", "BL", {(0, 1): "Z", (2, 3): "Q", (2, 4): "P", (3, 3): "D", (4, 3): "B"}),
    ("B7", None, {(1, 0): "M", (1, 3): "I", (3, 0): "S", (4, 2): "B", (4, 4): "V"}),
    ("C3", None, {(0, 0): "O", (1, 1): "E", (2, 0): "Z", (3, 3): "V", (4, 3): "Y", (4, 4): "N"}),
    ("D8", "TL", {(0, 4): "Z", (1, 4): "U", (2, 1): "V", (3, 0): "S", (4, 4): "F"}),
]

STATE_ROWS = [
    [0, 1, 2, 3, 4],
    [1, 0, 2, 3, 4],
    [1, 2, 0, 3, 4],
    [1, 2, 3, 0, 4],
    [1, 2, 3, 4, 0],
    [2, 1, 3, 4, 0],
    [2, 3, 1, 4, 0],
    [2, 3, 4, 1, 0],
]

NOTCH_ROT = {"TL": [0], "BL": [1], "BR": [2], "TR": [3], None: [0, 1, 2, 3]}


def rot_cw(cells, k):
    res = dict(cells)
    for _ in range(k % 4):
        res = {(c, 4 - r): ch for (r, c), ch in res.items()}
    return res


def solve_master_grid():
    exp_opts = [(name, [(k, rot_cw(cells, k)) for k in NOTCH_ROT[notch]]) for name, notch, cells in EXPOSURES]
    sols = []

    def bt(s_idx, used, cell_to_ch, ch_to_cell, chosen):
        if s_idx == 8:
            sols.append((list(chosen), dict(cell_to_ch)))
            return
        perm = STATE_ROWS[s_idx]
        for e_idx, (name, opts) in enumerate(exp_opts):
            if e_idx in used:
                continue
            for k, cells in opts:
                added_c, added_l, ok = [], [], True
                for (r, c), ch in cells.items():
                    mr = perm[r]
                    if (mr, c) in cell_to_ch and cell_to_ch[(mr, c)] != ch:
                        ok = False
                        break
                    if ch in ch_to_cell and ch_to_cell[ch] != (mr, c):
                        ok = False
                        break
                    if (mr, c) not in cell_to_ch:
                        cell_to_ch[(mr, c)] = ch
                        added_c.append((mr, c))
                    if ch not in ch_to_cell:
                        ch_to_cell[ch] = (mr, c)
                        added_l.append(ch)
                if ok:
                    used.add(e_idx)
                    chosen.append((name, k))
                    bt(s_idx + 1, used, cell_to_ch, ch_to_cell, chosen)
                    chosen.pop()
                    used.remove(e_idx)
                for p in added_c:
                    del cell_to_ch[p]
                for l in added_l:
                    del ch_to_cell[l]

    bt(0, set(), {}, {}, [])
    assert len(sols) == 1, f"Expected unique solution, got {len(sols)}"
    chosen, cell_to_ch = sols[0]
    if len(cell_to_ch) < 25:
        missing_ch = (set("ABCDEFGHIKLMNOPQRSTUVWXYZ") - set(cell_to_ch.values())).pop()
        missing_pos = (set((r, c) for r in range(5) for c in range(5)) - set(cell_to_ch.keys())).pop()
        cell_to_ch[missing_pos] = missing_ch
    master = [[cell_to_ch[(r, c)] for c in range(5)] for r in range(5)]
    return chosen, master


def main():
    chosen, master = solve_master_grid()
    print("State assignments (S0..S7):", chosen)
    print("Master 5x5 grid:")
    for row in master:
        print(" ", "".join(row))

    ct = "QYUOY XOFOF ROXOG FXPSK NFYFO IFWCN KEUFU OVAKN".replace(" ", "")
    word_lens = [5, 8, 5, 8, 7, 3, 4]
    out = []
    for idx, ch in enumerate(ct):
        grid = [master[r] for r in STATE_ROWS[(idx // 5) % 8]]
        for r in range(5):
            for c in range(5):
                if grid[r][c] == ch:
                    out.append(grid[(r - 1) % 5][(c - 1) % 5])
    s = "".join(out).lower()
    words, p = [], 0
    for ln in word_lens:
        words.append(s[p : p + ln])
        p += ln
    print(f"Flag: BYPASS_CTF{{{'_'.join(words)}}}")


if __name__ == "__main__":
    main()
