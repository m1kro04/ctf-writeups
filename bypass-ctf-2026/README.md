# Bypass CTF 2026 — Writeups & Solvers

> [← Back to all CTFs](../README.md)

Complete, detailed writeups (covering initial reconnaissance, exact mathematical/forensic/hardware/binary reasoning, tools and libraries used, compiled C/C++ accelerators, complete per-stage inventories, and reproduction steps), portable solver scripts, visual evidence, and original challenge files for all **29 solved challenges (4,600 points)** across all **9 official categories** from **Bypass CTF 2026** (AIT Pune).

## Solved Challenges Summary

| # | Official Category | Challenge | Points | Author | Writeup | Flag |
| :-: | --- | --- | :-: | --- | --- | --- |
| 1 | Cryptography | **The Vaccine Courier** | 100 | `jasuskixd` | [writeup.md](crypto/the-vaccine-courier/writeup.md) | `BYPASS_CTF{50m3wh3r3_83y0nd_7h3_w4ll}` |
| 2 | Cryptography | **The Broken Compass** | 150 | `4N5H-007` | [writeup.md](crypto/the-broken-compass/writeup.md) | `BYPASS_CTF{IT_WAS_TURNING_GRILLE_CIPHER_007}` |
| 3 | Cryptography | **Forbidden Signal** | 150 | — | [writeup.md](crypto/forbidden-signal/writeup.md) | `BYPASS_CTF{053407e2800721e405e47803e978b8a6}` |
| 4 | Cryptography | **VANTAGE** | 200 | — | [writeup.md](crypto/vantage/writeup.md) | `BYPASS_CTF{4ff1n3_c1ph3r_f4k3_sb0x_l1n34r_br34k_129_qu3r13s}` |
| 5 | Forensics | **Quarantine Ward Six** | 100 | `jasuskixd` | [writeup.md](forensics/quarantine-ward-six/writeup.md) | `BYPASS_CTF{7h3_d00r5_cl053d_47_d4wn}` |
| 6 | Forensics | **WLF Courier Intercept** | 100 | `jasuskixd` | [writeup.md](forensics/wlf-courier-intercept/writeup.md) | `BYPASS_CTF{7h3_3mp7y_ch4nn3l_r3m41n5}` |
| 7 | Forensics | **Firefly Radio Silence** | 150 | `jasuskixd` | [writeup.md](forensics/firefly-radio-silence/writeup.md) | `BYPASS_CTF{7h3_57471c_l34rn3d_70_51n9}` |
| 8 | Forensics | **FEDRA Blackout Logs** | 150 | `jasuskixd` | [writeup.md](forensics/fedra-blackout-logs/writeup.md) | `BYPASS_CTF{7h3_c17y_n3v3r_w0k3}` |
| 9 | Hardware | **Feral Circuit** | 200 | `jasuskixd` | [writeup.md](hardware/feral-circuit/writeup.md) | `BYPASS_CTF{feral_circuit_73fbfc602356d5cc79253748c5511ec1}` |
| 10 | Hardware | **The Last Witness** | 250 | `jasuskixd` | [writeup.md](hardware/the-last-witness/writeup.md) | `BYPASS_CTF{9a549df95f703b1ba88fcc1f1137edc48697ca629dc99dc12a2ce4c726b2729f}` |
| 11 | Miscellaneous | **Seraphite Headcount** | 100 | `jasuskixd` | [writeup.md](misc/seraphite-headcount/writeup.md) | `BYPASS_CTF{n0_0n3_15_ju57_4_num83r}` |
| 12 | Miscellaneous | **Firefly Infected Trials** | 150 | `jasuskixd` | [writeup.md](misc/firefly-infected-trials/writeup.md) | `BYPASS_CTF{7h3_1mp05518l3_m4ch1n3_dr34m3d}` |
| 13 | Miscellaneous | **WLF Roll Call** | 150 | `jasuskixd` | [writeup.md](misc/wlf-roll-call/writeup.md) | `BYPASS_CTF{3v3ry_m1551n9_f4c3_m4773r3d}` |
| 14 | Miscellaneous | **Cordyceps Census** | 200 | `jasuskixd` | [writeup.md](misc/cordyceps-census/writeup.md) | `BYPASS_CTF{cordyceps_census_d2cb6be32e9057854b43abc5ade69799}` |
| 15 | OSINT | **The Forgotten Supply Cache** | 150 | `4N5H-007` | [writeup.md](osint/the-forgotten-supply-cache/writeup.md) | `BYPASS_CTF{7_eleven}` |
| 16 | Pwn | **Cuttlefish** | 100 | `devjr` | [writeup.md](pwn/cuttlefish/writeup.md) | `BYPASS_CTF{ink_vm_r4w_curs0r_oob_st4ck_r0p_f93cff54}` |
| 17 | Pwn | **Reliquary** | 150 | `devjr` | [writeup.md](pwn/reliquary/writeup.md) | `BYPASS_CTF{sl4b_uaf_d3r1v3d_l34ks_orw_345b817a}` |
| 18 | Reverse Engineering | **Emergency Interlock** | 100 | `jasuskixd` | [writeup.md](reverse/emergency-interlock/writeup.md) | `BYPASS_CTF{0n3_m0r3_h34r78347}` |
| 19 | Reverse Engineering | **Saint Mary's Circuit** | 150 | `jasuskixd` | [writeup.md](reverse/saint-marys-circuit/writeup.md) | `BYPASS_CTF{7h3_pul53_r3fu53d_70_d13}` |
| 20 | Reverse Engineering | **Hollow Automaton** | 200 | `jasuskixd` | [writeup.md](reverse/hollow-automaton/writeup.md) | `BYPASS_CTF{hollow_automaton_02be89f94ee7acaa85671ca7c3b50e9f}` |
| 21 | Reverse Engineering | **tweaked** | 200 | `devjr` | [writeup.md](reverse/tweaked/writeup.md) | `BYPASS_CTF{tw34k3d_sb0x_n0t_4es_tr4c3_m3_1f_u_c4n}` |
| 22 | Reverse Engineering | **Clockwork Requiem** | 250 | `jasuskixd` | [writeup.md](reverse/clockwork-requiem/writeup.md) | `BYPASS_CTF{clockwork_requiem_f38c7f1ac5e4b2e2c79f95b27d2120c6}` |
| 23 | Reverse Engineering | **The Machine That Never Ran** | 250 | — | [writeup.md](reverse/the-machine-that-never-ran/writeup.md) | `BYPASS_CTF{the_machine_that_never_ran_remembers_who_moved_first}` |
| 24 | Steganography | **The Last Exposure** | 100 | `4N5H-007` | [writeup.md](steganography/the-last-exposure/writeup.md) | `BYPASS_CTF{th3_c4m3r4_n3v3r_bl1nk3d}` |
| 25 | Steganography | **The Colours We Lost** | 150 | `4N5H-007` | [writeup.md](steganography/the-colours-we-lost/writeup.md) | `BYPASS_CTF{18.607,73.875}` |
| 26 | Steganography | **The Drawer Ledger** | 150 | `jasuskixd` | [writeup.md](steganography/the-drawer-ledger/writeup.md) | `BYPASS_CTF{l457_5p00n_54v3d_c1v1l1z4710n}` |
| 27 | Steganography | **Butter+Flyyy** | 150 | `Jack Sparrow` | [writeup.md](steganography/butter-flyyy/writeup.md) | `BYPASS_CTF{YOu_GOt_FlaG}` |
| 28 | Steganography | **Dead Air Hymn** | 200 | `jasuskixd` | [writeup.md](steganography/dead-air-hymn/writeup.md) | `BYPASS_CTF{dead_air_hymn_1d946854842a069aa56e4dec90da72fb}` |
| 29 | Web | **Build Games** | 100 | `devjr` | [writeup.md](web/build-games/writeup.md) | `BYPASS_CTF{1d0r_pl4y3r_l0ck3r_1d_sw4p}` |

