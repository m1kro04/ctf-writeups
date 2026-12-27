# Reliquary

**Category:** Pwn  
**Points:** 150  
**Author:** devjr  
**Service:** `nc 20.207.193.56 9101`  
**Handout:** [`challenge/reliquary.tar.gz`](challenge/reliquary.tar.gz)  
**Flag:** `BYPASS_CTF{sl4b_uaf_d3r1v3d_l34ks_orw_345b817a}`  
**Flag file:** `/flag.txt` (on the server)

> Exploit code: [`solve/exploit.py`](solve/exploit.py) (interactive client and
> arbitrary read/write primitives) and [`solve/solve_final.py`](solve/solve_final.py)
> (final ROP exploit).
> Reproduce with: `python3 solve/solve_final.py /flag.txt`

---

## 1. Initial recon

The handout extracts to only three files:

```text
reliquary/
├── ld-linux-x86-64.so.2
├── libc.so.6          (Ubuntu GLIBC 2.35-0ubuntu3.19, BuildID 7862ef0b…)
└── reliquary          (15 KiB, stripped PIE)
```

Binary protections:

```text
ELF 64-bit LSB pie executable, x86-64, dynamically linked, stripped
checksec:
  Full RELRO, Stack Canary, NX enabled, PIE enabled
  No RPATH / RUNPATH
```

The dynamic imports are limited to:

```text
seccomp_init, seccomp_rule_add, seccomp_load, seccomp_release
read, write, puts, __printf_chk, strtol, setvbuf, alarm
```

The program never opens a file and never calls `execve`, so the flag
cannot be obtained directly. Code execution and raw
`open` / `read` / `write` syscalls have to be obtained through an exploit.

At startup, `main` installs a seccomp sandbox (`seccomp_init(0)`, then
`SECCOMP_ACT_ALLOW` rules). The allowed syscalls are:

```text
 0 read      1 write     2 open      3 close
 5 fstat     8 lseek     9 mmap     11 munmap
12 brk      15 rt_sigreturn
60 exit    231 exit_group
257 openat 262 newfstatat
```

There is no `execve`, `socket`, or `getdents64`. A shell is therefore
impossible: the ROP chain must invoke `open` → `read` → `write` → `exit`
directly. The program also calls `alarm(60)`.

The menu is:

```text
The Reliquary keeps what the world forgot.

[1]forge [2]inspect [3]reforge [4]discard [5]leave
>
```

`strings` confirms the same operations:
`vault full`, `no slab`, `length (max %d): `, `bad length`,
`relic bytes: `, `forged relic #%ld`, `which: `, `empty`,
`new bytes: `, `reforged`, `discarded`, `the doors close.`

---

## 2. Reverse engineering

### 2.1. Helper functions

| Address | Function | Description |
|---|---|---|
| `0x125c` | `read_line(buf, size)` | Reads one byte at a time with `read(0, …)` until `\n` or `size-1` bytes, then NUL-terminates |
| `0x12ee` | `read_num()` | Reads a 24-byte stack buffer with `read_line`, then `strtol(buf, NULL, 0)` (base 0) |
| `0x11e9` | `alloc()` | Custom arena allocator (below) |
| `0x1340` | `main()` | Contains the menu loop and all handlers |

### 2.2. Arena allocator (`0x11e9`)

This is not the glibc heap. It is a static `.bss` arena:

```text
0x4020  stdout  (copy reloc)
0x4030  stdin   (copy reloc)
0x4040  slots[16]          ; 8 bytes each, 0x80 total
0x40c0  counter            ; number of slabs allocated so far
0x40c8  free_head          ; head of the free list
0x40e0  arena              ; 256 slabs × 0x30 bytes = 0x3000
        → 0x70e0
```

`alloc()` logic:

```c
p = free_head;
if (p != NULL) {
    free_head = *(qword *)p;   // pop from the free list
    return p;
}
if (counter > 0xff) return NULL;          // more than 256 slabs: none left
p = 0x40e0 + counter * 0x30;
counter++;
return p;
```

Slab layout (0x30 bytes):

