# 32 — Zugzwang

| | |
|---|---|
| Fayl | `Zugzwang.exe` (PE32+, MinGW, 9 section, COFF symbol table saqlangan) |
| Flag | `0xV01D{zugzwang_statickey_pawn}` |
| Solver | `solve_zugzwang.py` (faqat stdlib) |

## 1. Qadam 1 — COFF symbol table

PDB olib tashlangan bo‘lsa ham COFF symbol table overlay da: `ZZ_STATIC_SESSION_KEY` manzilini topish bepul.

## 2. Qadam 2 — `main` (`0x140003C20`)

`session_is_stable()` (17 anti-debug tekshiruv) → statik kalitni VM larga yuborish → banner + transcript → 3 urinish. Yutuq sharti **faqat**: `zz_vm1_run(input) == zz_vm1_run(ZZ_STATIC_SESSION_KEY)`. `vm0`/`vm2` mos kelsa — cheksiz halqa (`zz_stage_a` / `zz_stage_b`, `Sleep(700)`). `alignment` — popcount o‘xshashligi, progress emas.

## 3. Qadam 3 — VM lar

Uchala VM LCG-shifrlangan bayt-koddan boshlanadi (FNV-1a tekshiruvi). `vm0`/`vm2` — to‘g‘ridan-to‘g‘ri algoritm (teskari tartibda, rol/add/mul). `vm1` — stack VM (64 stack, 8 local, 1732 bayt bytecode), asosiy halqa: `s0..s3` akkumulyatorlari, keyin uzunlik aralashtirish.

## 4. Qadam 4 — Kalit

`.rdata` da oddiy matn: `0xV01D{zugzwang_statickey_pawn}` (VA `0x1400064E0`, file offset `0x3EE0`). O‘sha kalitni kiritish: `vm1(input) == vm1(static)` — trivial preimage. Maskalar `0x5A5A5A5A`/`0xA5A5A5A5` ≠ 0, shuning uchun qopqonlar yolg‘on.

```bash
python3 solve_zugzwang.py --vm --verify
printf '0xV01D{zugzwang_statickey_pawn}\n' | wine Zugzwang.exe   # Checkmate / EXIT 0
```
