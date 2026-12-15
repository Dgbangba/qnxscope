# qnxscope — host tooling for QNX 8.0 development

**QNX Global Hackathon entry** · Category: **Developer Tooling & Host Tools** · Entrant: Abdulhafeez Mohammed (Nigeria)

qnxscope is a host-side command-line tool (Linux/macOS/Windows, pure Python 3 standard library, zero dependencies) that supports software development targeting **QNX 8.0**:

| Command | What it does |
|---|---|
| `qnxscope inspect <binary>` | Parses an ELF binary (32/64-bit, either endianness) and reports **QNX evidence**: target architecture vs. SDP 8.0, PT_INTERP/procnto signals, QNX API symbols (`MsgSend`, `ChannelCreate`, `ConnectAttach`, …), QNX runtime strings, DT_NEEDED libraries — with a `likely-qnx` / `likely-linux` / `inconclusive` verdict and every signal listed. `--expect qnx` makes it a CI gate. |
| `qnxscope log <build.log>` | Analyses **qcc/make/mkifs build logs**: structured diagnostics with file/line, detected `-Vgcc_nto*` target variants, compile/link/mkifs/make categorisation, and fix hints for common QNX failures (missing `sys/neutrino.h` → source `qnxsdp-env.sh`; undefined `MsgSend` → link with qcc, not host gcc; mkifs "Unable to open" → search path / variant mismatch). |
| `qnxscope check <project>` | Scores a project's **QNX 8.0 readiness** (0–100): qcc/common.mk build structure, target variants (flags legacy `gcc_ntoarmv7le`/`gcc_ntox86` for SDP 8.0 verification), mkifs `.build` files, QNX header/API usage in sources, QNX 8.0 references, README/licence hygiene. Text, JSON or Markdown output; `--min-score` for CI. |
| `qnxscope gen <dir> --name X` | Generates a **QNX 8.0 starter project**: qcc Makefile (`gcc_ntoaarch64le` / `gcc_ntox86_64`), a Neutrino message-passing server/client (`name_attach`/`MsgReceive`/`MsgReply`/`MsgSend`), an mkifs `.build` IFS template, and build/run README. |

## Why it exists

QNX 8.0 is now free for non-commercial use through QNX Everywhere, which brings in developers who have never cross-compiled for a real-time OS. Their first failures are predictable: they build with the host compiler instead of qcc, forget to source the SDP environment, link against the wrong target variant, or ship a binary nobody can prove actually targets QNX. qnxscope catches those on the host, before anything reaches hardware or QEMU — and its `inspect` verdict gives reviewers and CI a concrete, reproducible answer to "does this binary genuinely target QNX 8.0?".

## Build & run instructions

- **QNX version:** QNX SDP 8.0 (QNX Everywhere) — qnxscope supports development *for* QNX 8.0; the tool itself runs on the host.
- **Target:** host tool (Windows/macOS/Linux); QNX targets analysed: AArch64 and x86-64 (SDP 8.0 primary targets; QEMU or hardware).
- **Toolchain:** Python 3.10+ on the host (no third-party packages). QNX-side builds use qcc from QNX SDP 8.0.

```bash
git clone <this-repo> qnxscope && cd qnxscope

# Inspect a binary for QNX evidence (here: a Linux binary, correctly rejected)
python3 -m qnxscope inspect /bin/true --expect qnx
# -> QNX assessment: likely-linux ... FAIL: expected QNX binary (exit 1)

# Check the bundled sample QNX project
python3 -m qnxscope check examples/sample-qnx-project
# -> QNX 8.0 readiness: 100/100 (ready)

# Analyse a failing qcc/mkifs build log (with fix hints)
python3 -m qnxscope log examples/logs/sample-build.log

# Generate a fresh QNX 8.0 starter project, then build it with SDP 8.0
python3 -m qnxscope gen ~/demoapp --name demoapp
source ~/qnx800/qnxsdp-env.sh && cd ~/demoapp && make
python3 -m qnxscope inspect ./demoapp --expect qnx
```

### Example output (`check`)

```
QNX 8.0 readiness: 100/100 (ready) — examples/sample-qnx-project
Files scanned: 5
Targets: gcc_ntoaarch64le, gcc_ntox86_64
QNX headers: sys/dispatch.h, sys/neutrino.h
QNX APIs: MsgReceive, MsgReply, TimerCreate, TimerSettime, name_attach

[INFO] qcc: Build invokes qcc (QNX compiler driver).
[INFO] target: Target gcc_ntoaarch64le: AArch64 little-endian (QNX SDP 8.0 primary target).
[INFO] ifs: mkifs IFS build file(s): sensorhub.build
...
```

### Example output (`inspect` on a Linux binary)

```
QNX assessment: likely-linux  (qnx=1, linux=10)
Signals:
  - PT_INTERP interpreter present: /lib64/ld-linux-x86-64.so.2
  - interpreter is a Linux dynamic loader (QNX uses procnto, no PT_INTERP)
  - GLIBC_ symbol-version strings present (glibc/Linux)
  - NT_GNU_ABI_TAG note identifies Linux
```

## How qnxscope uses / supports QNX 8.0 (evidence map)

Per the hackathon's Evidence of QNX use guidance, the QNX connection is in the tool's functionality, not just its README:

- **`qnxscope/elf.py`** — ELF analysis tuned for QNX: SDP 8.0 target architectures, procnto/no-PT_INTERP loading model, a QNX Neutrino API symbol table (`MsgSend`, `ChannelCreate`, `InterruptAttach`, `SchedCtl`, …), QNX runtime markers (`procnto`, `/proc/boot`), QNX-typical DT_NEEDED libraries.
- **`qnxscope/logparse.py`** — parsers and fix hints specific to qcc `-Vgcc_nto*` variants, `qnxsdp-env.sh`, `$QNX_TARGET` library paths, and mkifs IFS failures.
- **`qnxscope/project.py`** — readiness checks for QNX build structure (qcc, common.mk recursive make, mkifs `.build`), SDP 8.0 target-variant currency, and QNX header/API usage.
- **`qnxscope/generate.py`** — emits QNX 8.0 starter code using the Neutrino message-passing API, a qcc Makefile, and an mkifs IFS template.
- **`examples/sample-qnx-project/`** — a QNX 8.0 sample (Neutrino message server) that `check` scores 100/100 (the intended `inspect --expect qnx` verification target once built with qcc).

Honesty note: `inspect`'s verdict is a documented heuristic over ELF signals (QNX and Linux share the ELF format); it always lists the signals behind the verdict so a developer can judge. The demo video is a host-tool demo showing real terminal runs of all four commands and the 27-test suite; no QEMU/SDP run is claimed, and SDP/QEMU capture was not completed before the deadline — this entry rests on the host-tool evidence above. qnxscope itself needs no QNX installation to run or to pass its tests.

## Tests

```bash
python3 -m unittest discover -s tests -v   # 27 tests
```

Coverage: synthetic QNX-like and Linux-like ELF fixtures (including a real host binary and a gcc-compiled binary containing QNX strings, which must still verdict Linux), qcc/mkifs log parsing with hint assertions, project-readiness scoring (good/bare/legacy-target projects), starter generation, and end-to-end CLI exit codes.

## Repository layout

```
qnxscope/     elf.py · logparse.py · project.py · generate.py · cli.py
tests/        unittest suite (27 tests)
examples/     sample-qnx-project/ (QNX 8.0 sample) · logs/ (sample build logs)
docs/         architecture notes
SUBMISSION.md Devpost submission text + demo script + evidence checklist
```

## Licence

MIT — see `LICENSE`.
