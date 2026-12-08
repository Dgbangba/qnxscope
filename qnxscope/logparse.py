"""Analyse QNX build logs (qcc / gcc / make / mkifs output).

Extracts structured diagnostics with file/line locations, detects the
QNX target variant from qcc ``-V`` flags, categorises failures
(compile / link / mkifs / make), and attaches fix hints for the QNX
issues developers hit most often.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

GCC_DIAG = re.compile(r"^(?P<file>[^\s:][^:]*?):(?P<line>\d+)(?::(?P<col>\d+))?:\s*(?P<level>fatal error|error|warning|note):\s*(?P<msg>.*)$")
UNDEF_REF = re.compile(r"undefined reference to [`'\"](?P<sym>[^'\"]+)['\"]")
LD_CANNOT_FIND = re.compile(r"cannot find -l(?P<lib>[A-Za-z0-9_+.\-]+)")
MAKE_ERROR = re.compile(r"make(?:\[\d+\])?: \*\*\* \[(?P<target>[^\]]+)\] Error (?P<code>\d+)")
MKIFS_LINE = re.compile(r"^mkifs:\s*(?P<msg>.*)$")
QCC_TARGET = re.compile(r"-V(?P<variant>gcc_nto\w+)")
COLLECT2 = re.compile(r"collect2: error: ld returned \d+ exit status")

QNX_API_HINT_SYMBOLS = {
    "MsgSend", "MsgReceive", "MsgReply", "ChannelCreate", "ConnectAttach",
    "InterruptAttach", "ClockPeriod", "SchedCtl", "TimerCreate", "name_attach",
}

TARGET_VARIANTS = {
    "gcc_ntoaarch64le": "AArch64 little-endian (QNX SDP 8.0 primary target)",
    "gcc_ntox86_64": "x86-64 (QNX SDP 8.0 primary target)",
    "gcc_ntoarmv7le": "ARMv7 little-endian (legacy — verify SDP 8.0 support)",
    "gcc_ntox86": "32-bit x86 (legacy — verify SDP 8.0 support)",
}


@dataclass
class Diagnostic:
    category: str  # compile | link | mkifs | make | other
    level: str  # error | warning | note
    message: str
    file: str | None = None
    line: int | None = None
    hint: str | None = None
    raw: str = ""


@dataclass
class LogReport:
    diagnostics: list[Diagnostic] = field(default_factory=list)
    targets: list[str] = field(default_factory=list)
    qcc_invocations: int = 0

    @property
    def errors(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.level == "error"]

    @property
    def warnings(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.level == "warning"]

    def summary(self) -> dict:
        by_category: dict[str, int] = {}
        for d in self.diagnostics:
            by_category[d.category] = by_category.get(d.category, 0) + 1
        return {
            "errors": len(self.errors),
            "warnings": len(self.warnings),
            "by_category": by_category,
            "targets": self.targets,
            "qcc_invocations": self.qcc_invocations,
            "build_succeeded": len(self.errors) == 0,
        }


def _hint_for(message: str, category: str) -> str | None:
    m = UNDEF_REF.search(message)
    if m:
        sym = m.group("sym")
        if sym in QNX_API_HINT_SYMBOLS:
            return (f"'{sym}' is a QNX Neutrino API (in libc on QNX). Check you are linking "
                    "with qcc for a QNX target (-Vgcc_ntoaarch64le / -Vgcc_ntox86_64), not the host gcc.")
        return f"Undefined symbol '{sym}': check the object/library providing it is on the link line, after the object that uses it."
    m = LD_CANNOT_FIND.search(message)
    if m:
        return (f"Library -l{m.group('lib')} not found for this target. Confirm the library exists under "
                "$QNX_TARGET/<cpu>/lib for your -V variant, or add its path with -L.")
    if "sys/neutrino.h" in message or "sys/dispatch.h" in message:
        return ("QNX header not found: source the SDP environment first "
                "(`source ~/qnx800/qnxsdp-env.sh`) and build with qcc, not host gcc.")
    if "qcc: command not found" in message or "qcc: not found" in message:
        return "qcc is not on PATH: install QNX SDP 8.0 (QNX Everywhere) and source qnxsdp-env.sh."
    if category == "mkifs":
        if "Unable to open" in message or "No such file" in message:
            return ("mkifs cannot find a file named in the .build file. Check the search path "
                    "(-r / MKIFS_PATH) and that the file was built for the same target variant.")
        return "mkifs failed building the IFS image: check the .build file syntax and that every listed file exists."
    if "implicit declaration of function" in message:
        return "Missing header: add the QNX/POSIX header declaring this function (e.g. sys/neutrino.h, unistd.h)."
    return None


def analyse_log(text: str) -> LogReport:
    report = LogReport()
    targets: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if "qcc" in line and (" -V" in line or line.startswith("qcc")):
            report.qcc_invocations += 1
        for m in QCC_TARGET.finditer(line):
            variant = m.group("variant")
            if variant not in targets:
                targets.append(variant)

        m = GCC_DIAG.match(line)
        if m:
            level = "error" if "error" in m.group("level") else m.group("level")
            diag = Diagnostic(
                category="compile", level=level, message=m.group("msg"),
                file=m.group("file"), line=int(m.group("line")), raw=raw_line,
            )
            diag.hint = _hint_for(diag.message, diag.category)
            report.diagnostics.append(diag)
            continue

        if UNDEF_REF.search(line) or LD_CANNOT_FIND.search(line) or COLLECT2.search(line):
            diag = Diagnostic(category="link", level="error", message=line, raw=raw_line)
            diag.hint = _hint_for(line, "link")
            report.diagnostics.append(diag)
            continue

        m = MKIFS_LINE.match(line)
        if m:
            diag = Diagnostic(category="mkifs", level="error", message=m.group("msg"), raw=raw_line)
            diag.hint = _hint_for(diag.message, "mkifs")
            report.diagnostics.append(diag)
            continue

        m = MAKE_ERROR.search(line)
        if m:
            report.diagnostics.append(Diagnostic(
                category="make", level="error",
                message=f"make target '{m.group('target')}' failed with Error {m.group('code')}",
                raw=raw_line,
            ))
            continue

        if "qcc: command not found" in line or "qcc: not found" in line:
            diag = Diagnostic(category="other", level="error", message=line, raw=raw_line)
            diag.hint = _hint_for(line, "other")
            report.diagnostics.append(diag)

    report.targets = targets
    return report


def format_report(report: LogReport) -> str:
    s = report.summary()
    lines = [
        f"Build log analysis: {s['errors']} error(s), {s['warnings']} warning(s)",
        f"qcc invocations seen: {s['qcc_invocations']}",
    ]
    if s["targets"]:
        lines.append("QNX target variants:")
        for t in s["targets"]:
            lines.append(f"  - {t}: {TARGET_VARIANTS.get(t, 'unknown variant')}")
    if s["by_category"]:
        lines.append("Diagnostics by category: " + ", ".join(f"{k}={v}" for k, v in sorted(s["by_category"].items())))
    lines.append(f"Result: {'BUILD SUCCEEDED (no errors)' if s['build_succeeded'] else 'BUILD FAILED'}")
    if report.diagnostics:
        lines.append("")
        for d in report.diagnostics:
            loc = f"{d.file}:{d.line}" if d.file else d.category
            lines.append(f"[{d.level.upper()}] ({d.category}) {loc}: {d.message}")
            if d.hint:
                lines.append(f"    hint: {d.hint}")
    return "\n".join(lines)
