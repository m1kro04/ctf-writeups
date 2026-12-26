#!/usr/bin/env python3
"""
Standalone solver for 'The Broken Compass' (Bypass CTF 2026 - Crypto, 150 pts).
Assembles the 20x20 Fleissner turning grille from 7 fragments, repairs 25 scars
via the 4-rotation-orbit invariant, and decodes Transmissions I, II, and III.
"""
import json, os, re

CHALLENGE = os.path.join(os.path.dirname(__file__), "..", "challenge", "The_Broken_Compass.html")

def rotate_piece(p):
    return {
        "id": p["id"],
        "h": p["w"],
        "w": p["h"],
        "cells": [
            {
                **a,
                "r": a["c"],
                "c": p["h"] - 1 - a["r"],
                "e": [a["e"][3], a["e"][0], a["e"][1], a["e"][2]],
            }
            for a in p["cells"]
        ],
    }

def rot_coord(r, c, k):
    for _ in range(k):
        r, c = c, 19 - r
    return r, c

def scan_path(mode):
    if mode.startswith("spiral"):
        a = []
        for q in range(10):
            b = 19 - q
            for c in range(q, b + 1): a.append((q, c))
            for r in range(q + 1, b + 1): a.append((r, b))
            for c in range(b - 1, q - 1, -1): a.append((b, c))
            for r in range(b - 1, q, -1): a.append((r, q))
        if mode.endswith("se"):
            a = [(19 - r, 19 - c) for r, c in a]
        return a
    col = mode.startswith("col")
    snake = "snake" in mode
    se = mode.endswith("se")
    a = []
    for i in range(20):
        for j in range(20):
            k = (19 - j) if (snake and i % 2 == 1) else j
            r, c = (k, i) if col else (i, k)
            if se:
                r, c = 19 - r, 19 - c
            a.append((r, c))
    return a

def main():
    with open(CHALLENGE, encoding="utf-8") as f:
        html = f.read()
    m = re.search(r'<script id="puzzle-data" type="application/json">(.*?)</script>', html, re.S)
    D = json.loads(m.group(1))

    dirs = [(-1, 0), (0, 1), (1, 0), (0, -1)]
    SIZE = 20

    valid_placements = []
    for p in D["pieces"]:
        rots = [p]
        for _ in range(3):
            rots.append(rotate_piece(rots[-1]))
        plist = []
        for ri, pr in enumerate(rots):
            h, w = pr["h"], pr["w"]
            for r0 in range(SIZE - h + 1):
                for c0 in range(SIZE - w + 1):
                    ok = True
                    for a in pr["cells"]:
                        r, c = r0 + a["r"], c0 + a["c"]
                        if a.get("mark") and (r, c) != (0, 0):
                            ok = False
                            break
                        for d, (dr, dc) in enumerate(dirs):
                            nr, nc = r + dr, c + dc
                            edge = a["e"][d]
                            if nr < 0 or nc < 0 or nr >= SIZE or nc >= SIZE:
                                if edge != "F":
                                    ok = False
                                    break
                            elif edge == "F":
                                ok = False
                                break
                        if not ok:
                            break
                    if ok:
                        plist.append((ri, r0, c0, pr))
        valid_placements.append(plist)

    board = [[None] * SIZE for _ in range(SIZE)]
    order = sorted(range(len(D["pieces"])), key=lambda i: len(valid_placements[i]))
    sols = []

    def bt(step, placed):
        if step == len(order):
            assert all(board[r][c] is not None for r in range(SIZE) for c in range(SIZE))
            sols.append(([row[:] for row in board], list(placed)))
            return
        pi = order[step]
        for ri, r0, c0, pr in valid_placements[pi]:
            ok = True
            for a in pr["cells"]:
                r, c = r0 + a["r"], c0 + a["c"]
                if board[r][c] is not None:
                    ok = False
                    break
                for d, (dr, dc) in enumerate(dirs):
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < SIZE and 0 <= nc < SIZE and board[nr][nc] is not None:
                        if a["e"][d] != board[nr][nc]["e"][(d + 2) % 4]:
                            ok = False
                            break
                if not ok:
                    break
            if not ok:
                continue
            for a in pr["cells"]:
                board[r0 + a["r"]][c0 + a["c"]] = a
            placed.append((pr["id"], ri, r0, c0))
            bt(step + 1, placed)
            placed.pop()
            for a in pr["cells"]:
                board[r0 + a["r"]][c0 + a["c"]] = None

    bt(0, [])
    assert len(sols) == 1
    grid_cells, placement = sols[0]
    print("Unique stencil placement (id, cw_turns, r0, c0):", placement)

    stencil = [[grid_cells[r][c]["s"] for c in range(SIZE)] for r in range(SIZE)]
    repaired = 0
    for r in range(10):
        for c in range(10):
            orbit = [rot_coord(r, c, k) for k in range(4)]
            vals = [stencil[rr][cc] for rr, cc in orbit]
            if "?" in vals:
                qr, qc = orbit[vals.index("?")]
                stencil[qr][qc] = "O" if vals.count("O") == 0 else "X"
                repaired += 1
    print(f"Repaired {repaired} scars; total apertures = {sum(row.count('O') for row in stencil)}")

    def read_leaf(idx, k_seq, mode):
        grid = D["grids"][idx]
        path = scan_path(mode)
        out = []
        for k in k_seq:
            vis = [[None] * SIZE for _ in range(SIZE)]
            for r in range(SIZE):
                for c in range(SIZE):
                    rr, cc = rot_coord(r, c, k)
                    vis[rr][cc] = stencil[r][c]
            out.append("".join(grid[r][c] for r, c in path if vis[r][c] == "O").replace("\u00b7", " "))
        return "".join(out).split("#")[0]

    t1 = read_leaf(0, [1, 2, 3, 0], "row-snake-nw")
    t2 = read_leaf(1, [3, 0, 1, 2], "col-snake-se")
    t3 = read_leaf(2, [2, 1, 0, 3], "spiral-nw")
    print("\n[Transmission I]\n", t1)
    print("\n[Transmission II]\n", t2)
    print("\n[Transmission III]\n", t3)

    strips = dict(re.findall(r"(NORTH|EAST|SOUTH|WEST)=([A-Z0-9_]+)", t3))
    flag_body = "_".join(strips[d] for d in ("NORTH", "EAST", "SOUTH", "WEST"))
    print(f"\nFlag: BYPASS_CTF{{{flag_body}}}")

if __name__ == "__main__":
    main()
