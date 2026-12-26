# Bypass CTF 2026 — Writeups & Solvers

> [← Back to all CTFs](../README.md)

Complete, detailed writeups (covering initial reconnaissance, exact mathematical/forensic reasoning, tools and libraries used, compiled C/C++ accelerators, complete per-stage inventories, and reproduction steps), solver scripts, visual evidence, and original challenge files for all **17 solved challenges (2,450 points)** across all **7 official categories** from **Bypass CTF 2026** (AIT Pune).

## Solved Challenges Summary

| # | Official Category | Challenge | Points | Author | Writeup | Flag |
| :-: | --- | --- | :-: | --- | --- | --- |
| 1 | Cryptography | **The Vaccine Courier** | 100 | `jasuskixd` | [writeup.md](crypto/the-vaccine-courier/writeup.md) | `BYPASS_CTF{50m3wh3r3_83y0nd_7h3_w4ll}` |
| 2 | Cryptography | **The Broken Compass** | 150 | `4N5H-007` | [writeup.md](crypto/the-broken-compass/writeup.md) | `BYPASS_CTF{IT_WAS_TURNING_GRILLE_CIPHER_007}` |
| 3 | Forensics | **Quarantine Ward Six** | 100 | `jasuskixd` | [writeup.md](forensics/quarantine-ward-six/writeup.md) | `BYPASS_CTF{7h3_d00r5_cl053d_47_d4wn}` |
| 4 | Forensics | **WLF Courier Intercept** | 100 | `jasuskixd` | [writeup.md](forensics/wlf-courier-intercept/writeup.md) | `BYPASS_CTF{7h3_3mp7y_ch4nn3l_r3m41n5}` |
| 5 | Forensics | **Firefly Radio Silence** | 150 | `jasuskixd` | [writeup.md](forensics/firefly-radio-silence/writeup.md) | `BYPASS_CTF{7h3_57471c_l34rn3d_70_51n9}` |
| 6 | Hardware | **Feral Circuit** | 200 | `jasuskixd` | [writeup.md](hardware/feral-circuit/writeup.md) | `BYPASS_CTF{feral_circuit_73fbfc602356d5cc79253748c5511ec1}` |
| 7 | Miscellaneous | **Seraphite Headcount** | 100 | `jasuskixd` | [writeup.md](misc/seraphite-headcount/writeup.md) | `BYPASS_CTF{n0_0n3_15_ju57_4_num83r}` |
| 8 | Miscellaneous | **Firefly Infected Trials** | 150 | `jasuskixd` | [writeup.md](misc/firefly-infected-trials/writeup.md) | `BYPASS_CTF{7h3_1mp05518l3_m4ch1n3_dr34m3d}` |
| 9 | Miscellaneous | **Cordyceps Census** | 200 | `jasuskixd` | [writeup.md](misc/cordyceps-census/writeup.md) | `BYPASS_CTF{cordyceps_census_d2cb6be32e9057854b43abc5ade69799}` |
| 10 | OSINT | **The Forgotten Supply Cache** | 150 | `4N5H-007` | [writeup.md](osint/the-forgotten-supply-cache/writeup.md) | `BYPASS_CTF{7_eleven}` |
| 11 | Reverse Engineering | **Emergency Interlock** | 100 | `jasuskixd` | [writeup.md](reverse/emergency-interlock/writeup.md) | `BYPASS_CTF{0n3_m0r3_h34r78347}` |
| 12 | Reverse Engineering | **Saint Mary's Circuit** | 150 | `jasuskixd` | [writeup.md](reverse/saint-marys-circuit/writeup.md) | `BYPASS_CTF{7h3_pul53_r3fu53d_70_d13}` |
| 13 | Reverse Engineering | **Hollow Automaton** | 200 | `jasuskixd` | [writeup.md](reverse/hollow-automaton/writeup.md) | `BYPASS_CTF{hollow_automaton_02be89f94ee7acaa85671ca7c3b50e9f}` |
| 14 | Steganography | **The Last Exposure** | 100 | `4N5H-007` | [writeup.md](steganography/the-last-exposure/writeup.md) | `BYPASS_CTF{th3_c4m3r4_n3v3r_bl1nk3d}` |
| 15 | Steganography | **The Colours We Lost** | 150 | `4N5H-007` | [writeup.md](steganography/the-colours-we-lost/writeup.md) | `BYPASS_CTF{18.607,73.875}` |
| 16 | Steganography | **The Drawer Ledger** | 150 | `jasuskixd` | [writeup.md](steganography/the-drawer-ledger/writeup.md) | `BYPASS_CTF{l457_5p00n_54v3d_c1v1l1z4710n}` |
| 17 | Steganography | **Dead Air Hymn** | 200 | `jasuskixd` | [writeup.md](steganography/dead-air-hymn/writeup.md) | `BYPASS_CTF{dead_air_hymn_1d946854842a069aa56e4dec90da72fb}` |

**Total Points Documented:** `2,450` (17/17 solved challenges)

---

## Repository Structure

```text
bypass-ctf-2026/
├── README.md
├── crypto/
│   ├── the-broken-compass/
│   └── the-vaccine-courier/
├── forensics/
│   ├── firefly-radio-silence/
│   ├── quarantine-ward-six/
│   └── wlf-courier-intercept/
├── hardware/
│   └── feral-circuit/
├── misc/
│   ├── cordyceps-census/
│   ├── firefly-infected-trials/
│   └── seraphite-headcount/
├── osint/
│   └── the-forgotten-supply-cache/
├── reverse/
│   ├── emergency-interlock/
│   ├── hollow-automaton/
│   └── saint-marys-circuit/
└── steganography/
    ├── dead-air-hymn/
    ├── the-colours-we-lost/
    ├── the-drawer-ledger/
    └── the-last-exposure/
```

Each challenge folder contains:
- `writeup.md` — Comprehensive technical writeup covering reconnaissance, tools & libraries used, why each mathematical/algorithmic approach was chosen, full stage/record tables, reproduction steps, and flag verification.
- `challenge/` — Original challenge artifact(s).
- `solve/` — Solver scripts (Python, C, C++), helpers, and verified stage caches.
- `assets/` — Extracted visual forensic, steganographic, and OSINT evidence images (where applicable).
