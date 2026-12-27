# The Machine That Never Ran

| Field | Value |
| --- | --- |
| **Category** | Reverse Engineering |
| **Points** | 250 |
| **Author** | `devjr` |
| **Challenge File** | [`challenge/the-machine`](challenge/the-machine) (`27` KiB statically linked, stripped x86-64 ELF) |
| **Solver** | [`solve/solve_machine.py`](solve/solve_machine.py) |
| **Flag** | `BYPASS_CTF{the_machine_that_never_ran_remembers_who_moved_first}` |

---

## Challenge Description

> A software model of a mechanical 5×6 gear/lever tray displays its starting positions, states which cell the plunger strikes and how many times the spring must be wound (`7` turns), and asks for the final **resting tray** (`5` lines of `6` characters, preserving `.` for empty cells). Entering the exact resting tray decrypts and prints the flag.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **`objdump` / `radare2` / `gdb`**: Disassembled the stripped binary (`main` at `0x2dd0`, recursive simulation step function at `0x3780`) and verified the expected resting tray in `.bss` (`0x85b0`) right before user input comparison (`0x3327`).
- **Python 3**: Independent clean-room reimplementation of the recursive mechanical propagation rule in [`solve/solve_machine.py`](solve/solve_machine.py).

---

## Step 1 — Program Architecture & Data Structures

When executed, [`challenge/the-machine`](challenge/the-machine) prints the initial 5×6 tray:

```text
000231
223222
12032.
223123
3033.0

The plunger strikes cell (2,0) on its marked face, once per turn.
Wind the spring 7 turns and let it run down.
```

Disassembling `main` (`0x2dd0`) shows:
1. Copies 30 initial `int32` orientation states (`0..3`) from `.rodata` into `.bss` (`0x85b0`).
2. Runs a 7-iteration loop: before each turn, zeroes the 5×6 `visited` counter array (`0x8630`) and calls:
   ```c
   step(row=2, col=0, face=3, parent_row=0, parent_col=0, top=true);
   ```
3. Formats the final `.bss` tray as 5 lines of 6 characters and compares it against `stdin` with `memcmp`. On an exact match, it hashes the tray with FNV-1a to seed an xorshift stream that decodes and prints the flag.

Extracting the 5×6 part-type layout from `.rodata` (via the row table at `0x3b0`):
```text
row 0: XLBBXX
row 1: XBLLBX
row 2: XLXXF.
row 3: FXBBFL
row 4: XFFX.B
```
Faces follow clockwise indexing: `0 = up (r-1)`, `1 = right (c+1)`, `2 = down (r+1)`, `3 = left (c-1)`.

---

## Step 2 — Reversing the Recursive Propagation Rule (`0x3780`)

Function `0x3780` switches on the cell part type (`B`, `L`, `F`, `X`; `.` returns immediately) to compute the set of **active faces** from its current state $s \in \{0, 1, 2, 3\}$:

| Part Type | Offsets | Active Faces `targets` |
| :---: | :---: | --- |
| `B` | `{0, 1}` | `(s + 0) & 3`, `(s + 1) & 3` |
| `L` | `{0, 2}` | `(s + 0) & 3`, `(s + 2) & 3` |
| `F` | `{3, 0, 1}` | `(s + 3) & 3`, `(s + 0) & 3`, `(s + 1) & 3` |
| `X` | `{0, 1, 2, 3}` | `{0, 1, 2, 3}` (all 4 faces) |

Exact execution rules of `step(r, c, face, pr, pc, top)`:
1. Return immediately if `(r, c)` is out of bounds (`0 <= r < 5`, `0 <= c < 6`) or `TYPES[r][c] == '.'`.
2. Compute `targets` from the cell's state **before** rotation. If the incoming `face` is not in `targets`, return without modifying the cell.
3. Return if `visited[r][c] > 1` (each cell may activate at most twice per turn).
4. **Neighbour Trigger (`r15d`):** Set `trig = 1` if any orthogonal neighbor `(nr, nc)` already has `visited[nr][nc] > 0` **and** either `top == True` or `(nr, nc) != (pr, pc)`.
5. Record `before = visited[r][c]`, increment `visited[r][c]`, and rotate the cell:
   $$s \leftarrow \big(s + 1 + (2 \text{ if } \text{trig} \lor \text{before} == 1 \text{ else } 0)\big) \bmod 4$$
   (Normally `+1` quarter-turn, or `+3` / `-1` on a non-parent neighbor trigger or second visit.)
6. **Ordered Recursive Propagation:** Using the pre-rotation `targets` set, propagate in **strict order** for each direction $d \in \text{targets}$:

| Order | Outgoing Direction `d` | Neighbor's Incoming Face |
| :---: | :---: | :---: |
| 1 | `(face + 1) & 3` | `(face - 1) & 3` |
| 2 | `face ^ 2` (opposite) | `face` |
| 3 | `(face - 1) & 3` | `(face + 1) & 3` |

---

## Step 3 — Simulation & Resting Tray Verification

Simulating 7 turns in [`solve/solve_machine.py`](solve/solve_machine.py) matches the GDB breakpoint snapshot at `0x3327` identically:

```text
100331
301132
22303.
222210
3010.0
```

Piping this resting tray directly into [`challenge/the-machine`](challenge/the-machine) passes `memcmp` and decrypts the flag.

---

## Reproduction

```bash
python3 solve/solve_machine.py | ./challenge/the-machine
```

Output:
```text
...
BYPASS_CTF{the_machine_that_never_ran_remembers_who_moved_first}
```
