"""Tests for qnxscope.elf — synthetic ELF fixtures + real host binaries."""
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from qnxscope.elf import ElfError, assess_qnx, inspect_file, parse_elf

BASE_VADDR = 0x400000


def _note(name: bytes, ntype: int, desc: bytes) -> bytes:
    def pad4(b: bytes) -> bytes:
        return b + b"\x00" * ((4 - len(b) % 4) % 4)
    return struct.pack("<III", len(name), len(desc), ntype) + pad4(name) + pad4(desc)


def build_elf64(machine=183, elf_type=2, interp=None, needed=(), blob=b"", notes=b"") -> bytes:
    """Build a minimal ELF64-LE file with PT_LOAD/PT_DYNAMIC (+interp/note)."""
    strtab = b"\x00"
    needed_offsets = []
    for lib in needed:
        needed_offsets.append(len(strtab))
        strtab += lib.encode() + b"\x00"

    phdr_count = 2 + (1 if interp else 0) + (1 if notes else 0)
    ehdr_size = 64
    phdr_size = 56 * phdr_count
    offset = ehdr_size + phdr_size

    interp_off = None
    if interp:
        interp_off = offset
        offset += len(interp) + 1
    note_off = None
    if notes:
        note_off = offset
        offset += len(notes)
    dyn_off = offset
    dyn_count = len(needed) + 3  # NEEDEDs + STRTAB + STRSZ + NULL
    offset += dyn_count * 16
    strtab_off = offset
    offset += len(strtab)
    blob_off = offset
    total_size = offset + len(blob)

    phdrs = []
    # PT_LOAD covering the whole file
    phdrs.append(struct.pack("<IIQQQQQQ", 1, 5, 0, BASE_VADDR, BASE_VADDR, total_size, total_size, 0x1000))
    if interp:
        phdrs.append(struct.pack("<IIQQQQQQ", 3, 4, interp_off, BASE_VADDR + interp_off, BASE_VADDR + interp_off, len(interp) + 1, len(interp) + 1, 1))
    if notes:
        phdrs.append(struct.pack("<IIQQQQQQ", 4, 4, note_off, BASE_VADDR + note_off, BASE_VADDR + note_off, len(notes), len(notes), 4))
    phdrs.append(struct.pack("<IIQQQQQQ", 2, 6, dyn_off, BASE_VADDR + dyn_off, BASE_VADDR + dyn_off, dyn_count * 16, dyn_count * 16, 8))

    dyn = b""
    for noff in needed_offsets:
        dyn += struct.pack("<qQ", 1, noff)  # DT_NEEDED
    dyn += struct.pack("<qQ", 5, BASE_VADDR + strtab_off)  # DT_STRTAB
    dyn += struct.pack("<qQ", 10, len(strtab))  # DT_STRSZ
    dyn += struct.pack("<qQ", 0, 0)  # DT_NULL

    ehdr = b"\x7fELF" + bytes([2, 1, 1, 0]) + b"\x00" * 8
    ehdr += struct.pack("<HHIQQQIHHHHHH", elf_type, machine, 1, BASE_VADDR + blob_off,
                        ehdr_size, 0, 0, ehdr_size, 56, phdr_count, 64, 0, 0)

    out = bytearray()
    out += ehdr
    for p in phdrs:
        out += p
    assert len(out) == ehdr_size + phdr_size
    if interp:
        out += interp.encode() + b"\x00"
    if notes:
        out += notes
    assert len(out) == dyn_off
    out += dyn
    assert len(out) == strtab_off
    out += strtab
    out += blob
    assert len(out) == total_size
    return bytes(out)


class TestSyntheticElf(unittest.TestCase):
    def test_qnx_like_binary(self):
        blob = b"procnto\x00/proc/boot\x00MsgSend\x00ChannelCreate\x00QNX\x00"
        data = build_elf64(machine=183, needed=["libc.so.4", "libsocket.so.3"], blob=blob)
        info = parse_elf("synthetic-qnx", data=data)
        self.assertEqual(info.machine_name, "AArch64")
        self.assertEqual(info.needed, ["libc.so.4", "libsocket.so.3"])
        self.assertIsNone(info.interpreter)
        a = assess_qnx(info)
        self.assertEqual(a.verdict, "likely-qnx")
        self.assertTrue(a.qnx8_target)
        self.assertTrue(any("procnto" in r for r in a.reasons))

    def test_linux_like_binary(self):
        notes = _note(b"GNU\x00", 3, bytes(range(20))) + _note(b"GNU\x00", 1, struct.pack("<IIII", 0, 3, 2, 0))
        blob = b"GLIBC_2.34\x00__libc_start_main\x00"
        data = build_elf64(machine=62, interp="/lib64/ld-linux-x86-64.so.2",
                           needed=["libc.so.6"], blob=blob, notes=notes)
        info = parse_elf("synthetic-linux", data=data)
        self.assertEqual(info.interpreter, "/lib64/ld-linux-x86-64.so.2")
        self.assertEqual(info.abi_tag_os, "Linux")
        self.assertEqual(info.build_id, bytes(range(20)).hex())
        a = assess_qnx(info)
        self.assertEqual(a.verdict, "likely-linux")

    def test_inconclusive_binary(self):
        data = build_elf64(machine=243, needed=["libfoo.so"], blob=b"hello world\x00")
        a = assess_qnx(parse_elf("synthetic-riscv", data=data))
        self.assertEqual(a.verdict, "inconclusive")
        self.assertFalse(a.qnx8_target)

    def test_not_elf(self):
        with self.assertRaises(ElfError):
            parse_elf("junk", data=b"this is not an ELF file at all........")

    def test_elf32_big_endian_header(self):
        ehdr = b"\x7fELF" + bytes([1, 2, 1, 0]) + b"\x00" * 8
        ehdr += struct.pack(">HHIIIIIHHHHHH", 2, 40, 1, 0x8000, 0, 0, 0, 52, 32, 0, 40, 0, 0)
        info = parse_elf("synthetic-arm32be", data=ehdr)
        self.assertEqual(info.elf_class, 32)
        self.assertEqual(info.endian, "big")
        self.assertEqual(info.machine_name, "ARM")


class TestRealBinaries(unittest.TestCase):
    def test_host_true_is_linux(self):
        if not os.path.exists("/bin/true"):
            self.skipTest("/bin/true not present")
        _info, a = inspect_file("/bin/true")
        self.assertEqual(a.verdict, "likely-linux")

    def test_gcc_binary_with_qnx_string_still_linux(self):
        gcc = shutil.which("gcc") or shutil.which("cc")
        if not gcc:
            self.skipTest("no host C compiler")
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "t.c")
            exe = os.path.join(tmp, "t")
            with open(src, "w") as fh:
                fh.write('#include <stdio.h>\nconst char *s="MsgSend ChannelCreate";\nint main(void){printf("%s\\n",s);return 0;}\n')
            subprocess.run([gcc, "-o", exe, src], check=True, capture_output=True)
            _info, a = inspect_file(exe)
            self.assertEqual(a.verdict, "likely-linux")
            self.assertTrue(any("MsgSend" in r for r in a.reasons))


if __name__ == "__main__":
    unittest.main()
