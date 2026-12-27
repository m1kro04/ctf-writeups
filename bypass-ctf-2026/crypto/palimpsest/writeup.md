# PALIMPSEST

| Field | Value |
| --- | --- |
| **Category** | Cryptography |
| **Points** | 150 |
| **Author** | `devjr` |
| **Challenge File** | [`challenge/palimpsest.zip`](challenge/palimpsest.zip) (`6.3 KiB`) |
| **Solvers** | [`solve/analyze.py`](solve/analyze.py), [`solve/solve_final.py`](solve/solve_final.py) |
| **Flag** | `BYPASS_CTF{the_quill_remembers_which_way_it_last_turned}` |

---

## Challenge Description

> An old field cipher machine turned up in an archive, together with a stack of its traffic. The wiring diagram survived in full — but the page of the manual that described how the wheels advance between keypresses is gone. Reconstruct the missing mechanism from the surviving traffic, decrypt the final message, and recover the key.
>
> Everything you need is in the attached files: the complete public machine, the calibration traces, the sample messages, the target, and the encrypted flag.
>
> Flag format: BYPASS_CTF{...}

---

## Technical Analysis & Solution

Solved **PALIMPSEST** from [`challenge/palimpsest.zip`](challenge/palimpsest.zip).

### Reconstructed Stepping Mechanism
The machine maintains three state components: the 10 wheel positions `window[0..9]`, a per-wheel direction `dir[0..9]` (all initialized to `+1`), and a cursor wheel `head` (initialized to `7`).

On each keypress of plaintext letter `pt` (`0..25`):
1. **Encrypt / Decrypt** using the current `window` before any wheel advances.
2. **Select Starting Wheel**: `cur = (window[head] + pt) % 10`, with `prev = None` and `visited = set()`.
3. **Tree Walk**: While `cur is not None` and `cur not in visited`:
   - Mark `cur` visited and step `window[cur] = (window[cur] + dir[cur]) % 26`.
   - **Direction Reversal**: If `prev is not None` and `window[cur] < window[prev]`, flip `dir[cur] = -dir[cur]`.
   - **Next Wheel**:
     - If `window[cur] in engage[cur]`, move up to `parent[cur]` (stop at root `-1`).
     - Otherwise, move down to `children[cur][0]` if `dir[cur] == +1` (or if `cur` has only one child), or to `children[cur][1]` if `dir[cur] == -1` (stop at leaves).
   - Update `prev = cur`, `cur = nxt`.
4. **Update Cursor**: Set `head = prev` (the last wheel stepped).

### Verification & Decryption
- Verified in `test_full.py`: reproduces **14/14** traces in `short_records.json` and **7/7** full multi-word messages (**338/338** ciphertext letters and **38/38** word-end checkpoints) in `samples.json`.
- Decrypted `final.json` and opened `flag.enc` with [`solve/solve_final.py`](solve/solve_final.py):
  - **Plaintext**: `WBRBCZARZGIIEJVULRSXDDFPSNKEJYGXLKRGODGNBVJFIZPH`
  - **End Windows**: `10,14,17,14,6,25,9,15,4,17`

### Flag
`BYPASS_CTF{the_quill_remembers_which_way_it_last_turned}`

---

## Reproduction

```bash
unzip -o challenge/palimpsest.zip -d solve/ && python3 solve/solve_final.py
```