```text
+0x00  qword   free-list "next" while free / zeroed by forge
+0x08  qword   relic length (len, 1..48)
+0x10  qword   data_ptr — pointer to another slab
+0x18  qword   zeroed by forge (not used afterwards)
+0x20..+0x2f   unused
```

### 2.3. Handlers

**1 — forge**

1. Find the first empty entry in `slots[]`; print `vault full` if none.
2. `alloc()` → `meta` slab. Sets `meta[0] = 0` and `meta[0x18] = 0`.
3. Prompt `length (max 48): ` and read it with `read_num()`.
   Values outside `1 <= len <= 48` print `bad length`.
4. `meta[+8] = len`.
5. `alloc()` again → `data` slab. `meta[+0x10] = data`.
6. Prompt `relic bytes: `, then `read(0, data, len)` — raw bytes with no
   further validation. There is no overflow because `len` is bounded by
   the 48-byte slab size.
7. `slots[idx] = meta`, print `forged relic #idx`, return to the menu.

**2 — inspect**

`which:` → `idx` (0..15; `empty` if the slot is NULL). Then:

```c
write(1, meta->data_ptr, meta->len);
write(1, "\n", 1);
```

**3 — reforge**

`which:` → `new bytes: ` → `read(0, meta->data_ptr, meta->len)`
(the length does not change).

**4 — discard** — the vulnerability is here

```c
head = free_head;
meta->field0 = head;        // meta->next = old head
free_head = meta;           // head = meta
data = meta->data_ptr;
if (data) {
    data->field0 = meta;    // data->next = meta
    free_head = data;       // head = data
}
puts("discarded");
```

Both slabs are pushed onto the free list (chain: `data → meta → old head`),
but the critical bug is that **`slots[idx]` is never cleared**. The slot
still points at a slab that is now on the free list — a classic
use-after-free (UAF).

