"""Check a project directory for QNX 8.0 readiness.

Looks for QNX build structure (qcc / common.mk recursive make / mkifs
.build files), QNX target variants, QNX header and API usage in sources,
QNX version references, and submission hygiene (README, OSS licence).
Produces findings with severities plus a 0-100 readiness score.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from .elf import QNX_API_SYMBOLS
from .logparse import TARGET_VARIANTS

SOURCE_EXTS = {".c", ".h", ".cpp", ".cc", ".cxx", ".hpp", ".S", ".s"}
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", "build", "out"}
QNX_HEADERS = [
    "sys/neutrino.h", "sys/dispatch.h", "sys/netmgr.h", "sys/iofunc.h",
    "sys/resmgr.h", "hw/inout.h", "sys/mman.h", "sys/slogcodes.h",
]
LEGACY_VARIANTS = {"gcc_ntox86", "gcc_ntoarmv7le", "gcc_ntoarmle-v7"}


@dataclass
class Finding:
    severity: str  # error | warn | info
    code: str
    message: str


@dataclass
class ProjectReport:
    root: str
    findings: list[Finding] = field(default_factory=list)
    files_scanned: int = 0
    qnx_headers: list[str] = field(default_factory=list)
    qnx_apis: list[str] = field(default_factory=list)
    targets: list[str] = field(default_factory=list)
    build_files: list[str] = field(default_factory=list)
    ifs_files: list[str] = field(default_factory=list)

    @property
    def score(self) -> int:
        score = 100
        for f in self.findings:
            if f.severity == "error":
                score -= 20
            elif f.severity == "warn":
                score -= 8
        return max(0, score)

    @property
    def grade(self) -> str:
        s = self.score
        if s >= 90:
            return "ready"
        if s >= 70:
            return "mostly ready"
        if s >= 40:
            return "needs work"
        return "not ready"

    def summary(self) -> dict:
        return {
            "root": self.root,
            "score": self.score,
            "grade": self.grade,
            "files_scanned": self.files_scanned,
            "qnx_headers": self.qnx_headers,
            "qnx_apis": self.qnx_apis,
            "targets": self.targets,
            "build_files": self.build_files,
            "ifs_files": self.ifs_files,
            "findings": [vars(f) for f in self.findings],
        }


def _iter_files(root: str):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            yield os.path.join(dirpath, name)


def _read_text(path: str, limit: int = 512_000) -> str:
    try:
        with open(path, "rb") as fh:
            return fh.read(limit).decode("utf-8", "replace")
    except OSError:
        return ""


def check_project(root: str) -> ProjectReport:
    if not os.path.isdir(root):
        raise NotADirectoryError(f"{root}: not a directory")
    report = ProjectReport(root=root)
    rel = lambda p: os.path.relpath(p, root)

    makefiles: list[str] = []
    has_common_mk = False
    has_qcc = False
    has_qnx_version_ref = False
    has_readme = False
    has_license = False
    headers_found: set[str] = set()
    apis_found: set[str] = set()
    targets: set[str] = set()

    for path in _iter_files(root):
        name = os.path.basename(path)
        report.files_scanned += 1
        if name.lower().startswith("readme"):
            has_readme = True
        if name.lower().startswith(("license", "licence", "copying")):
            has_license = True
        if name in ("Makefile", "makefile", "common.mk", "recurse.mk") or name.endswith(".mk"):
            makefiles.append(rel(path))
            text = _read_text(path)
            if "common.mk" in text or "QRECURSE" in text or name == "common.mk":
                has_common_mk = True
            if "qcc" in text:
                has_qcc = True
            for m in re.finditer(r"gcc_nto\w+", text):
                targets.add(m.group(0))
            if re.search(r"QNX(_TARGET|_HOST|_CONFIG)?\b", text) or "qnxsdp" in text.lower():
                has_qnx_version_ref = True
        elif name.endswith(".build"):
            report.ifs_files.append(rel(path))
            text = _read_text(path)
            if "procnto" in text:
                has_qnx_version_ref = True
        elif os.path.splitext(name)[1] in SOURCE_EXTS:
            text = _read_text(path)
            for h in QNX_HEADERS:
                if h in text:
                    headers_found.add(h)
            for api in QNX_API_SYMBOLS:
                if re.search(rf"\b{re.escape(api)}\s*\(", text):
                    apis_found.add(api)
            if "__QNX__" in text or "QNX 8" in text or "SDP 8.0" in text:
                has_qnx_version_ref = True
        elif name.lower().endswith((".md", ".txt")):
            text = _read_text(path)
            if "QNX 8" in text or "SDP 8.0" in text or "QNX Everywhere" in text:
                has_qnx_version_ref = True

    report.build_files = makefiles
    report.qnx_headers = sorted(headers_found)
    report.qnx_apis = sorted(apis_found)
    report.targets = sorted(targets)

    add = report.findings.append
    if not makefiles:
        add(Finding("error", "no-build-system",
                    "No Makefile/.mk build files found. A QNX project needs a build system "
                    "(qcc Makefile, common.mk recursive make, or CMake with a QNX toolchain)."))
    else:
        add(Finding("info", "build-files", f"Build files found: {', '.join(makefiles)}"))
        if has_common_mk:
            add(Finding("info", "common-mk", "Uses QNX common.mk recursive-make structure."))
        if has_qcc:
            add(Finding("info", "qcc", "Build invokes qcc (QNX compiler driver)."))
        if not has_common_mk and not has_qcc:
            add(Finding("warn", "no-qcc",
                        "Build files never mention qcc or common.mk — this may be a host-only build. "
                        "QNX 8.0 builds use qcc with a -V target variant."))

    if targets:
        for t in sorted(targets):
            desc = TARGET_VARIANTS.get(t, "unknown variant")
            if t in LEGACY_VARIANTS:
                add(Finding("warn", "legacy-target", f"Target {t}: {desc}. SDP 8.0 focuses on AArch64/x86_64 — confirm this target is still supported."))
            else:
                add(Finding("info", "target", f"Target {t}: {desc}."))
    elif makefiles:
        add(Finding("warn", "no-target",
                    "No gcc_nto* target variant found. Specify one, e.g. qcc -Vgcc_ntoaarch64le."))

    if report.ifs_files:
        add(Finding("info", "ifs", f"mkifs IFS build file(s): {', '.join(report.ifs_files)}"))
    else:
        add(Finding("info", "no-ifs",
                    "No mkifs .build file — fine for a host tool or a process deployed to a running "
                    "QNX image; add one if you ship a bootable IFS image."))

    if headers_found:
        add(Finding("info", "qnx-headers", f"QNX headers used: {', '.join(sorted(headers_found))}"))
    if apis_found:
        add(Finding("info", "qnx-apis", f"QNX APIs used ({len(apis_found)}): {', '.join(sorted(apis_found)[:12])}"))
    if not headers_found and not apis_found and not has_qcc:
        add(Finding("warn", "no-qnx-evidence",
                    "No QNX headers, APIs or qcc usage found in sources. Reviewers need concrete "
                    "QNX evidence — QNX-specific code, build files, or tool output targeting QNX 8.0."))

    if has_qnx_version_ref:
        add(Finding("info", "qnx-version", "Project references QNX 8.0 / SDP environment."))
    else:
        add(Finding("warn", "no-qnx-version",
                    "No explicit QNX 8.0 / SDP 8.0 reference found. State the QNX version, target and "
                    "toolchain in the README build instructions."))

    if not has_readme:
        add(Finding("warn", "no-readme", "No README found — add build/run instructions (QNX version, target, toolchain)."))
    if not has_license:
        add(Finding("warn", "no-license",
                    "No LICENSE file found — public submissions need a detectable open-source licence."))

    return report


def format_report(report: ProjectReport, markdown: bool = False) -> str:
    if markdown:
        lines = [
            f"# QNX 8.0 readiness report — {report.root}",
            "",
            f"**Score:** {report.score}/100 ({report.grade}) · **Files scanned:** {report.files_scanned}",
            "",
            "## QNX evidence",
            f"- Target variants: {', '.join(report.targets) or 'none found'}",
            f"- Build files: {', '.join(report.build_files) or 'none'}",
            f"- mkifs .build files: {', '.join(report.ifs_files) or 'none'}",
            f"- QNX headers: {', '.join(report.qnx_headers) or 'none'}",
            f"- QNX APIs: {', '.join(report.qnx_apis) or 'none'}",
            "",
            "## Findings",
        ]
        for f in report.findings:
            lines.append(f"- **{f.severity.upper()}** `{f.code}` — {f.message}")
        return "\n".join(lines)
    lines = [
        f"QNX 8.0 readiness: {report.score}/100 ({report.grade}) — {report.root}",
        f"Files scanned: {report.files_scanned}",
        f"Targets: {', '.join(report.targets) or 'none'}",
        f"QNX headers: {', '.join(report.qnx_headers) or 'none'}",
        f"QNX APIs: {', '.join(report.qnx_apis) or 'none'}",
        "",
    ]
    for f in report.findings:
        lines.append(f"[{f.severity.upper()}] {f.code}: {f.message}")
    return "\n".join(lines)
