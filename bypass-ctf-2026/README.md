# Bypass CTF 2026 — Writeups & Solvers

> [← Back to all CTFs](../README.md)

Complete, detailed writeups (covering initial reconnaissance, exact mathematical/forensic/hardware/binary reasoning, tools and libraries used, compiled C/C++ accelerators, complete per-stage inventories, and reproduction steps), portable solver scripts, visual evidence, and original challenge files for all **66 solved challenges (10,700 points)** across all **9 official categories** from **Bypass CTF 2026** (AIT Pune).

## Solved Challenges Summary

| # | Official Category | Challenge | Points | Author | Writeup | Flag |
| :-: | --- | --- | :-: | --- | --- | --- |
| 1 | Cryptography | **Marlene's Ledger** | 100 | `jasuskixd` | [writeup.md](crypto/marlenes-ledger/writeup.md) | `BYPASS_CTF{m3rcy_w45_n3v3r_4_num83r}` |
| 2 | Cryptography | **The Vaccine Courier** | 100 | `jasuskixd` | [writeup.md](crypto/the-vaccine-courier/writeup.md) | `BYPASS_CTF{50m3wh3r3_83y0nd_7h3_w4ll}` |
| 3 | Cryptography | **Cordyceps Transmission** | 150 | `jasuskixd` | [writeup.md](crypto/cordyceps-transmission/writeup.md) | `BYPASS_CTF{4_wh15p3r_5urv1v3d_7h3_5p0r35}` |
| 4 | Cryptography | **Forbidden Signal** | 150 | `Jack Sparrow` | [writeup.md](crypto/forbidden-signal/writeup.md) | `BYPASS_CTF{053407e2800721e405e47803e978b8a6}` |
| 5 | Cryptography | **Half a key** | 150 | `Jack Sparrow` | [writeup.md](crypto/half-a-key/writeup.md) | `BYPASS_CTF{c0ppersm1th_sees_th3_h4lf_y0u_h1d}` |
| 6 | Cryptography | **PALIMPSEST** | 150 | `devjr` | [writeup.md](crypto/palimpsest/writeup.md) | `BYPASS_CTF{the_quill_remembers_which_way_it_last_turned}` |
| 7 | Cryptography | **Salt Lake Cipher** | 150 | `jasuskixd` | [writeup.md](crypto/salt-lake-cipher/writeup.md) | `BYPASS_CTF{7h3_7ru7h_5urv1v35_7h3_f1r3}` |
| 8 | Cryptography | **The Broken Compass** | 150 | `4N5H-007` | [writeup.md](crypto/the-broken-compass/writeup.md) | `BYPASS_CTF{IT_WAS_TURNING_GRILLE_CIPHER_007}` |
| 9 | Cryptography | **The Shifting Transmission** | 150 | `4N5H-007` | [writeup.md](crypto/the-shifting-transmission/writeup.md) | `BYPASS_CTF{ashes_remember_every_footstep_through_the_snow}` |
| 10 | Cryptography | **Firefly Archive** | 200 | `jasuskixd` | [writeup.md](crypto/firefly-archive/writeup.md) | `BYPASS_CTF{second_order_descent_7497eb5d25611640406119fd7a02f154}` |
| 11 | Cryptography | **number station** | 200 | `Jack Sparrow` | [writeup.md](crypto/number-station/writeup.md) | `BYPASS_CTF{sm00th_ord3rs_sp1ll_th3_wh0le_s3cr3t}` |
| 12 | Cryptography | **Obsidian Lattice** | 200 | `jasuskixd` | [writeup.md](crypto/obsidian-lattice/writeup.md) | `BYPASS_CTF{obsidian_lattice_585116ffe1087faf5185db9c00b2f23a}` |
| 13 | Cryptography | **The Last Ration** | 200 | `jasuskixd` | [writeup.md](crypto/the-last-ration/writeup.md) | `BYPASS{the_last_ration_off_western_avenue_8d168f7023313690cb5ae2066e48d87c}` |
| 14 | Cryptography | **VANTAGE** | 200 | `devjr` | [writeup.md](crypto/vantage/writeup.md) | `BYPASS_CTF{4ff1n3_c1ph3r_f4k3_sb0x_l1n34r_br34k_129_qu3r13s}` |
| 15 | Cryptography | **When the Network Went Dark** | 200 | `jasuskixd` | [writeup.md](crypto/when-the-network-went-dark/writeup.md) | `BYPASS{the_infection_outlived_the_network_bb44fd920c4bb893a5893dbd70065310}` |
| 16 | Cryptography | **Ferrite Cathedral** | 250 | `jasuskixd` | [writeup.md](crypto/ferrite-cathedral/writeup.md) | `BYPASS_CTF{ferrite_cathedral_37dce52831380bc71f42511bdab8c12c}` |
| 17 | Forensics | **A Photograph for Sarah** | 100 | `jasuskixd` | [writeup.md](forensics/a-photograph-for-sarah/writeup.md) | `BYPASS_CTF{4_m3m0ry_7h3_w0rld_c4nn07_3r453}` |
| 18 | Forensics | **Joel's Tuning Fork** | 100 | `jasuskixd` | [writeup.md](forensics/joels-tuning-fork/writeup.md) | `BYPASS_CTF{qu137_57r1n95_571ll_51n9}` |
| 19 | Forensics | **Quarantine Ward Six** | 100 | `jasuskixd` | [writeup.md](forensics/quarantine-ward-six/writeup.md) | `BYPASS_CTF{7h3_d00r5_cl053d_47_d4wn}` |
| 20 | Forensics | **WLF Courier Intercept** | 100 | `jasuskixd` | [writeup.md](forensics/wlf-courier-intercept/writeup.md) | `BYPASS_CTF{7h3_3mp7y_ch4nn3l_r3m41n5}` |
| 21 | Forensics | **Boston Ash Archive** | 150 | `jasuskixd` | [writeup.md](forensics/boston-ash-archive/writeup.md) | `BYPASS_CTF{c1nd3r5_c4nn07_8ury_7ru7h}` |
| 22 | Forensics | **FEDRA Blackout Logs** | 150 | `jasuskixd` | [writeup.md](forensics/fedra-blackout-logs/writeup.md) | `BYPASS_CTF{7h3_c17y_n3v3r_w0k3}` |
| 23 | Forensics | **Firefly Darkroom** | 150 | `jasuskixd` | [writeup.md](forensics/firefly-darkroom/writeup.md) | `BYPASS_CTF{wh47_7h3_l19h7_l3f7_83h1nd}` |
| 24 | Forensics | **Firefly Radio Silence** | 150 | `jasuskixd` | [writeup.md](forensics/firefly-radio-silence/writeup.md) | `BYPASS_CTF{7h3_57471c_l34rn3d_70_51n9}` |
| 25 | Forensics | **Greyhaven: The Last Evacuation** | 150 | `4N5H-007` | [writeup.md](forensics/greyhaven-the-last-evacuation/writeup.md) | `BYPASS_CTF{RUN-19B7067568_ACK-59B72360AA_AK-6D62D1450D_CL-0B39B69950}` |
| 26 | Forensics | **Mercy's Last Resonance** | 150 | `jasuskixd` | [writeup.md](forensics/mercys-last-resonance/writeup.md) | `BYPASS_CTF{7h3_r3pl4y_4w4k35_wh47_7h3_w0rld_f0r907}` |
| 27 | Forensics | **Seattle Subway Echo** | 150 | `jasuskixd` | [writeup.md](forensics/seattle-subway-echo/writeup.md) | `BYPASS_CTF{7h3_w4ll5_wh15p3r_84ck}` |
| 28 | Forensics | **The Silence of Fireflies** | 150 | `4N5H-007` | [writeup.md](forensics/the-silence-of-fireflies/writeup.md) | `BYPASS_CTF{YOU_CAN_TRUST_SPECTRO}` |
| 29 | Forensics | **WLF Midnight Dispatch** | 150 | `jasuskixd` | [writeup.md](forensics/wlf-midnight-dispatch/writeup.md) | `BYPASS_CTF{4_fr3qu3ncy_c4rr13d_h0p3}` |
| 30 | Forensics | **Ashen Testament** | 200 | `jasuskixd` | [writeup.md](forensics/ashen-testament/writeup.md) | `BYPASS_CTF{ashen_testament_f2bb92ca22d2d6683f745cf3da6b7e86}` |
| 31 | Forensics | **crosstalk** | 200 | `devjr` | [writeup.md](forensics/crosstalk/writeup.md) | `BYPASS_CTF{dns_txid_br34dcrumb_n0_s1gn4tur3_cr0ss_4rt1f4ct}` |
| 32 | Forensics | **Last Light Dispatch** | 200 | `jasuskixd` | [writeup.md](forensics/last-light-dispatch/writeup.md) | `BYPASS_CTF{last_light_dispatch_bc8fe783552f2afacf5b184c5fdb749d}` |
| 33 | Forensics | **Palimpsest Index** | 250 | `jasuskixd` | [writeup.md](forensics/palimpsest-index/writeup.md) | `BYPASS_CTF{palimpsest_index_3728eedc6adafdd0ff6359cb547e105e}` |
| 34 | Hardware | **dead air** | 150 | `Jack Sparrow` | [writeup.md](hardware/dead-air/writeup.md) | `BYPASS_CTF{B4UD_R4T3_1S_NOT_G1V3N}` |
| 35 | Hardware | **firefly pager** | 150 | `Jack Sparrow` | [writeup.md](hardware/firefly-pager/writeup.md) | `BYPASS_CTF{F0LLOW_THE_C4LL_GR4PH}` |
| 36 | Hardware | **Feral Circuit** | 200 | `jasuskixd` | [writeup.md](hardware/feral-circuit/writeup.md) | `BYPASS_CTF{feral_circuit_73fbfc602356d5cc79253748c5511ec1}` |
| 37 | Hardware | **The Last Witness** | 250 | `jasuskixd` | [writeup.md](hardware/the-last-witness/writeup.md) | `BYPASS_CTF{9a549df95f703b1ba88fcc1f1137edc48697ca629dc99dc12a2ce4c726b2729f}` |
| 38 | Miscellaneous | **Seraphite Headcount** | 100 | `jasuskixd` | [writeup.md](misc/seraphite-headcount/writeup.md) | `BYPASS_CTF{n0_0n3_15_ju57_4_num83r}` |
| 39 | Miscellaneous | **The Reservoir Crossing** | 100 | `jasuskixd` | [writeup.md](misc/the-reservoir-crossing/writeup.md) | `BYPASS_CTF{c4rry_7h3_w319h7_70937h3r}` |
| 40 | Miscellaneous | **Butter+Flyyy** | 150 | `Jack Sparrow` | [writeup.md](misc/butter-flyyy/writeup.md) | `BYPASS_CTF{YOu_GOt_FlaG}` |
| 41 | Miscellaneous | **Firefly Infected Trials** | 150 | `jasuskixd` | [writeup.md](misc/firefly-infected-trials/writeup.md) | `BYPASS_CTF{7h3_1mp05518l3_m4ch1n3_dr34m3d}` |
| 42 | Miscellaneous | **Silver Lake Supply Run** | 150 | `jasuskixd` | [writeup.md](misc/silver-lake-supply-run/writeup.md) | `BYPASS_CTF{0n3_m0r3_m1l3_83f0r3_d4wn}` |
| 43 | Miscellaneous | **WLF Roll Call** | 150 | `jasuskixd` | [writeup.md](misc/wlf-roll-call/writeup.md) | `BYPASS_CTF{3v3ry_m1551n9_f4c3_m4773r3d}` |
| 44 | Miscellaneous | **Cordyceps Census** | 200 | `jasuskixd` | [writeup.md](misc/cordyceps-census/writeup.md) | `BYPASS_CTF{cordyceps_census_d2cb6be32e9057854b43abc5ade69799}` |
| 45 | OSINT | **The Forgotten Supply Cache** | 150 | `4N5H-007` | [writeup.md](osint/the-forgotten-supply-cache/writeup.md) | `BYPASS_CTF{7_eleven}` |
| 46 | Pwn | **Cuttlefish** | 100 | `devjr` | [writeup.md](pwn/cuttlefish/writeup.md) | `BYPASS_CTF{ink_vm_r4w_curs0r_oob_st4ck_r0p_f93cff54}` |
| 47 | Pwn | **Reliquary** | 150 | `devjr` | [writeup.md](pwn/reliquary/writeup.md) | `BYPASS_CTF{sl4b_uaf_d3r1v3d_l34ks_orw_345b817a}` |
| 48 | Reverse Engineering | **Emergency Interlock** | 100 | `jasuskixd` | [writeup.md](reverse/emergency-interlock/writeup.md) | `BYPASS_CTF{0n3_m0r3_h34r78347}` |
| 49 | Reverse Engineering | **Jackson Gatekeeper** | 100 | `jasuskixd` | [writeup.md](reverse/jackson-gatekeeper/writeup.md) | `BYPASS_CTF{7h3_l47ch_k3p7_175_pr0m153}` |
| 50 | Reverse Engineering | **Pittsburgh Checkpoint** | 150 | `jasuskixd` | [writeup.md](reverse/pittsburgh-checkpoint/writeup.md) | `BYPASS_CTF{7h3_8r0k3n_9473_r3m3m83r5}` |
| 51 | Reverse Engineering | **Saint Mary's Circuit** | 150 | `jasuskixd` | [writeup.md](reverse/saint-marys-circuit/writeup.md) | `BYPASS_CTF{7h3_pul53_r3fu53d_70_d13}` |
| 52 | Reverse Engineering | **Hollow Automaton** | 200 | `jasuskixd` | [writeup.md](reverse/hollow-automaton/writeup.md) | `BYPASS_CTF{hollow_automaton_02be89f94ee7acaa85671ca7c3b50e9f}` |
| 53 | Reverse Engineering | **tweaked** | 200 | `devjr` | [writeup.md](reverse/tweaked/writeup.md) | `BYPASS_CTF{tw34k3d_sb0x_n0t_4es_tr4c3_m3_1f_u_c4n}` |
| 54 | Reverse Engineering | **Clockwork Requiem** | 250 | `jasuskixd` | [writeup.md](reverse/clockwork-requiem/writeup.md) | `BYPASS_CTF{clockwork_requiem_f38c7f1ac5e4b2e2c79f95b27d2120c6}` |
| 55 | Reverse Engineering | **The Machine That Never Ran** | 250 | `devjr` | [writeup.md](reverse/the-machine-that-never-ran/writeup.md) | `BYPASS_CTF{the_machine_that_never_ran_remembers_who_moved_first}` |
| 56 | Steganography | **The Breath we lost** | 100 | `4N5H-007` | [writeup.md](steganography/the-breath-we-lost/writeup.md) | `BYPASS_CTF{endure_and_survive}` |
| 57 | Steganography | **The Last Exposure** | 100 | `4N5H-007` | [writeup.md](steganography/the-last-exposure/writeup.md) | `BYPASS_CTF{th3_c4m3r4_n3v3r_bl1nk3d}` |
| 58 | Steganography | **The Brick Tax** | 150 | `jasuskixd` | [writeup.md](steganography/the-brick-tax/writeup.md) | `BYPASS_CTF{0n3_p3bbl3_07h3r_w4y_70_v1c70ry}` |
| 59 | Steganography | **The Colours We Lost** | 150 | `4N5H-007` | [writeup.md](steganography/the-colours-we-lost/writeup.md) | `BYPASS_CTF{18.607,73.875}` |
| 60 | Steganography | **The Drawer Ledger** | 150 | `jasuskixd` | [writeup.md](steganography/the-drawer-ledger/writeup.md) | `BYPASS_CTF{l457_5p00n_54v3d_c1v1l1z4710n}` |
| 61 | Steganography | **The Ladder Tax** | 150 | `jasuskixd` | [writeup.md](steganography/the-ladder-tax/writeup.md) | `BYPASS_CTF{gr4v17y_h45_n0_jur15d1c710n}` |
| 62 | Steganography | **Dead Air Hymn** | 200 | `jasuskixd` | [writeup.md](steganography/dead-air-hymn/writeup.md) | `BYPASS_CTF{dead_air_hymn_1d946854842a069aa56e4dec90da72fb}` |
| 63 | Steganography | **Nocturne Relay** | 250 | `jasuskixd` | [writeup.md](steganography/nocturne-relay/writeup.md) | `BYPASS_CTF{nocturne_relay_155faf4e66694bf62f8d6094d2c275e6}` |
| 64 | Web | **Build Games** | 100 | `devjr` | [writeup.md](web/build-games/writeup.md) | `BYPASS_CTF{1d0r_pl4y3r_l0ck3r_1d_sw4p}` |
| 65 | Web | **Internal Ops Panel** | 250 | `devjr` | [writeup.md](web/internal-ops-panel/writeup.md) | `BYPASS{58130d67d982fefba89c091e26530536}` |
| 66 | Web | **Need To Know** | 250 | `devjr` | [writeup.md](web/need-to-know/writeup.md) | `bypass{f1c7d2bb1aa2a930fc7bf031}` |

