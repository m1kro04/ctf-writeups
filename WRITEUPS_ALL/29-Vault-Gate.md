# 29 — Vault Gate

| | |
|---|---|
| Fayl | `Vault Gate` (ELF 32-bit i386, stripped, 6 121 100 bayt) |
| Holat | 🔴 **Haligacha yopiq** (2026-12-31 holat) |
| Yondashuv | `emu.py`, `emu2.py` (Unicorn), `tracer*.c`, `fixseed.c` |

## 1. Nima ma’lum

- PIN buffer `0x861e1b0`; qemu core dump lar (`qemu_Vault Gate_*.core`, har biri 17 154 048 bayt) bor.
- Kod `0x8048000` dan `0x88000000` heap ga nusxalanadi (sbrk).
- Signal handlerlar: SIGSEGV → `0x8049137`, SIGILL → `0x80490b0` (`esp = mem[0x841e1c0]; jmp *0x861e264`).
- Holat xujayralari: `0x841e1e8` (idx), `0x841e1ec` (phase), `0x861e3a0` (flag0), `0x80750dc`.

## 2. Qadam 1 — Unicorn emulyatsiyasi

`emu.py` / `emu2.py`: PT_LOAD segmentlar map qilinadi, page 0 atayin unmapped (SIGSEGV trap), GOT sentinelga (`0xf7000000` …), PLT (`0x8049010` … `0x80490a0`) hook qilinadi: `open, getpid, write, read, gettimeofday, sigaction, sbrk, clock, close, exit`. Dump qilingan xotira (`/tmp/mem.bin`) va reglar (`/tmp/regs.txt`) qayta tiklanadi, `0x806cc5a` dan boshlanadi. `input_reads` — PINBUF dan o‘qilgan baytlar.

## 3. Qadam 2 — Tracer

`tracer.c … tracer4.c`, `tracer_count.c` — ptrace hardware-watchpoint asosida izlash (watchpoint `0x841e1e8` yozuvi, `0x861e170..0x861e190`, `0x88000000` heap yozuvlari). `fixseed.c` — seedni fiks qilish.

## 4. Qolgan ish

PIN uzunligi, har fazada qaysi bayt o‘qilishi, `phase` o‘zgarish shartlari hali aniqlanmagan. Flag yozilmagan — topilgan flagni shu yerda yozish kerak.
