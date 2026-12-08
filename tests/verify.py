#!/usr/bin/env python3
"""Regression checks added during portfolio preparation, not the course harness.

Requires Python 3.9+. Mutated images stay in a temporary directory. These tests
target the supplied little-endian, fixed-layout VSFS fixtures, not arbitrary FSs.
"""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
BINARY = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "statimg"
FIXTURES = ROOT / "test_imgs"

CASES = {
    "clean.img": (0, (), "STATUS clean"),
    "bad_magic.img": (1, ("ERROR bad_superblock magic=0xdeadbeef",), "STATUS corrupt errors=1"),
    "cycle.img": (1, ("ERROR dir_cycle path=/docs/loop inode=0",), "STATUS corrupt errors=1"),
    "dir_links.img": (1, (
        "ERROR dangling_dirent path=/docs/ghost.txt inode=5",
        "ERROR link_count_mismatch inode=1 expected=1 actual=2",
    ), "STATUS corrupt errors=2"),
    "dup_block.img": (1, ("ERROR duplicate_block block=10 first_inode=1 second_inode=3",), "STATUS corrupt errors=1"),
    "leak_block.img": (1, ("ERROR leaked_block block=25",), "STATUS corrupt errors=1"),
    "orphan.img": (1, (
        "ERROR inode_bitmap_mismatch inode=4 bitmap=0 type=FILE",
        "ERROR orphan_inode inode=4",
    ), "STATUS corrupt errors=2"),
    "unmarked_block.img": (1, ("ERROR unmarked_block inode=3 block=20",), "STATUS corrupt errors=1"),
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_case(label, args, expected_code, errors=(), status=None, stderr_contains=None, stdout_contains=()):
    result = subprocess.run([str(BINARY), *map(str, args)], capture_output=True, text=True, timeout=10)
    assert result.returncode == expected_code, (label, result.returncode, result.stdout, result.stderr)
    if status is not None:
        lines = result.stdout.splitlines()
        assert lines and lines[-1] == status, (label, result.stdout)
        actual_errors = [line for line in lines if line.startswith("ERROR ")]
        assert actual_errors == list(errors), (label, actual_errors, errors)
    for fragment in stdout_contains:
        assert fragment in result.stdout, (label, fragment, result.stdout)
    if stderr_contains:
        assert stderr_contains in result.stderr, (label, result.stderr)
    else:
        assert result.stderr == "", (label, result.stderr)
    print(f"PASS {label} (exit {expected_code})")


def main():
    assert sys.byteorder == "little", "Supplied fixtures use little-endian native structs."
    assert BINARY.is_file(), f"Build the executable first: {BINARY}"
    before = {path.name: digest(path) for path in FIXTURES.glob("*.img")}
    assert set(before) == set(CASES), "Update the expected cases if fixtures change."
    for name, (code, errors, status) in CASES.items():
        run_case(name, [FIXTURES / name], code, errors, status)

    clean = (FIXTURES / "clean.img").read_bytes()
    generated_count = 0
    with tempfile.TemporaryDirectory(prefix="vsfs-tests-") as tmp:
        tmp = Path(tmp)

        def mutated(name, offset, replacement):
            nonlocal generated_count
            data = bytearray(clean)
            data[offset:offset + len(replacement)] = replacement
            path = tmp / name
            path.write_bytes(data)
            generated_count += 1
            return path

        # Inode table begins at block 3; 64-byte inodes store direct[0] at +12.
        path = mutated("metadata-pointer.img", 3 * 1024 + 64 + 12, struct.pack("<I", 3))
        run_case(path.name, [path], 1, (
            "ERROR invalid_block_ptr inode=1 block=3", "ERROR leaked_block block=8",
        ), "STATUS corrupt errors=2")

        # Inode 3 owns the indirect pointer at inode offset +44.
        path = mutated("invalid-indirect.img", 3 * 1024 + 3 * 64 + 44, struct.pack("<I", 64))
        run_case(path.name, [path], 1, (
            "ERROR invalid_block_ptr inode=3 block=64",
            "ERROR leaked_block block=18", "ERROR leaked_block block=19", "ERROR leaked_block block=20",
        ), "STATUS corrupt errors=4")

        path = mutated("invalid-indirect-entry.img", 18 * 1024, struct.pack("<I", 64))
        run_case(path.name, [path], 1, (
            "ERROR invalid_block_ptr inode=3 block=64", "ERROR leaked_block block=19",
        ), "STATUS corrupt errors=2")

        # Root entries are '.', '..', then 'a.txt'. An invalid target must be
        # rejected before indexing the inode array; a name can fill all 28 bytes.
        path = mutated("out-of-range-dirent.img", 7 * 1024 + 2 * 32, struct.pack("<I", 64))
        run_case(path.name, [path], 1, (
            "ERROR dangling_dirent path=/a.txt inode=64",
            "ERROR link_count_mismatch inode=1 expected=2 actual=1",
        ), "STATUS corrupt errors=2")

        full_name = "x" * 28
        path = mutated("full-width-name.img", 7 * 1024 + 2 * 32 + 4, full_name.encode("ascii"))
        run_case(path.name, [path], 0, (), "STATUS clean", stdout_contains=[f"ENTRY path=/{full_name} inode=1 "])

        path = mutated("bad-layout.img", 4, struct.pack("<I", 65))
        run_case(path.name, [path], 1, ("ERROR bad_superblock magic=0x56534653",), "STATUS corrupt errors=1")

        short = tmp / "truncated.img"
        short.write_bytes(clean[:1024])
        run_case(short.name, [short], 2, stderr_contains="image is truncated")
        run_case("missing file", [tmp / "missing.img"], 2, stderr_contains="cannot open")
        run_case("missing argument", [], 2, stderr_contains="Usage:")

    after = {path.name: digest(path) for path in FIXTURES.glob("*.img")}
    assert before == after, "Read-only invariant failed: a supplied image changed."
    print(f"PASS read-only SHA-256 check ({len(before)} supplied images unchanged)")
    total = len(CASES) + generated_count + 3
    print(f"RESULT {total}/{total} invocation checks passed; supplied images unchanged")


if __name__ == "__main__":
    main()
