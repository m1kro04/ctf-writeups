#!/usr/bin/env python3
"""The Machine That Never Ran -- reimplementation of fcn 0x3780.

Part types and their active-face offsets (target = (state + off) & 3):
  B: {0, 1}    L: {0, 2}    F: {3, 0, 1}    X: {0, 1, 2, 3}    '.': none
A strike only turns a cell if the incoming face is active.  The cell
rotates +1, plus +2 if a non-parent neighbour was already visited this
turn (or it is visited a second time).  Then it propagates, in order,
to neighbours (face+1), opposite (face^2), (face-1) when that direction
is active, with incoming faces (face-1), face, (face+1) respectively.
"""
TYPES = ["XLBBXX", "XBLLBX", "XLXXF.", "FXBBFL", "XFFX.B"]
INIT = [0,0,0,2,3,1,
        2,2,3,2,2,2,
        1,2,0,3,2,0,
        2,2,3,1,2,3,
        3,0,3,3,0,0]
OFFSETS = {'B': (0, 1), 'L': (0, 2), 'F': (3, 0, 1), 'X': (0, 1, 2, 3)}
DIR_R = (-1, 0, 1, 0)   # face 0=up, 1=right, 2=down, 3=left
DIR_C = (0, 1, 0, -1)

state = INIT[:]
visited = [[0]*6 for _ in range(5)]

def step(r, c, face, pr, pc, top):
    if not (0 <= r < 5 and 0 <= c < 6):
        return
    t = TYPES[r][c]
    if t == '.':
        return
    targets = {(state[r*6+c] + o) & 3 for o in OFFSETS[t]}
    if face not in targets:
        return
    if visited[r][c] > 1:
        return
    # trigger: any visited neighbour other than the parent (top-level: any)
    trig = 0
    for nr, nc in ((r-1, c), (r, c+1), (r+1, c), (r, c-1)):
        if 0 <= nr < 5 and 0 <= nc < 6 and visited[nr][nc] > 0:
            if top or (nr, nc) != (pr, pc):
                trig = 1
    before = visited[r][c]
    visited[r][c] = before + 1
    state[r*6+c] = (state[r*6+c] + 1 + (2 if (trig or before == 1) else 0)) & 3
    # propagate in order: (face+1) with incoming face-1, opposite with face, (face-1) with face+1
    for d, new_face in (((face+1) & 3, (face-1) & 3),
                        (face ^ 2, face & 3),
                        ((face-1) & 3, (face+1) & 3)):
        if d in targets:
            step(r + DIR_R[d], c + DIR_C[d], new_face, r, c, False)

for _ in range(7):  # wind the spring 7 turns
    visited = [[0]*6 for _ in range(5)]
    step(2, 0, 3, 0, 0, True)

for r in range(5):
    print(''.join('.' if TYPES[r][c] == '.' else str(state[r*6+c]) for c in range(6)))
