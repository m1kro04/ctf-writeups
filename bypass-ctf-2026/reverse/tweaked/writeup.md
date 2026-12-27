# tweaked

| Field | Value |
| --- | --- |
| **Category** | Reverse Engineering |
| **Points** | 200 |
| **Author** | `devjr` |
| **Challenge File** | [`challenge/tweaked`](challenge/tweaked) (`17` KiB unstripped x86-64 PIE ELF) |
| **Solver** | [`solve/solve_tweaked.py`](solve/solve_tweaked.py) |
| **Flag** | `BYPASS_CTF{tw34k3d_sb0x_n0t_4es_tr4c3_m3_1f_u_c4n}` |

---

## Challenge Description

> A cracked licensing server left one binary behind. It validates keys with what the vendor swears is industry-standard crypto — symbols and all. One binary, one flag: recover the key it actually accepts. Don't trust everything you see.
>
> Flag format: `BYPASS_CTF{...}`

---

## Tools & Libraries Used

- **`file`, `readelf -S / -sW`, `objdump -d -M intel`**: Inspected ELF sections, `.init_array` constructors, misleading symbol names, and exact x86-64 machine code.
- **Python 3**: Static extraction of the `.rodata` tables from [`challenge/tweaked`](challenge/tweaked) and algebraic inversion of the per-byte ARX + S-box check in [`solve/solve_tweaked.py`](solve/solve_tweaked.py).

---

## Step 1 — Initial Recon: Misleading Symbols & Dead Decoy Branch

Inspecting [`challenge/tweaked`](challenge/tweaked) with `readelf -sW` and `objdump -d` immediately explains the hint *"symbols and all... Don't trust everything you see"*:

1. **Opaque Predicate Protecting a Decoy Verifier (`verify_license`):**
   - `main` computes `((x * x - x) & 1) != 0` and only calls `verify_license` if true.
   - Because $x(x - 1)$ is the product of two consecutive integers, it is **always even**, so `((x * x - x) & 1)` is unconditionally `0` and `verify_license` is dead code!
   - XORing its two 44-byte `.rodata` tables (`DCT` at `0x2060` and `DKEY` at `0x20A0`) reveals the planted troll flag:
     ```text
     BYPASS_CTF{d3c0y_v3r1f13r_n0t_th3_r34l_fl4g}
     ```
2. **Hidden `.init_array` Constructor (`boot`, `0x1140`) & `ptrace` Anti-Debug:**
   - Before `main` ever executes, `.init_array` invokes `boot()` (`0x1140`).
   - `boot()` calls `ptrace(PTRACE_TRACEME, 0, 0, 0)`:
     - When **not** being debugged (`ptrace == 0`), it selects XOR unmask key **`0x3C`**.
     - When attached to a debugger (`ptrace == -1`), it silently selects a poisoned XOR key **`0xC3`**, corrupting all five lookup tables without crashing — designed to trick dynamic tracers!
   - Using that key, `boot()` unpacks five `.rodata` arrays into `.bss`:

| Table | `.rodata` Offset | Length | Purpose |
| --- | :---: | :---: | --- |
| `eTGT` | `0x20E0` | `50` B | Target output bytes `TGT[0..49]` |
| `eR` | `0x2120` | `50` B | Per-position left-rotation counts `R[0..49]` |
| `eK2` | `0x2160` | `50` B | Post-rotation XOR mask `K2[0..49]` |
| `eK1` | `0x21A0` | `50` B | Post-S-box additive key `K1[0..49]` |
| `eSBOX` | `0x21E0` | `256` B | Bijective tweaked 8-bit S-box `SBOX[0..255]` |

---

## Step 2 — Inverting the Real Key Validator (`0x12C6..0x1321`)

After checking that `strlen(argv[1]) == 50`, `main` validates each character `input[i]` (`0 <= i < 50`) independently via:

$$\text{ROL}_8\big((\text{SBOX}[\text{input}[i]] + K_1[i]) \bmod 256,\; R[i]\big) \oplus K_2[i] \stackrel{?}{=} \text{TGT}[i]$$

Because `SBOX` (unmasked with `0x3C`) is a bijection over `0..255` (`len(set(SBOX)) == 256`), every operation in this pipeline is trivially invertible byte-by-byte:

$$\text{input}[i] = \text{SBOX}^{-1}\Big(\big(\text{ROR}_8(\text{TGT}[i] \oplus K_2[i],\; R[i]) - K_1[i]\big) \bmod 256\Big)$$

---

## Step 3 — Verification Against the Binary

Running [`solve/solve_tweaked.py`](solve/solve_tweaked.py) recovers the 50-byte key:
```text
BYPASS_CTF{tw34k3d_sb0x_n0t_4es_tr4c3_m3_1f_u_c4n}
```
Executing the binary directly with this key confirms acceptance:
```bash
chmod +x challenge/tweaked && ./challenge/tweaked 'BYPASS_CTF{tw34k3d_sb0x_n0t_4es_tr4c3_m3_1f_u_c4n}'
# Correct! The flag is BYPASS_CTF{tw34k3d_sb0x_n0t_4es_tr4c3_m3_1f_u_c4n}
```

---

## Reproduction

```bash
python3 solve/solve_tweaked.py
```

Output:
```text
Decoy (verify_license): BYPASS_CTF{d3c0y_v3r1f13r_n0t_th3_r34l_fl4g}
Real flag: BYPASS_CTF{tw34k3d_sb0x_n0t_4es_tr4c3_m3_1f_u_c4n}
```