**Total Points Documented:** `4,600` (29/29 solved challenges)

---

## Repository Structure

```text
bypass-ctf-2026/
├── README.md
├── crypto/
│   ├── forbidden-signal/
│   ├── the-broken-compass/
│   ├── the-vaccine-courier/
│   └── vantage/
├── forensics/
│   ├── fedra-blackout-logs/
│   ├── firefly-radio-silence/
│   ├── quarantine-ward-six/
│   └── wlf-courier-intercept/
├── hardware/
│   ├── feral-circuit/
│   └── the-last-witness/
├── misc/
│   ├── cordyceps-census/
│   ├── firefly-infected-trials/
│   ├── seraphite-headcount/
│   └── wlf-roll-call/
├── osint/
│   └── the-forgotten-supply-cache/
├── pwn/
│   ├── cuttlefish/
│   └── reliquary/
├── reverse/
│   ├── clockwork-requiem/
│   ├── emergency-interlock/
│   ├── hollow-automaton/
│   ├── saint-marys-circuit/
│   ├── the-machine-that-never-ran/
│   └── tweaked/
├── steganography/
│   ├── butter-flyyy/
│   ├── dead-air-hymn/
│   ├── the-colours-we-lost/
│   ├── the-drawer-ledger/
│   └── the-last-exposure/
└── web/
    └── build-games/
```

Each challenge folder contains:
- `writeup.md` — Comprehensive technical writeup covering reconnaissance, tools & libraries used, why each mathematical/algorithmic/exploitation approach was chosen, full stage/record tables, reproduction steps, and flag verification.
- `challenge/` — Original challenge artifact(s) (where local handouts were provided).
- `solve/` — Portable solver scripts (Python, C, C++), helpers, and verified stage caches.
- `assets/` — Extracted visual forensic, steganographic, and OSINT evidence images (where applicable).
