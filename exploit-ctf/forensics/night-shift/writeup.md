# 09 — Night Shift (SIDE B, 8 qism)

| | |
|---|---|
| Fayl | `NightShift.rar` (3.6 GB, parol `ql-qUMLJ5fx7MqrjWuObuNfBgw_iY1iQ`) → `NightShift.zip` (8.0 GiB) |
| Holat | 🟡 1/8 ✅ · 2–8 qoidalari quyida, javoblar papkada qisman (`ns_work/`) |
| Tekshirgich | `START.html`: `SHA-256("SB26-recut/<n>/<JAVOB>")` (katta harf, bo‘shliqlarsiz) |

## Umumiy

`studio/` (GPIO/tie/sync/cue.db/uplink.pcap), `raid/` (quad.raw 8 GiB + ddrescue/bench/linecheck), `booth/` (cache.prn + router.log + service.txt), `pbx/` (99 ta WAV + latch.csv + ports.csv). Qoidalar arabcha; `shift.txt`, `service.txt`, `rules.txt`, `field.txt` da. Asl DB ga tegmasdan nusxada ishlash kerak.

## Qism 1 ✅ — Who was on air?

Javob: `0xV01D{9|19748|21:00:10.000}` (kalit `29121b1d…`).

1. `tie.log`: faqat `take OK` tanlovni o‘zgartiradi. 21:00:06.400 gacha node 4, 21:00:06.400–21:00:28.102 node 9, keyin node 4.
2. `gpio.ring`: 320 bayt = 40 ta yozuv `u16 seq, u32 tick24, u8 node, u8 mask` (LE). Halqa tartibi `10…23, 65520…65535, 0…9` — `seq` ning u16 aylanishi bo‘yicha saralash.
3. `sync.csv`: faqat **GPS** nuqtalar (HOLD tashlanadi). Node 9: 1000.2 Hz, node 4: 999.9 Hz. `UTC = anchor + ((tick − anchor_raw) mod 2^24) / freq`.
4. Saralash qoidalari: lamp ko‘tarilishi `program` yoqilgan paytda, tanlangan taxtada, lamp+program kamida 0.5 s, lamp o‘chishi < 50 ms bo‘lsa bounce (birinchi qirra saqlanadi).
5. G‘olib: seq 12, node 9, tick 19748 → `(19748 − 16766958) mod 2^24 = 30006`; `30006 / 1000.2 = 30.000 s` → 21:00:10.000. Keyingi 24 ms lik o‘chish bounce.

## Qism 2 — cue.db / uplink.pcap

Format: `revision|channel|slot|cart|gen` (kalit `4d152706…`). `cue.db` (node 9, nusxada): `state.program → patch.ch`, o‘rnatish `state.tick24` da. `uplink.pcap` (UDP 5066, Q2): fragment header `Q2 + tx u16 (network order) + index u8 + count u8`; har `tx` dan bitta zlib stream; load xabari: cart (3 bayt hex) + gen u8 + tick24 u32 + 4 ta `(second u32, count u16)` + CRC32 (decompressed payload ustida); rack javobi `QK + tx + CRC32 + decision tick24 + status u8` (0 = accept). Eng oxirgi accept g‘alaba qozonadi.

## Qism 3 — QK load

Format: `port|tx|tick|crc|start+count|start+count|start+count|start+count` (kalit `e5c30c5c…`). `ns_work/cart12.raw` (768 KB) — 12-sonli cart chiqishi.

## Qism 4 — RAID

Format: `A0,A1,A2,A3|step|B0,B1,B2,B3|step|s1,s2,...` (kalit `b194b544…`). `quad.raw` 4×2 GiB; banklar read-order da (`bench.log`: H27 G10 C81 F92); row 65536 bayt; har logical row: `3s, 3s+1, 3s+2` + XOR; parity aylanib, har row da 1 qadam; zonalar `0x4000` stripe dan; faqat `saved` pointerlar; `linecheck.csv` — raw second ustida CRC32.

## Qism 5 — Booth printer (FSK)

Format: `hash16|seq|roll|job` (kalit `619b0d59…`). FSK 512 bit/s: 2048 Hz = 0, 4096 Hz = 1, LSB-first, sync `55 55 55 55 D3 91` + u16 seq, u8 op, u8 roll, u16 job + CRC32. `cache.prn` strip header: roll u8, job u16, strip u8, mode u8, compressed_length u16 + zlib; weld = 24 strip, mode 1 = XOR previous decoded (birinchi — oq). 384 nuqta kenglik, LSB ustda, 1 = ink. Javob: 12 soniya PCM SHA-256 ning birinchi 16 hex + oxirgi bekor qilinmagan print seq/roll/job.

## Qism 6 — Replay matrix

Format: `X-00|digits|S0000|tx|sample|X-00` (kalit `3d61e44a…`). `router.log` tx lar: `UNITY`/`SWAP`/`COMMIT`/`ABORT`, batch `COMMIT` da qo‘llaniladi, `ABORT` bekor qiladi. Chetan 2–10 soniyada o‘zgargan output manbasini topish; `sample` = kart boshidan birinchi o‘zgarish oniy (samples).

## Qism 7 — Caller playback

Format: `ref|offset|rate|sign|ref|offset|rate|sign` (kalit `0cc0459f…`). Headlar 999/1000/1001‰: sample `n` → `offset + rate*n/1000` (linear interpolation). Pearson korrelyatsiyasining eng katta mutlaq qiymati to‘liq oynada; offset — butun sample.

## Qism 8 — PBX final

Format: `first|second|time_us|gap_us|tail_digits` (kalit `4e4f36f6…`). Faqat AIR + winner group; har WAV: 10 s o‘yin + 6 s DTMF; `counter0` = tonlar boshidagi birinchi sample, `counter_end` = fayl oxiri; `latch.csv` — musobaqa ochilishidan µs. Audio gate sssitni tozalaydi; press ≥ 984 sample; birinchi 5 press; DTMF telefon tartibi. Har kanal ikki kalibrlash nuqtasi bilan solishtiriladi.

## Holat

`ns_work/` da: `pbx_digits.json` (96 ta WAV digitlari), `tickets/R{4,5}_*.png` (print strip tasvirlari), `cart12.raw` — lekin 2–8 javoblar yozilmagan. Part 1 writeupi: `WRITEUP-night-shift-part1.md`.
