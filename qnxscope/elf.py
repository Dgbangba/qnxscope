"""ELF inspection with QNX 8.0 evidence heuristics.

Parses ELF32/ELF64 (little- and big-endian) headers, program headers,
dynamic entries, notes and (when present) dynamic symbols, then scores
how likely the binary targets QNX versus GNU/Linux.

The scoring is a heuristic aid for developers, not proof: QNX and Linux
both use ELF, so qnxscope reports every signal it found and lets the
developer judge. Signals used:

QNX-leaning
  - no PT_INTERP interpreter (QNX executables are loaded by procnto,
    not by a dynamic loader such as ld-linux)
  - dynamic symbols / strings naming QNX-only APIs (MsgSend,
    ChannelCreate, ConnectAttach, InterruptAttach, ...)
  - QNX runtime strings ("procnto", "/proc/boot", "QNX")
  - DT_NEEDED entries typical of QNX system libraries

Linux-leaning
  - PT_INTERP pointing at ld-linux / ld-musl
  - GLIBC_ symbol-version strings, __libc_start_main
  - NT_GNU_ABI_TAG note identifying Linux
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

ET_NAMES = {0: "ET_NONE", 1: "ET_REL", 2: "ET_EXEC", 3: "ET_DYN", 4: "ET_CORE"}
MACHINE_NAMES = {
    3: "i386",
    8: "MIPS",
    20: "PowerPC",
    21: "PowerPC64",
    40: "ARM",
    50: "IA-64",
    62: "x86-64",
    75: "VAX",
    165: "ARC",
    183: "AArch64",
    243: "RISC-V",
}
# Architectures QNX SDP 8.0 targets (next-generation SoCs / QEMU).
QNX8_MACHINES = {183: "AArch64", 62: "x86-64", 40: "ARM (legacy — verify SDP 8.0 support)"}

PT_LOAD, PT_DYNAMIC, PT_INTERP, PT_NOTE = 1, 2, 3, 4
DT_NULL, DT_NEEDED, DT_STRSZ, DT_STRTAB, DT_SONAME, DT_RPATH, DT_RUNPATH = 0, 1, 10, 5, 14, 15, 29

QNX_API_SYMBOLS = [
    "MsgSend", "MsgSendv", "MsgReceive", "MsgReceivev", "MsgReply", "MsgError",
    "ChannelCreate", "ChannelDestroy", "ConnectAttach", "ConnectDetach",
    "InterruptAttach", "InterruptAttachEvent", "InterruptWait", "InterruptMask",
    "ClockPeriod", "SchedCtl", "TimerCreate", "TimerSettime", "ThreadCreate",
    "MsgRead", "MsgWrite", "MsgInfo", "name_attach", "name_open", "name_close",
    "devctl", "PulseCreate", "SyncMutexLock", "SyncCondvarWait",
]
QNX_RUNTIME_STRINGS = ["procnto", "/proc/boot", "QNX"]
LINUX_MARKERS = ["GLIBC_", "__libc_start_main", "ld-linux", "ld-musl", "/lib64/ld-"]
# Heuristic: sonames commonly seen on QNX system libraries.
QNX_TYPICAL_LIBS = ("libc.so.4", "libsocket.so", "libm.so.3", "libcpp.so", "libstdc++.so.6")


@dataclass
class ElfInfo:
    path: str
    elf_class: int  # 32 or 64
    endian: str  # "little" or "big"
    osabi: int
    elf_type: int
    machine: int
    entry: int
    interpreter: str | None = None
    needed: list[str] = field(default_factory=list)
    soname: str | None = None
    rpaths: list[str] = field(default_factory=list)
    build_id: str | None = None
    abi_tag_os: str | None = None
    dyn_symbols: list[str] = field(default_factory=list)
    strings: list[str] = field(default_factory=list)

    @property
    def machine_name(self) -> str:
        return MACHINE_NAMES.get(self.machine, f"unknown({self.machine})")

    @property
    def type_name(self) -> str:
        return ET_NAMES.get(self.elf_type, f"unknown({self.elf_type})")


@dataclass
class QnxAssessment:
    verdict: str  # "likely-qnx" | "likely-linux" | "inconclusive"
    qnx_score: int
    linux_score: int
    reasons: list[str] = field(default_factory=list)
    qnx8_target: bool = False


class ElfError(ValueError):
    pass


def _cstr(data: bytes, offset: int) -> str:
    if offset < 0 or offset >= len(data):
        return ""
    end = data.find(b"\x00", offset)
    if end == -1:
        end = len(data)
    return data[offset:end].decode("utf-8", "replace")


def _extract_strings(data: bytes, min_len: int = 4, cap: int = 20000) -> list[str]:
    out: list[str] = []
    current = bytearray()
    for b in data:
        if 32 <= b < 127:
            current.append(b)
        else:
            if len(current) >= min_len:
                out.append(current.decode("ascii"))
                if len(out) >= cap:
                    return out
            current = bytearray()
    if len(current) >= min_len:
        out.append(current.decode("ascii"))
    return out


def parse_elf(path: str, data: bytes | None = None) -> ElfInfo:
    if data is None:
        with open(path, "rb") as fh:
            data = fh.read()
    if len(data) < 16 or data[:4] != b"\x7fELF":
        raise ElfError(f"{path}: not an ELF file (bad magic)")
    ei_class, ei_data, _ei_version, ei_osabi = data[4], data[5], data[6], data[7]
    if ei_class not in (1, 2):
        raise ElfError(f"{path}: unknown ELF class {ei_class}")
    if ei_data not in (1, 2):
        raise ElfError(f"{path}: unknown ELF data encoding {ei_data}")
    is64 = ei_class == 2
    en = "<" if ei_data == 1 else ">"
    endian = "little" if ei_data == 1 else "big"

    if is64:
        if len(data) < 64:
            raise ElfError(f"{path}: truncated ELF64 header")
        (_etype, machine, _ver, entry, phoff, shoff, _flags,
         _ehsize, phentsize, phnum, shentsize, shnum, shstrndx) = struct.unpack_from(en + "HHIQQQIHHHHHH", data, 16)
    else:
        if len(data) < 52:
            raise ElfError(f"{path}: truncated ELF32 header")
        (_etype, machine, _ver, entry, phoff, shoff, _flags,
         _ehsize, phentsize, phnum, shentsize, shnum, shstrndx) = struct.unpack_from(en + "HHIIIIIHHHHHH", data, 16)
    elf_type = _etype

    info = ElfInfo(path=path, elf_class=64 if is64 else 32, endian=endian,
                   osabi=ei_osabi, elf_type=elf_type, machine=machine, entry=entry)

    # --- program headers -------------------------------------------------
    loads: list[tuple[int, int, int]] = []  # (vaddr, offset, filesz)
    dynamic: tuple[int, int] | None = None
    notes: list[tuple[int, int]] = []
    for i in range(phnum):
        off = phoff + i * phentsize
        if is64:
            if off + 56 > len(data):
                break
            p_type, _p_flags, p_offset, p_vaddr, _p_paddr, p_filesz, _p_memsz, _p_align = struct.unpack_from(en + "IIQQQQQQ", data, off)
        else:
            if off + 32 > len(data):
                break
            p_type, p_offset, p_vaddr, _p_paddr, p_filesz, _p_memsz, _p_flags, _p_align = struct.unpack_from(en + "IIIIIIII", data, off)
        if p_type == PT_LOAD:
            loads.append((p_vaddr, p_offset, p_filesz))
        elif p_type == PT_INTERP:
            info.interpreter = _cstr(data, p_offset)
        elif p_type == PT_DYNAMIC:
            dynamic = (p_offset, p_filesz)
        elif p_type == PT_NOTE:
            notes.append((p_offset, p_filesz))

    def vaddr_to_offset(vaddr: int) -> int | None:
        for v, o, sz in loads:
            if v <= vaddr < v + sz:
                return o + (vaddr - v)
        return None

    # --- dynamic entries -------------------------------------------------
    if dynamic is not None:
        d_off, d_size = dynamic
        entsize = 16 if is64 else 8
        raw: list[tuple[int, int]] = []
        for j in range(d_size // entsize):
            eoff = d_off + j * entsize
            if eoff + entsize > len(data):
                break
            if is64:
                tag, val = struct.unpack_from(en + "qQ", data, eoff)
            else:
                tag, val = struct.unpack_from(en + "iI", data, eoff)
            raw.append((tag, val))
            if tag == DT_NULL:
                break
        strtab_v = next((v for t, v in raw if t == DT_STRTAB), None)
        strtab_off = vaddr_to_offset(strtab_v) if strtab_v is not None else None
        if strtab_off is not None:
            for tag, val in raw:
                if tag == DT_NEEDED:
                    info.needed.append(_cstr(data, strtab_off + val))
                elif tag == DT_SONAME:
                    info.soname = _cstr(data, strtab_off + val)
                elif tag in (DT_RPATH, DT_RUNPATH):
                    info.rpaths.append(_cstr(data, strtab_off + val))

    # --- notes -----------------------------------------------------------
    for n_off, n_size in notes:
        pos = n_off
        end = min(len(data), n_off + n_size)
        while pos + 12 <= end:
            namesz, descsz, ntype = struct.unpack_from(en + "III", data, pos)
            name = data[pos + 12: pos + 12 + max(namesz - 1, 0)].decode("utf-8", "replace")
            desc_off = pos + 12 + ((namesz + 3) & ~3)
            desc = data[desc_off: desc_off + descsz]
            if name == "GNU" and ntype == 3 and desc:
                info.build_id = desc.hex()
            if name == "GNU" and ntype == 1 and len(desc) >= 4:
                os_id = struct.unpack_from(en + "I", desc, 0)[0]
                info.abi_tag_os = {0: "Linux", 1: "Hurd", 2: "Solaris", 3: "FreeBSD", 4: "NetBSD", 6: "Syllable"}.get(os_id, f"unknown({os_id})")
            pos = desc_off + ((descsz + 3) & ~3)
            if namesz == 0 and descsz == 0:
                break

    # --- dynamic symbols via section headers (best effort) ---------------
    try:
        info.dyn_symbols = _dyn_symbols(data, en, is64, shoff, shentsize, shnum, shstrndx)
    except Exception:
        info.dyn_symbols = []

    info.strings = _extract_strings(data)
    return info


def _dyn_symbols(data: bytes, en: str, is64: bool, shoff: int, shentsize: int, shnum: int, shstrndx: int) -> list[str]:
    if shoff == 0 or shnum == 0 or shentsize == 0:
        return []
    sections = []
    for i in range(shnum):
        off = shoff + i * shentsize
        if is64:
            if off + 64 > len(data):
                break
            sh_name, sh_type, _f, _a, sh_offset, sh_size, sh_link, _info, _al, sh_entsize = struct.unpack_from(en + "IIQQQQIIQQ", data, off)
        else:
            if off + 40 > len(data):
                break
            sh_name, sh_type, _f, _a, sh_offset, sh_size, sh_link, _info, _al, sh_entsize = struct.unpack_from(en + "IIIIIIIIII", data, off)
        sections.append((sh_name, sh_type, sh_offset, sh_size, sh_link, sh_entsize))
    if shstrndx >= len(sections):
        return []
    shstr_off = sections[shstrndx][2]
    names = [_cstr(data, shstr_off + s[0]) for s in sections]
    symbols: list[str] = []
    for idx, (sh_name, sh_type, sh_offset, sh_size, sh_link, sh_entsize) in enumerate(sections):
        if names[idx] != ".dynsym" or sh_entsize == 0 or sh_link >= len(sections):
            continue
        str_off = sections[sh_link][2]
        for s in range(sh_size // sh_entsize):
            soff = sh_offset + s * sh_entsize
            if soff + 4 > len(data):
                break
            st_name = struct.unpack_from(en + "I", data, soff)[0]
            if st_name:
                sym = _cstr(data, str_off + st_name)
                if sym:
                    symbols.append(sym)
    return symbols


def assess_qnx(info: ElfInfo) -> QnxAssessment:
    qnx = 0
    linux = 0
    reasons: list[str] = []
    joined_strings = "\n".join(info.strings)
    symbol_set = set(info.dyn_symbols)

    qnx8_target = info.machine in (183, 62)
    if info.machine in QNX8_MACHINES:
        reasons.append(f"architecture {info.machine_name} is a QNX SDP 8.0 target")
        if qnx8_target:
            qnx += 1
    else:
        reasons.append(f"architecture {info.machine_name} is not a primary QNX SDP 8.0 target")

    if info.interpreter:
        reasons.append(f"PT_INTERP interpreter present: {info.interpreter}")
        if any(m in info.interpreter for m in ("ld-linux", "ld-musl", "ld.so")):
            linux += 3
            reasons.append("interpreter is a Linux dynamic loader (QNX uses procnto, no PT_INTERP)")
    else:
        if info.elf_type in (2, 3):
            qnx += 1
            reasons.append("no PT_INTERP interpreter — consistent with QNX (also true of Linux shared libraries)")

    found_apis = [s for s in QNX_API_SYMBOLS if s in symbol_set]
    if found_apis:
        qnx += 3
        reasons.append(f"QNX API symbols in dynamic symbol table: {', '.join(found_apis[:8])}")
    else:
        found_in_strings = [s for s in QNX_API_SYMBOLS if s in joined_strings]
        if found_in_strings:
            qnx += 2
            reasons.append(f"QNX API names in strings: {', '.join(found_in_strings[:8])}")

    for marker in QNX_RUNTIME_STRINGS:
        if marker in joined_strings:
            qnx += 2 if marker != "QNX" else 1
            reasons.append(f"QNX runtime string present: {marker!r}")

    typical = [n for n in info.needed if n.startswith(QNX_TYPICAL_LIBS)]
    if typical:
        qnx += 1
        reasons.append(f"DT_NEEDED includes QNX-typical libraries: {', '.join(typical)} (heuristic)")

    if "GLIBC_" in joined_strings:
        linux += 3
        reasons.append("GLIBC_ symbol-version strings present (glibc/Linux)")
    if "__libc_start_main" in symbol_set or "__libc_start_main" in joined_strings:
        linux += 2
        reasons.append("__libc_start_main referenced (glibc startup)")
    if info.abi_tag_os == "Linux":
        linux += 2
        reasons.append("NT_GNU_ABI_TAG note identifies Linux")

    if qnx >= 4 and qnx > linux:
        verdict = "likely-qnx"
    elif linux >= 3 and linux > qnx:
        verdict = "likely-linux"
    else:
        verdict = "inconclusive"
    return QnxAssessment(verdict=verdict, qnx_score=qnx, linux_score=linux,
                         reasons=reasons, qnx8_target=qnx8_target)


def inspect_file(path: str) -> tuple[ElfInfo, QnxAssessment]:
    info = parse_elf(path)
    return info, assess_qnx(info)


def format_report(info: ElfInfo, assessment: QnxAssessment) -> str:
    lines = [
        f"File:        {info.path}",
        f"ELF:         {info.elf_class}-bit, {info.endian}-endian, {info.type_name}, {info.machine_name}",
        f"Entry:       0x{info.entry:x}",
        f"Interpreter: {info.interpreter or '(none)'}",
        f"Needed:      {', '.join(info.needed) if info.needed else '(none)'}",
    ]
    if info.soname:
        lines.append(f"SONAME:      {info.soname}")
    if info.build_id:
        lines.append(f"Build ID:    {info.build_id}")
    if info.abi_tag_os:
        lines.append(f"ABI tag OS:  {info.abi_tag_os}")
    if info.dyn_symbols:
        lines.append(f"Dyn symbols: {len(info.dyn_symbols)}")
    lines += [
        "",
        f"QNX assessment: {assessment.verdict}  (qnx={assessment.qnx_score}, linux={assessment.linux_score})",
        f"QNX SDP 8.0 target architecture: {'yes' if assessment.qnx8_target else 'no'}",
        "Signals:",
    ]
    lines += [f"  - {r}" for r in assessment.reasons]
    return "\n".join(lines)
