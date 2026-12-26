# Bypass CTF 2026 — Writeups & Solvers

> [← Back to all CTFs](../README.md)

Complete, detailed writeups, standalone solver scripts, intermediate verification artifacts, and original challenge files for **16 solved challenges (2,300 points)** from **Bypass CTF 2026** (AIT Pune).

## Solved Challenges Summary

| # | Category | Challenge | Points | Author | Writeup | Flag |
| :-: | --- | --- | :-: | --- | --- | --- |
| 1 | Crypto | **The Broken Compass** | 150 | `4N5H-007` | [writeup.md](crypto/the-broken-compass/writeup.md) | `BYPASS_CTF{IT_WAS_TURNING_GRILLE_CIPHER_007}` |
| 2 | Crypto | **The Vaccine Courier** | 100 | `jasuskixd` | [writeup.md](crypto/the-vaccine-courier/writeup.md) | `BYPASS_CTF{50m3wh3r3_83y0nd_7h3_w4ll}` |
| 3 | Forensics | **Dead Air Hymn** | 200 | `jasuskixd` | [writeup.md](forensics/dead-air-hymn/writeup.md) | `BYPASS_CTF{dead_air_hymn_1d946854842a069aa56e4dec90da72fb}` |
| 4 | Forensics | **Firefly Radio Silence** | 150 | `jasuskixd` | [writeup.md](forensics/firefly-radio-silence/writeup.md) | `BYPASS_CTF{7h3_57471c_l34rn3d_70_51n9}` |
| 5 | Forensics | **Quarantine Ward Six** | 100 | `jasuskixd` | [writeup.md](forensics/quarantine-ward-six/writeup.md) | `BYPASS_CTF{7h3_d00r5_cl053d_47_d4wn}` |
| 6 | Forensics | **The Last Exposure** | 100 | `4N5H-007` | [writeup.md](forensics/the-last-exposure/writeup.md) | `BYPASS_CTF{th3_c4m3r4_n3v3r_bl1nk3d}` |
| 7 | Forensics | **WLF Courier Intercept** | 100 | `jasuskixd` | [writeup.md](forensics/wlf-courier-intercept/writeup.md) | `BYPASS_CTF{7h3_3mp7y_ch4nn3l_r3m41n5}` |
| 8 | Hardware | **Emergency Interlock** | 100 | `jasuskixd` | [writeup.md](hardware/emergency-interlock/writeup.md) | `BYPASS_CTF{0n3_m0r3_h34r78347}` |
| 9 | Hardware | **Feral Circuit** | 200 | `jasuskixd` | [writeup.md](hardware/feral-circuit/writeup.md) | `BYPASS_CTF{feral_circuit_73fbfc602356d5cc79253748c5511ec1}` |
| 10 | Hardware | **Saint Mary's Circuit** | 150 | `jasuskixd` | [writeup.md](hardware/saint-marys-circuit/writeup.md) | `BYPASS_CTF{7h3_pul53_r3fu53d_70_d13}` |
| 11 | Misc | **Cordyceps Census** | 200 | `jasuskixd` | [writeup.md](misc/cordyceps-census/writeup.md) | `BYPASS_CTF{cordyceps_census_d2cb6be32e9057854b43abc5ade69799}` |
| 12 | Misc | **Seraphite Headcount** | 100 | `jasuskixd` | [writeup.md](misc/seraphite-headcount/writeup.md) | `BYPASS_CTF{n0_0n3_15_ju57_4_num83r}` |
| 13 | Reverse | **Firefly Infected Trials** | 150 | `jasuskixd` | [writeup.md](reverse/firefly-infected-trials/writeup.md) | `BYPASS_CTF{7h3_1mp05518l3_m4ch1n3_dr34m3d}` |
| 14 | Reverse | **Hollow Automaton** | 200 | `jasuskixd` | [writeup.md](reverse/hollow-automaton/writeup.md) | `BYPASS_CTF{hollow_automaton_02be89f94ee7acaa85671ca7c3b50e9f}` |
| 15 | Steganography | **The Colours We Lost** | 150 | `4N5H-007` | [writeup.md](steganography/the-colours-we-lost/writeup.md) | `BYPASS_CTF{18.607,73.875}` |
| 16 | Steganography | **The Drawer Ledger** | 150 | `jasuskixd` | [writeup.md](steganography/the-drawer-ledger/writeup.md) | `BYPASS_CTF{l457_5p00n_54v3d_c1v1l1z4710n}` |

**Total Points Documented:** `2,300`

---

## Repository Structure

```text
bypass-ctf-2026/
├── README.md
├── crypto/
│   ├── the-broken-compass/
│   └── the-vaccine-courier/
├── forensics/
│   ├── dead-air-hymn/
│   ├── firefly-radio-silence/
│   ├── quarantine-ward-six/
│   ├── the-last-exposure/
│   └── wlf-courier-intercept/
├── hardware/
│   ├── emergency-interlock/
│   ├── feral-circuit/
│   └── saint-marys-circuit/
├── misc/
│   ├── cordyceps-census/
│   └── seraphite-headcount/
├── reverse/
│   ├── firefly-infected-trials/
│   └── hollow-automaton/
└── steganography/
    ├── the-colours-we-lost/
    └── the-drawer-ledger/
```

Each task folder contains:
- `writeup.md` — Detailed technical analysis, mathematical derivations, complete stage/record inventories, and flag verification.
- `challenge/` — Original challenge artifact(s).
- `solve/` — Solver scripts (Python, C, C++), helpers, and verified stage caches.
- `assets/` — Extracted visual forensic/steganographic evidence images (where applicable).