In addition, `discard` overwrites the **first 8 bytes of the data slab**
(the user's data) with the `meta` slab address.

**5 — leave:** prints `the doors close.` and returns from `main`.

---

## 3. Exploiting the vulnerability

### 3.1. UAF and address leak

`forge` a 48-byte `A` relic, `discard(0)`, then `inspect(0)`:

```text
$ inspect 0
\xe0\x80\xdfbbZ\x00\x00 AAAA…     (48 bytes)
```

The first 8 bytes are the `meta` slab address itself (for example
`0x00005a6262df80e0`). Since that address is `base + 0x40e0`, the PIE
base is recovered immediately:

```text
PIE base = leaked - 0x40e0
```

### 3.2. Free-list corruption via reforge

After a discard, the data slab sits at the head of the free list and its
`field0` is the `next` pointer used by the next `alloc()`. Because the
slot is never cleared, `reforge(0)` still writes into that data slab.
If the first 8 reforged bytes are a fake address, the next allocation
returns that fake address. This gives control over the allocator's
next allocation.

The main technique used is **aliasing / type confusion**, which is more
reliable than corrupting the free list directly:

1. `forge(0)`: `meta = slab0`, `data = slab1`.
2. `discard(0)`: free list becomes `slab1 → slab0`.
3. `forge(1)`: allocation order is swapped — `meta = slab1`, `data = slab0`.
   The new relic's bytes are written into `slab0`.
4. Slot 0 still points at `slab0`, but `slab0` is now a **data buffer**,
   not a metadata slab. `inspect(0)` nevertheless interprets `slab0`
   as metadata: `len = slab0[+8]`, `data_ptr = slab0[+0x10]`.
   Placing a controlled length at offset 8 and a controlled pointer at
   offset 16 of the `forge(1)` input gives an **arbitrary read**.
5. `reforge(1)` rewrites `slab0` (48 bytes), so slot 0's fake metadata
   can be reprogrammed at will.
6. `reforge(0)` uses `len` and `data_ptr` read from `slab0` and performs
   `read(0, data_ptr, len)`: an **arbitrary write**.

These two primitives (slot 0 = alias, slot 1 = legitimate) survive for
the whole exploit. (Discarding twice also creates a `data ↔ meta`
cycle, but that was not needed for the final chain.)

---

## 4. Leaking libc and the stack

### 4.1. libc base

Using the alias, point `inspect(0)` at the `puts` GOT entry
(`base + 0x3f88`). In the handout `libc.so.6`, `puts` is at offset
`0x80d70` (Ubuntu glibc 2.35):

```text
libc_base = leaked_puts - 0x80d70
```

### 4.2. Stack and saved RIP

Read `environ` (`libc + 0x222200`) to obtain a stack address, then dump
`environ - 0x200` through `environ + 0x200`. The saved return address of
`main` is the instruction after the `call rax` inside
`__libc_init_first`: **`libc + 0x29d90`**.

Searching the dump for that qword gives `rip_addr` directly:

```text
rip_addr = environ - 0x120
canary   = *(rip_addr - 0x40)     // fs:0x28, low byte 0x00
```

Writing the ROP chain starting at `rip_addr` leaves the canary and the
saved registers untouched, so the `main` epilogue passes the canary check,
restores the registers, and `ret`s into the chain. The following stack
qwords (`rip_addr + 8` onwards) are the ROP chain itself.

---

## 5. ROP chain

Gadgets (from the handout libc, confirmed with `ROPgadget` / byte search):

| Gadget | Offset | Bytes |
|---|---|---|
| `pop rdi; ret` | `0x2a3e5` | `5f c3` |
| `pop rsi; ret` | `0x2be51` | `5e c3` |
| `pop rdx; pop r12; ret` | `0x11f277` | `5a 41 5c c3` |
| `pop rax; ret` | `0x45e40` | `58 c3` |
| `syscall; ret` | `0x91206` | `0f 05 c3` |

Chain (for each syscall: `pop rdi` / `pop rsi` / `pop rdx` + dummy /
`pop rax` / `syscall; ret`):

```text
open(path, 0, 0)            ; syscall 2
read(6, buf, 0x80)          ; syscall 0
write(1, buf, 0x80)         ; syscall 1
exit(0)                     ; syscall 60
```

**fd 6 matters:** the service runs under socat, so fds 0, 1, 2 are the
stdio streams and 3, 4, 5 are also taken (`read` on fd 3/4 blocks, fd 5
returns `EBADF`). The first `open` therefore returns **fd 6** — verified
by testing fds 3, 4, 5, and 6.

**Path and buffer placement:** the upper stack (above roughly
`env + 0x300`) turned out to be unmapped in some ASLR alignments and
crashed the process intermittently. Therefore:

* path — the data slab of a forged slot 2: `base + 0x4170`
  (slab 2 = metadata, slab 3 = data);
* buffer — unused arena space: `base + 0x5000` (`.bss` is fully mapped
  and does not disturb active frames).

---

## 6. Final exploit flow

`try_path(path)` in `solve_final.py`:

1. `Rel().setup()` — forge 48 bytes, discard, leak → PIE base;
   alias forge → libc base via the GOT.
2. `find_rip()` — `environ` → stack dump → locate `libc + 0x29d90`.
3. `forge` slot 2 — write the path into its data slab.
4. `arb_write(rip_addr, rop_chain)` — write the chain and verify it by
   reading it back.
5. `leave` (`5`) → `main` returns → the ROP chain executes →
   `open` / `read` / `write` / `exit`.

It was first verified against `/etc/passwd`, then `/flag.txt` was found:

```text
[+] Trying '/flag.txt'
[*] payload (128 bytes): b'BYPASS_CTF{sl4b_uaf_d3r1v3d_l34ks_orw_345b817a}\n\x00…'
*** HIT /flag.txt: b'BYPASS_CTF{sl4b_uaf_d3r1v3d_l34ks_orw_345b817a}\n'
```

---

## 7. Summary and mitigations

* The root cause is the missing `slots[idx] = NULL` in `discard` (UAF),
  combined with using the data slab's first qword as the free-list
  `next` pointer.
* Because metadata and data slabs have the same size, a reallocated data
  buffer was interpreted as metadata by the dangling slot — turning into
  arbitrary read/write primitives.
* Fixes: clear the slot on discard; keep the free-list link in a field
  separate from user data; poison freed slabs; do not allow `open` in
  the seccomp policy (or isolate the flag file by user/permissions);
  keep strict length checks on every `read` / `write`.

