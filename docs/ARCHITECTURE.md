# qnxscope architecture

```
                 ┌────────────────────────────────────────────┐
  host (Linux/   │  qnxscope (Python 3 stdlib, no deps)       │
  macOS/Win)     │                                            │
                 │  inspect ──► elf.py      ELF parser +      │
  ELF binary ───►│                          QNX scoring       │
  build log ────►│  log ──────► logparse.py qcc/mkifs diag.   │
  project dir ──►│  check ────► project.py  readiness score   │
                 │  gen ──────► generate.py SDP 8.0 starter   │
                 └──────────────┬─────────────────────────────┘
                                │ generates / verifies
                 ┌──────────────▼─────────────────────────────┐
  QNX SDP 8.0    │  qcc -Vgcc_ntoaarch64le  ──► QNX binary    │
  (QNX Everywhere)│  mkifs ──► IFS image ──► QEMU / hardware  │
                 └────────────────────────────────────────────┘
```

## Design choices

- **Host tool, per the hackathon's host-based-tool route.** Everything runs without QNX hardware; the QNX connection is functional (QNX-specific ELF signals, qcc/mkifs log knowledge, SDP 8.0 target checks, Neutrino starter code), and `inspect --expect qnx` closes the loop on a real qcc-built binary.
- **Stdlib-only Python.** The ELF parser is hand-written (`struct`-based) so the tool runs anywhere Python 3.10+ exists — no `pyelftools`, no native deps — which matters for a tool whose users are mid-SDP-install.
- **Explainable heuristics.** QNX and Linux share ELF, so `inspect` never returns a bare verdict: it lists every signal (interpreter, symbols, notes, needed libraries) with its direction, and scores are transparent. A Linux binary containing the string "MsgSend" still verdicts Linux (covered by a test).
- **CI-friendly.** Stable exit codes (0 pass / 1 check failed / 2 usage-IO error) and `--json` on every analysis command, so `inspect --expect qnx` and `check --min-score 90` drop into pipelines.

## Module map

| Module | Responsibility |
|---|---|
| `elf.py` | ELF32/64 LE/BE parsing (headers, program headers, PT_DYNAMIC/DT_NEEDED, PT_NOTE build-id & ABI tag, .dynsym), QNX assessment scoring |
| `logparse.py` | qcc/gcc/make/mkifs log → structured diagnostics, target-variant detection, QNX fix hints |
| `project.py` | Project scan → readiness findings + 0–100 score (text/JSON/Markdown) |
| `generate.py` | SDP 8.0 starter generation (qcc Makefile, Neutrino msg-passing C, mkifs .build, README) |
| `cli.py` | argparse CLI, exit-code contract |
