# VSFS Inspector

A read-only consistency checker for a small, fixed-layout filesystem image, written in C. It lists reachable files and directories, then cross-checks inode allocation, link counts, and data-block ownership. It reports corruption without modifying the image.

**Author:** Hamza Damlakhi · [Portfolio](https://bebsiow.github.io/projects/vsfs-inspector.html) · [GitHub](https://github.com/BebsiOW)

## What I implemented

I implemented these five staged functions in `statimg.c` for an operating systems course:

- `validate_superblock`: validate the magic number and fixed filesystem geometry.
- `check_block_ptr`: reject out-of-range pointers, detect unmarked blocks, and track duplicate ownership.
- `print_inode_blocks`: list direct blocks, the indirect block, and its referenced blocks.
- `walk_dir`: traverse directories safely, count references, and detect dangling entries and directory revisits.
- `check_all_inodes_and_blocks`: reconcile allocation bitmaps, inode types, reference counts, and block usage.

The instructor supplied `vsfs.h`, the eight images in `test_imgs/`, the original Makefile and README, and the main/helper code and implementation contracts in `statimg.c`. Course materials are included with the instructor's explicit permission. I do not claim the supplied scaffold as my implementation.

During portfolio preparation, AI assistance was used to organize the documentation and create `tests/verify.py` and the revised Makefile test targets. The C implementation is unchanged; completed scaffold comments were relabeled from “TODO” to “Course contract.” The regression runner and captured evidence are new portfolio verification work, not the original course test harness or a claim about historical debugging.

## Build and run

Use Linux or WSL with GCC and GNU Make. The supplied disk images use little-endian native C structures; this is not a portable on-disk decoder for other architectures.

```sh
make
./statimg test_imgs/clean.img
```

No external C libraries are required. The default build enables C11, optimization, debug information, and `-Wall -Wextra -Wpedantic -Werror`.

Exit codes:

| Code | Meaning |
| --- | --- |
| `0` | Inspection completed; no checked invariant failed |
| `1` | Corruption detected, including an invalid superblock |
| `2` | Usage, file-open, image-length, or read failure |

## Architecture and tradeoffs

1. Validate the superblock against the constants in `vsfs.h` before using its layout fields.
2. Load both bitmaps and the complete inode table into a per-run context.
3. Walk from the root, build paths, count valid directory references, and avoid revisiting directories.
4. Scan all allocated inodes, including those unreachable from the root. Track block owners and compare actual references with stored link counts.
5. Sweep the data bitmap for allocated blocks with no inode owner; print a final status.

The disk is 64 blocks of 1,024 bytes. Block 0 is the superblock, 1–2 hold allocation bitmaps, 3–6 hold the inode table, and 7–63 are the data region. There are 64 inodes, each with eight direct pointers and one pointer to a block of 256 indirect addresses.

**Why two kinds of scan?** A root-only walk cannot discover an allocated but unreachable inode. The separate inode sweep covers those allocations. Link reference counts still come from entries encountered during root traversal.

**Why count inode ownership rather than paths?** The clean fixture has `/a.txt` and `/docs/a_link.txt` pointing to the same inode. Both increase its directory-reference count, but its data blocks are checked once in the inode sweep. A hard link is therefore not mistaken for duplicate block ownership by different inodes.

**Why count `.` and `..` before skipping recursion?** They contribute to stored link counts even though following them recursively would revisit directories. The implementation counts their references before continuing past them.

**Why read-only?** Detecting an inconsistent image is useful without choosing a repair policy that might discard user data. This tool diagnoses corruption; it does not repair it or mount an image.

## Verification

Python 3.9 or later is needed only for the regression runner:

```sh
make test
make test-sanitize
```

The runner verifies exact exit codes, expected diagnostic lines, and final status for all eight supplied images. It also creates six temporary mutations and checks three CLI/I/O failure cases: **17 invocation checks total**. SHA-256 checks confirm the supplied images remain unchanged. The sanitizer target runs the same checks with AddressSanitizer and UndefinedBehaviorSanitizer enabled.

The captured sanitizer run used `ASAN_OPTIONS=detect_leaks=0 make test-sanitize`: LeakSanitizer cannot operate under the tracing used in this execution environment. Address and undefined-behavior checks remained enabled. No memory-leak result is claimed. On a normal local Linux/WSL environment, try `make test-sanitize` first.

| Supplied image | Expected diagnosis | Exit |
| --- | --- | --- |
| `clean.img` | Clean; valid hard links and indirect blocks | 0 |
| `bad_magic.img` | Invalid superblock | 1 |
| `cycle.img` | Directory revisit at `/docs/loop` | 1 |
| `dir_links.img` | Dangling directory entry and incorrect link count | 1 |
| `dup_block.img` | Block 10 claimed by inodes 1 and 3 | 1 |
| `leak_block.img` | Block 25 allocated but unreferenced | 1 |
| `orphan.img` | Inode bitmap mismatch and unreachable inode 4 | 1 |
| `unmarked_block.img` | Referenced block 20 absent from data bitmap | 1 |

Additional cases cover a pointer into metadata, an invalid indirect block, an invalid pointer inside an indirect block, an out-of-range directory target, a non-terminated 28-byte name, invalid geometry, a truncated image, a missing file, and a missing argument.

Example output, captured from an actual run:

```text
$ ./statimg test_imgs/dup_block.img
SUPERBLOCK blocks=64 inodes=64 data_start=7 data_blocks=57
ENTRY path=/a.txt inode=1 type=FILE size=1200 links=2 blocks=[8,10]
ENTRY path=/docs inode=2 type=DIR size=128 links=2 blocks=[9]
ENTRY path=/docs/a_link.txt inode=1 type=FILE size=1200 links=2 blocks=[8,10]
ENTRY path=/docs/big.bin inode=3 type=FILE size=10240 links=1 blocks=[10,11,12,13,14,15,16,17,18,19,20] indirect=18
ERROR duplicate_block block=10 first_inode=1 second_inode=3
STATUS corrupt errors=1
```

Full captured runs and environment details are in [`evidence/verification.txt`](evidence/verification.txt).

### A verification weakness found during portfolio preparation

The original Makefile prefixed corrupt-image commands with `-`, so Make ignored every nonzero result. Expected corruption uses exit `1`, but an unexpected crash or exit `2` would also be ignored. It also omitted the supplied bad-magic and cycle fixtures. The revised target uses a Python runner that requires the exact expected exit code and diagnostic text. This makes failures visible without treating expected corruption as a failed test.

This is a reproducible test-harness improvement discovered while preparing this repository. I am not presenting it as a remembered bug from the original implementation.

Valgrind is optional:

```sh
make test-valgrind
```

Valgrind was unavailable in the portfolio verification environment; no Valgrind result is claimed. The optional target checks only the clean fixture.

## Limitations and next steps

- Supports only the supplied fixed geometry and native struct layout; not ext4, FAT, or a production filesystem checker.
- Directory traversal follows direct blocks only. Indirect directory entries would need additional traversal support.
- `visited_dir` detects revisits, not the distinction between a back edge and a directory shared by two parents.
- It does not verify every possible invariant: examples include file-size versus pointer-count agreement, every legal inode type, and the semantics of `.`/`..` targets.
- Paths use a fixed 2,048-byte buffer; deeply nested names can be truncated.
- A traversal reads reachable directory blocks, while the consistency pass scans all inodes. Entries inside unreachable directories do not contribute to observed link counts.

Next I would add explicit endian decoding, stricter root/type validation, indirect-directory traversal, and a corpus of adversarial images before considering any repair feature.

## Repository contents

| Path | Purpose |
| --- | --- |
| `statimg.c` | Inspector implementation plus attributed course scaffold |
| `vsfs.h` | Instructor-provided format definitions |
| `test_imgs/` | Eight instructor-provided disk-image fixtures; intentional test data |
| `tests/verify.py` | Added strict regression runner |
| `evidence/verification.txt` | Captured build and verification output |
| `Makefile` | Build, regression, sanitizer, and optional Valgrind targets |

Compiled executables are excluded. The `.img` files are required fixtures, not build artifacts. Run `make clean` to remove generated binaries.
