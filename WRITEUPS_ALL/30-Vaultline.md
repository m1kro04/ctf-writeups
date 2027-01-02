# 30 — Vaultline Authenticator

| | |
|---|---|
| Fayl | `Vaultline Authenticator.apk` (802 614 bayt) |
| Registration kodi | `VL7KQ3M9ZX2TB4NP` |
| **Flag** | **`0xV01D{E9FXoZ09}`** ⚠️ `vl_work/WRITEUP.md` dagi `XLskcnYT` **noto‘g‘ri** (Vigenère mod-26 xato talqini) |
| Solver | `vl_work/solve.py` (flag qismi tuzatilishi shart) |

## 1. Qadam 1 — APK tuzilishi

`classes.dex` — shim: `Shell.a()` `assets/vl/core.bin` ni o‘qiydi → `unwrapBundle(ctx, bytes, L5.u(ctx))` → `InMemoryDexClassLoader` → `CoreEntry.init()`. Asl app shifrlangan `core.bin` da.

## 2. Qadam 2 — Unwrap kaliti

`L5.u()` = `SHA-256(signing certificate DER)` (v2 signing block, `META-INF/*.RSA` yo‘q). Cert: `CN=Vaultline Security, O=Vaultline, OU=Release, L=Cairo, C=EG`.

```python
key = hashlib.sha256(cert_der).digest()
# e77815c03acaaa4de2bbb29f2c58f63f148d298216a0f4df1b841d22aa72f084
```

`unwrapBundle` (x86_64 `libshell.so @ 0x1780`): `state = sha256(key || "vaultline-core-v5")`; har 32 bayt chunk: `keystream = sha256(state || counter_byte)`, state yangilanmaydi. Natija `dex\n035\x00` — `core.dex`.

## 3. Qadam 3 — VM (`vmCheck` → `0x1f10`, program `0xdf0`, 871 bayt)

8 ta int32 registr, opcode jadvali (`0x10` imm32, `0x11` lit, `0x12` LOAD, `0x20–0x23` arifmetika, `0x30–0x33` jump, `0x40` HALT_OK, `0x41` HALT_FAIL). Har belgi: charset `50..90` (`'2'..'Z'`), `I`/`O` chiqarib tashlangan, keyin akkumulyator `r[i % 4]`: `acc ^= c; acc *= imm` (mod 2³²). Ko‘paytirgichlar toq (teskari bor) — `r0, r1, r2` da 39³ sinab `c3` teskari hisoblanadi; `r3` da `m1 = 0x19660` juft → forward brute-force 39⁴.

| Akkumulyator | Pozitsiyalar | Belgilar |
|---|---|---|
| r0 | 0, 4, 8, 12 | V, Q, Z, B |
| r1 | 1, 5, 9, 13 | L, 3, X, 4 |
| r2 | 2, 6, 10, 14 | 7, M, 2, N |
| r3 | 3, 7, 11, 15 | K, 9, T, P |

**Kod: `VL7KQ3M9ZX2TB4NP`**

## 4. Qadam 4 — importBlob heap overflow

`struct = calloc(1, 0xf0)`: `+0x08` record, `+0x48` handler pointer (`0x2310 = reportGuard`), `+0x50` report buferi. Kind 1: `memcpy(struct+8, blob+12, rec_len)` — struct chegarasi tekshirilmaydi; `rec_len >= 72` → handler overwrite. Kind 2: `handler=%p guard=%d enrolled=%d protocol=%s` — PIE base leak.

## 5. Qadam 5 — Flag (ARM, to‘g‘rilangan)

Faqat ARM `lib/arm64-v8a/libshell.so @ 0x1098` da (VM programdan keyin, SHA-256 K-jadvaldan oldin) 8 ta int32:

```
-17, -19, 15, 13, 25, 14, -7, -18
```

Kod hech qayerda `0x1098` ni chaqirmaydi. Flag — **to‘g‘ridan-to‘g‘ri qo‘shish, mod yo‘q**:

```python
flag = ''.join(chr(ord(code[i % 4]) + delta) for i, delta in enumerate(deltas))
# V-17=E, L-19=9, 7+15=7, K+13=X, Q+25=o, 3+14=Z, M-7=0, 9-18=9
```

→ **`0xV01D{E9FXoZ09}`**

## 6. Tuzatish

`vl_work/solve.py` so‘nggi qismidagi Vigenère mod-26 (`chr(97+d)` → mod 26) olib tashlanib, yuqoridagi formula qo‘yilsa, `cd vl_work && python3 solve.py` `FLAG: 0xV01D{E9FXoZ09}` chiqaradi.