**Total Points Documented:** `10,700` (66/66 documented challenges)

---

## Repository Structure

```text
bypass-ctf-2026/
├── README.md
├── crypto/
│   ├── cordyceps-transmission/
│   ├── ferrite-cathedral/
│   ├── firefly-archive/
│   ├── forbidden-signal/
│   ├── half-a-key/
│   ├── marlenes-ledger/
│   ├── number-station/
│   ├── obsidian-lattice/
│   ├── palimpsest/
│   ├── salt-lake-cipher/
│   ├── the-broken-compass/
│   ├── the-last-ration/
│   ├── the-shifting-transmission/
│   ├── the-vaccine-courier/
│   ├── vantage/
│   └── when-the-network-went-dark/
├── forensics/
│   ├── a-photograph-for-sarah/
│   ├── ashen-testament/
│   ├── boston-ash-archive/
│   ├── crosstalk/
│   ├── fedra-blackout-logs/
│   ├── firefly-darkroom/
│   ├── firefly-radio-silence/
│   ├── greyhaven-the-last-evacuation/
│   ├── joels-tuning-fork/
│   ├── last-light-dispatch/
│   ├── mercys-last-resonance/
│   ├── palimpsest-index/
│   ├── quarantine-ward-six/
│   ├── seattle-subway-echo/
│   ├── the-silence-of-fireflies/
│   ├── wlf-courier-intercept/
│   └── wlf-midnight-dispatch/
├── hardware/
│   ├── dead-air/
│   ├── feral-circuit/
│   ├── firefly-pager/
│   └── the-last-witness/
├── misc/
│   ├── butter-flyyy/
│   ├── cordyceps-census/
│   ├── firefly-infected-trials/
│   ├── seraphite-headcount/
│   ├── silver-lake-supply-run/
│   ├── the-reservoir-crossing/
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
│   ├── jackson-gatekeeper/
│   ├── pittsburgh-checkpoint/
│   ├── saint-marys-circuit/
│   ├── the-machine-that-never-ran/
│   └── tweaked/
├── steganography/
│   ├── dead-air-hymn/
│   ├── nocturne-relay/
│   ├── the-breath-we-lost/
│   ├── the-brick-tax/
│   ├── the-colours-we-lost/
│   ├── the-drawer-ledger/
│   ├── the-ladder-tax/
│   └── the-last-exposure/
└── web/
    ├── build-games/
    ├── internal-ops-panel/
    └── need-to-know/
```

Each challenge folder contains:
- `writeup.md` — Comprehensive technical writeup covering reconnaissance, tools & libraries used, why each mathematical/algorithmic/exploitation approach was chosen, full stage/record tables, reproduction steps, and flag verification.
- `challenge/` — Original challenge artifact(s) (where local handouts were provided).
- `solve/` — Portable solver scripts (Python, C, C++), helpers, and verified stage caches.
- `assets/` — Extracted visual forensic, steganographic, and OSINT evidence images (where applicable).
