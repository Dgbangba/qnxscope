"""qnxscope command-line interface.

Subcommands:
  inspect <binary> [--expect qnx|linux] [--json]
      Parse an ELF binary and report QNX 8.0 evidence.
  log <build.log> [--json]
      Analyse a qcc/make/mkifs build log.
  check <project-dir> [--json] [--markdown] [--min-score N]
      Score a project's QNX 8.0 readiness.
  gen <dir> --name NAME [--target aarch64le|x86_64] [--force]
      Generate a QNX 8.0 starter project.

Exit codes: 0 = success, 1 = check failed (--expect / --min-score /
build errors), 2 = usage or I/O error.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys

from . import __version__
from .elf import ElfError, format_report as elf_format, inspect_file
from .generate import generate_project
from .logparse import analyse_log, format_report as log_format
from .project import check_project, format_report as project_format


def _print_json(obj) -> None:
    print(json.dumps(obj, indent=2, default=str))


def cmd_inspect(args) -> int:
    try:
        info, assessment = inspect_file(args.binary)
    except (ElfError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        payload = dataclasses.asdict(info)
        payload.pop("strings", None)
        payload["assessment"] = dataclasses.asdict(assessment)
        _print_json(payload)
    else:
        print(elf_format(info, assessment))
    if args.expect == "qnx" and assessment.verdict != "likely-qnx":
        print(f"FAIL: expected QNX binary, verdict is {assessment.verdict}", file=sys.stderr)
        return 1
    if args.expect == "linux" and assessment.verdict != "likely-linux":
        print(f"FAIL: expected Linux binary, verdict is {assessment.verdict}", file=sys.stderr)
        return 1
    return 0


def cmd_log(args) -> int:
    try:
        with open(args.logfile, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    report = analyse_log(text)
    if args.json:
        payload = report.summary()
        payload["diagnostics"] = [dataclasses.asdict(d) for d in report.diagnostics]
        _print_json(payload)
    else:
        print(log_format(report))
    return 0 if report.summary()["build_succeeded"] else 1


def cmd_check(args) -> int:
    try:
        report = check_project(args.project)
    except (NotADirectoryError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        _print_json(report.summary())
    else:
        print(project_format(report, markdown=args.markdown))
    if args.min_score is not None and report.score < args.min_score:
        print(f"FAIL: readiness score {report.score} < {args.min_score}", file=sys.stderr)
        return 1
    return 0


def cmd_gen(args) -> int:
    try:
        written = generate_project(args.dest, args.name, target=args.target, force=args.force)
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"Generated QNX 8.0 starter project '{args.name}' ({args.target}):")
    for path in written:
        print(f"  {path}")
    print("\nNext: source ~/qnx800/qnxsdp-env.sh && cd " + args.dest + " && make")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="qnxscope",
        description="Host-side tooling for QNX 8.0 development: ELF inspection, build-log analysis, project readiness checks, starter generation.",
    )
    parser.add_argument("--version", action="version", version=f"qnxscope {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("inspect", help="inspect an ELF binary for QNX evidence")
    p.add_argument("binary")
    p.add_argument("--expect", choices=["qnx", "linux"], help="exit 1 unless the verdict matches")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_inspect)

    p = sub.add_parser("log", help="analyse a qcc/make/mkifs build log")
    p.add_argument("logfile")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_log)

    p = sub.add_parser("check", help="check a project's QNX 8.0 readiness")
    p.add_argument("project")
    p.add_argument("--json", action="store_true")
    p.add_argument("--markdown", action="store_true", help="emit a Markdown report")
    p.add_argument("--min-score", type=int, default=None, help="exit 1 if score is below N")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("gen", help="generate a QNX 8.0 starter project")
    p.add_argument("dest")
    p.add_argument("--name", required=True)
    p.add_argument("--target", choices=["aarch64le", "x86_64"], default="aarch64le")
    p.add_argument("--force", action="store_true", help="overwrite existing files")
    p.set_defaults(func=cmd_gen)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
