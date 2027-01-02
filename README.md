# CTF Writeups

A structured archive of Capture The Flag (CTF) writeups, solver scripts, and challenge artifacts by [`@m1kro04`](https://github.com/m1kro04).

Each competition lives in its own top-level directory with a dedicated `README.md`, organized internally by official challenge category (`crypto/`, `forensics/`, `hardware/`, `misc/`, `osint/`, `pwn/`, `reverse/`, `steganography/`, `web/`, etc.).

---

## Competitions

| Competition | Date | Solved Tasks | Total Points | Categories Covered | Directory |
| --- | :---: | :-: | :-: | --- | --- |
| **Bypass CTF 2026** (AIT Pune) | 2026 | 66 | 10,700 | Cryptography, Forensics, Hardware, Miscellaneous, OSINT, Pwn, Reverse Engineering, Steganography, Web | [`bypass-ctf-2026/`](bypass-ctf-2026/README.md) |
| **Exploit CTF (0xV01D)** | 2026 | 39 (26 solved) | — | Cryptography, Forensics, Misc, Pwn, Reverse, Steganography, Web | [`exploit-ctf/`](exploit-ctf/README.md) |

---

## Repository Layout

```text
ctf-writeups/
├── README.md
└── <ctf-event-slug>/
    ├── README.md                  # Event overview, scoreboard & task index
    └── <category>/
        └── <challenge-slug>/
            ├── writeup.md         # Detailed step-by-step analysis, tools, reasoning & flag
            ├── challenge/         # Original challenge file(s)
            ├── solve/             # Solver scripts (Python/C/C++) & helpers
            └── assets/            # Extracted forensic/visual evidence (where applicable)
```

---

## Latest Event Highlight — [Bypass CTF 2026](bypass-ctf-2026/README.md)

| Category | Challenges |
| --- | --- |
| **Cryptography** (16) | [Marlene's Ledger](bypass-ctf-2026/crypto/marlenes-ledger/writeup.md) (100), [The Vaccine Courier](bypass-ctf-2026/crypto/the-vaccine-courier/writeup.md) (100), [Cordyceps Transmission](bypass-ctf-2026/crypto/cordyceps-transmission/writeup.md) (150), [Forbidden Signal](bypass-ctf-2026/crypto/forbidden-signal/writeup.md) (150), [Half a key](bypass-ctf-2026/crypto/half-a-key/writeup.md) (150), [PALIMPSEST](bypass-ctf-2026/crypto/palimpsest/writeup.md) (150), [Salt Lake Cipher](bypass-ctf-2026/crypto/salt-lake-cipher/writeup.md) (150), [The Broken Compass](bypass-ctf-2026/crypto/the-broken-compass/writeup.md) (150), [The Shifting Transmission](bypass-ctf-2026/crypto/the-shifting-transmission/writeup.md) (150), [Firefly Archive](bypass-ctf-2026/crypto/firefly-archive/writeup.md) (200), [number station](bypass-ctf-2026/crypto/number-station/writeup.md) (200), [Obsidian Lattice](bypass-ctf-2026/crypto/obsidian-lattice/writeup.md) (200), [The Last Ration](bypass-ctf-2026/crypto/the-last-ration/writeup.md) (200), [VANTAGE](bypass-ctf-2026/crypto/vantage/writeup.md) (200), [When the Network Went Dark](bypass-ctf-2026/crypto/when-the-network-went-dark/writeup.md) (200), [Ferrite Cathedral](bypass-ctf-2026/crypto/ferrite-cathedral/writeup.md) (250) |
| **Forensics** (17) | [A Photograph for Sarah](bypass-ctf-2026/forensics/a-photograph-for-sarah/writeup.md) (100), [Joel's Tuning Fork](bypass-ctf-2026/forensics/joels-tuning-fork/writeup.md) (100), [Quarantine Ward Six](bypass-ctf-2026/forensics/quarantine-ward-six/writeup.md) (100), [WLF Courier Intercept](bypass-ctf-2026/forensics/wlf-courier-intercept/writeup.md) (100), [Boston Ash Archive](bypass-ctf-2026/forensics/boston-ash-archive/writeup.md) (150), [FEDRA Blackout Logs](bypass-ctf-2026/forensics/fedra-blackout-logs/writeup.md) (150), [Firefly Darkroom](bypass-ctf-2026/forensics/firefly-darkroom/writeup.md) (150), [Firefly Radio Silence](bypass-ctf-2026/forensics/firefly-radio-silence/writeup.md) (150), [Greyhaven: The Last Evacuation](bypass-ctf-2026/forensics/greyhaven-the-last-evacuation/writeup.md) (150), [Mercy's Last Resonance](bypass-ctf-2026/forensics/mercys-last-resonance/writeup.md) (150), [Seattle Subway Echo](bypass-ctf-2026/forensics/seattle-subway-echo/writeup.md) (150), [The Silence of Fireflies](bypass-ctf-2026/forensics/the-silence-of-fireflies/writeup.md) (150), [WLF Midnight Dispatch](bypass-ctf-2026/forensics/wlf-midnight-dispatch/writeup.md) (150), [Ashen Testament](bypass-ctf-2026/forensics/ashen-testament/writeup.md) (200), [crosstalk](bypass-ctf-2026/forensics/crosstalk/writeup.md) (200), [Last Light Dispatch](bypass-ctf-2026/forensics/last-light-dispatch/writeup.md) (200), [Palimpsest Index](bypass-ctf-2026/forensics/palimpsest-index/writeup.md) (250) |
| **Hardware** (4) | [dead air](bypass-ctf-2026/hardware/dead-air/writeup.md) (150), [firefly pager](bypass-ctf-2026/hardware/firefly-pager/writeup.md) (150), [Feral Circuit](bypass-ctf-2026/hardware/feral-circuit/writeup.md) (200), [The Last Witness](bypass-ctf-2026/hardware/the-last-witness/writeup.md) (250) |
| **Miscellaneous** (7) | [Seraphite Headcount](bypass-ctf-2026/misc/seraphite-headcount/writeup.md) (100), [The Reservoir Crossing](bypass-ctf-2026/misc/the-reservoir-crossing/writeup.md) (100), [Butter+Flyyy](bypass-ctf-2026/misc/butter-flyyy/writeup.md) (150), [Firefly Infected Trials](bypass-ctf-2026/misc/firefly-infected-trials/writeup.md) (150), [Silver Lake Supply Run](bypass-ctf-2026/misc/silver-lake-supply-run/writeup.md) (150), [WLF Roll Call](bypass-ctf-2026/misc/wlf-roll-call/writeup.md) (150), [Cordyceps Census](bypass-ctf-2026/misc/cordyceps-census/writeup.md) (200) |
| **OSINT** (1) | [The Forgotten Supply Cache](bypass-ctf-2026/osint/the-forgotten-supply-cache/writeup.md) (150) |
| **Pwn** (2) | [Cuttlefish](bypass-ctf-2026/pwn/cuttlefish/writeup.md) (100), [Reliquary](bypass-ctf-2026/pwn/reliquary/writeup.md) (150) |
| **Reverse Engineering** (8) | [Emergency Interlock](bypass-ctf-2026/reverse/emergency-interlock/writeup.md) (100), [Jackson Gatekeeper](bypass-ctf-2026/reverse/jackson-gatekeeper/writeup.md) (100), [Pittsburgh Checkpoint](bypass-ctf-2026/reverse/pittsburgh-checkpoint/writeup.md) (150), [Saint Mary's Circuit](bypass-ctf-2026/reverse/saint-marys-circuit/writeup.md) (150), [Hollow Automaton](bypass-ctf-2026/reverse/hollow-automaton/writeup.md) (200), [tweaked](bypass-ctf-2026/reverse/tweaked/writeup.md) (200), [Clockwork Requiem](bypass-ctf-2026/reverse/clockwork-requiem/writeup.md) (250), [The Machine That Never Ran](bypass-ctf-2026/reverse/the-machine-that-never-ran/writeup.md) (250) |
| **Steganography** (8) | [The Breath we lost](bypass-ctf-2026/steganography/the-breath-we-lost/writeup.md) (100), [The Last Exposure](bypass-ctf-2026/steganography/the-last-exposure/writeup.md) (100), [The Brick Tax](bypass-ctf-2026/steganography/the-brick-tax/writeup.md) (150), [The Colours We Lost](bypass-ctf-2026/steganography/the-colours-we-lost/writeup.md) (150), [The Drawer Ledger](bypass-ctf-2026/steganography/the-drawer-ledger/writeup.md) (150), [The Ladder Tax](bypass-ctf-2026/steganography/the-ladder-tax/writeup.md) (150), [Dead Air Hymn](bypass-ctf-2026/steganography/dead-air-hymn/writeup.md) (200), [Nocturne Relay](bypass-ctf-2026/steganography/nocturne-relay/writeup.md) (250) |
| **Web** (3) | [Build Games](bypass-ctf-2026/web/build-games/writeup.md) (100), [Internal Ops Panel](bypass-ctf-2026/web/internal-ops-panel/writeup.md) (250), [Need To Know](bypass-ctf-2026/web/need-to-know/writeup.md) (250) |

---

## Exploit CTF (0xV01D) — [`exploit-ctf/`](exploit-ctf/README.md)

| Category | Challenges |
| --- | --- |
| **Cryptography** (6) | Passenger 625, Quorum at Midnight, The Glass Relay, The Last Postmark, The Salt Cathedral, The Unreliable Archive |
| **Forensics** (4) | After the Last Commit, Carbon Copy, Night Shift, Sector 33 Is Missing |
| **Misc** (10) | cats ;), Do Not Disturb, Ghost Floor, The Blind Mosaic, The Loom, The Last Night Bus, The Misfiled Dispatch, The Morrow Annex, Overclock Circuit, Misc images / PDFs |
| **Pwn** (4) | ACG, VOID, VOIDBREAKER, voidKernelDriver |
| **Reverse** (9) | The Blind Loom, The Broken Game, Guardian Angel, IDK THE NAME BUT TRY, Marionette, The Last Choir, Vault Gate, Vaultline Authenticator, Zugzwang |
| **Steganography** (2) | The Last Groove, The Silent Frequency |
| **Web** (4) | Kebab FM, Spin Cycle 404, The Pigeon Post, Vimo: Lawyer + Brain Cell |
