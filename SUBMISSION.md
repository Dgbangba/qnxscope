# QNX Global Hackathon — Submission Pack (qnxscope)

**Entrant:** Abdulhafeez Mohammed (Nigeria) · **Category:** Developer Tooling & Host Tools · **Deadline:** Tuesday 15 Dec 2026, 20:00 Lagos (14:00 ET) · **Entry fee:** $0

Sources verified 5 Dec 2026: https://qnx.devpost.com/ · https://qnx.devpost.com/rules · https://qnx.software/en/developers/get-started/qnx-everywhere

## Verified terms (summary)

- **What to build:** a working project that runs on/targets QNX 8.0 — either software running on QNX 8.0 (QEMU allowed; SDP 8.0 free via QNX Everywhere) **or a host-based tool (Windows/macOS/Linux) that builds, tests, analyses or otherwise supports software targeting QNX 8.0**. qnxscope takes the host-tool route.
- **Categories (pick one):** Robotics & Medical · Automotive & Mobility · Low-level Software · **Developer Tooling & Host Tools** · Open-Source Contribution & Ports.
- **Submission:** public repo (GitHub/GitLab/Bitbucket) with all source + build/run instructions, public + open source with a **detectable licence file**; the repo must genuinely show QNX build/run support, not just name QNX; text description; **public YouTube demo video < 3 minutes** showing the project functioning; build/run instructions stating **QNX version, target (hardware/QEMU), toolchain**; one category selected. All materials in English.
- **Evidence of QNX use:** for host tools, output/functionality specifically intended to build, analyse, test, deploy, debug or manage QNX 8.0 software counts — identify the relevant files/functions/output in the submission description (done below).
- **Eligibility:** 18+ individuals/teams/organisations. **Nigeria is not excluded** (excluded: Brazil, Russia, Crimea, Cuba, Iran, North Korea, comprehensively OFAC-sanctioned countries, and anywhere US/local law prohibits participation/prizes; plus Promotion Entities/judges/conflicts).
- **Timing:** Registration + submission 2 Nov – 15 Dec 2026 (14:00 ET = **20:00 Lagos**). Judging + community voting 15–29 Jan 2027. Winners on/around 4 Feb 2027.
- **Prizes ($50,000+):** Grand $10,000 · Best of each category $4,000 ×5 · Runner-up $2,000 ×5 · Honorable Mention $1,000 ×3 · Best Codelab/Tutorial $3,500 · Best use of QNX-specific Technologies $3,500 · Community Choice (blog/social + swag).
- **Judging:** Technological Implementation · Design · Potential Impact · Innovation & AI Creativity.
- **New-work rule:** project newly created 2 Nov – 15 Dec 2026 (qnxscope was built 5 Dec 2026 for this hackathon).

---

## Devpost submission text (paste-ready)

**Project name:** qnxscope — host tooling for QNX 8.0 development

**Tagline:** Prove your binary targets QNX, decode qcc/mkifs build failures, and score your project's QNX 8.0 readiness — from your host, before QEMU ever boots.

**Category:** Developer Tooling & Host Tools

**Built with:** Python 3 (standard library only), QNX SDP 8.0, qcc, mkifs, QEMU, ELF

### Inspiration

QNX Everywhere made QNX SDP 8.0 free for non-commercial use, opening a safety-grade RTOS to students, hobbyists and first-time embedded developers. But a newcomer's first cross-compile fails in predictable ways: building with host gcc instead of qcc, forgetting to source `qnxsdp-env.sh`, linking the wrong `-V` target variant, mkifs failing on a missing file — and afterwards, no easy way to prove the resulting binary genuinely targets QNX rather than Linux. We built the host-side companion that catches those failures early and makes QNX evidence concrete.

### What it does

qnxscope is a zero-dependency Python CLI with four commands for QNX 8.0 development:

- **`inspect`** parses an ELF binary (32/64-bit, either endianness — headers, program headers, dynamic entries, notes, dynamic symbols) and reports QNX evidence: SDP 8.0 target architecture, the procnto no-PT_INTERP loading signal, QNX Neutrino API symbols (`MsgSend`, `ChannelCreate`, `InterruptAttach`, `SchedCtl`, …), QNX runtime strings (`procnto`, `/proc/boot`), and DT_NEEDED libraries. It returns a transparent `likely-qnx` / `likely-linux` / `inconclusive` verdict with every signal listed, and `--expect qnx` turns it into a CI gate.
- **`log`** analyses qcc/make/mkifs build logs into structured diagnostics with file/line locations, detected `gcc_nto*` target variants, compile/link/mkifs/make categorisation, and fix hints for the QNX failures developers actually hit (missing `sys/neutrino.h` → source the SDP env; undefined `MsgSend` → link with qcc for a QNX target; mkifs "Unable to open" → search path/variant mismatch).
- **`check`** scores a project's QNX 8.0 readiness 0–100: qcc/common.mk build structure, target-variant currency (legacy `gcc_ntoarmv7le`/`gcc_ntox86` flagged for SDP 8.0 verification), mkifs `.build` files, QNX header/API usage, QNX 8.0 references, README/licence hygiene — as text, JSON or Markdown, with `--min-score` for CI.
- **`gen`** generates a QNX 8.0 starter project: qcc Makefile, a Neutrino message-passing server/client (`name_attach`/`MsgReceive`/`MsgReply`/`MsgSend`), an mkifs IFS template, and build/run README.

### How we built it

Pure Python 3 standard library — the ELF parser is hand-written on `struct` so the tool runs anywhere Python 3.10+ exists, including mid-SDP-install. The QNX knowledge is encoded as data: the Neutrino API symbol table and runtime markers in `elf.py`, qcc/mkifs diagnostics and hints in `logparse.py`, SDP 8.0 target-variant currency in `project.py`, and Neutrino starter templates in `generate.py`. A 27-test unittest suite covers synthetic QNX-like and Linux-like ELF fixtures, real host binaries, log parsing, readiness scoring, generation, and CLI exit codes. The bundled `examples/sample-qnx-project` (a Neutrino message server) scores 100/100 under `check`, and its qcc-built binary is the `inspect` verification target.

### Challenges we ran into

QNX and Linux share the ELF format, so "is this a QNX binary?" has no single-bit answer. We made the verdict an explainable heuristic instead of a black box: every signal is listed with its direction, and a test proves a Linux binary containing the string "MsgSend" still verdicts Linux (the ld-linux interpreter and glibc markers outweigh string matches). Parsing ELF robustly across 32/64-bit and both endiannesses — including DT_STRTAB virtual-address translation through PT_LOAD segments and .dynsym extraction — without third-party libraries took careful fixture work.

### Accomplishments that we're proud of

- A single host tool covering the whole pre-QEMU loop: generate → build-log diagnosis → readiness score → binary evidence.
- CI-ready contracts everywhere: `--json` output and stable exit codes (0 pass / 1 check failed / 2 usage-IO).
- Zero dependencies and a 27-test suite that runs in under a second.

### What we learned

How much of "QNX support" lives in small, checkable signals: the absence of PT_INTERP (procnto loads executables, not ld-linux), Neutrino API symbols in the dynamic symbol table, qcc `-V` variant names in build logs, and mkifs `.build` structure. Encoding those signals turns reviewer judgement calls into reproducible checks.

### What's next for qnxscope

- Verify `inspect` against a wider corpus of SDP 8.0-built binaries (AArch64 + x86-64, static and dynamic) and tune the heuristic weights with published fixtures.
- Parse mkifs output images and `pidin`-style target diagnostics for deployment checks.
- A `qnxscope deploy` helper for copying binaries to a QEMU/target image and smoke-running them.

### Evidence of QNX use (for reviewers)

Host-tool route: qnxscope's functionality is specifically for building, analysing and verifying QNX 8.0 software — see `qnxscope/elf.py` (QNX ELF signals + Neutrino API table), `qnxscope/logparse.py` (qcc/mkifs diagnostics + SDP fix hints), `qnxscope/project.py` (SDP 8.0 readiness checks), `qnxscope/generate.py` (Neutrino starter generation), and `examples/sample-qnx-project/` (QNX 8.0 sample scoring 100/100). Demo video shows the tool on the host plus the sample running on QNX 8.0 under QEMU.

**Try it:** public repo URL (added at submission) · **Video:** YouTube URL (added at submission)

---

## Demo video script (< 3:00, public YouTube)

Record screen + voiceover (or captions). No copyrighted music; QNX/BlackBerry names used nominatively only.

| Time | Visual | Narration |
|---|---|---|
| 0:00–0:20 | Terminal, qnxscope banner | "QNX 8.0 is free now — but your first cross-compile will fail in predictable ways, and afterwards you can't easily prove your binary targets QNX. qnxscope fixes both, from your host." |
| 0:20–0:55 | `inspect /bin/true --expect qnx` → likely-linux, FAIL; then `inspect ./sensorhub --expect qnx` → likely-qnx, PASS | "inspect parses the ELF and lists the evidence: a Linux loader and glibc markers reject the host binary; no interpreter, procnto strings and Neutrino API symbols pass the qcc-built QNX binary. Exit codes make it a CI gate." |
| 0:55–1:20 | `check examples/sample-qnx-project` → 100/100; `gen` a starter | "check scores QNX 8.0 readiness — qcc targets, mkifs files, QNX APIs — and gen scaffolds a Neutrino message-passing starter in one command." |
| 1:20–1:50 | `log examples/logs/sample-build.log` → diagnostics + hints | "When a build breaks, log turns qcc and mkifs output into structured diagnostics with fixes: source the SDP env, link with qcc, check the mkifs search path." |
| 1:50–2:30 | QEMU booting QNX 8.0 IFS; sensorhub listening; client reply | "And the sample the tool generated and verified, running on QNX 8.0 under QEMU — message server up, client answered." |
| 2:30–2:55 | README + test run (27 tests OK) | "Zero dependencies, 27 tests, JSON everywhere. qnxscope: generate, diagnose, verify — for QNX 8.0. Thanks for watching." |

---

## QNX evidence: what exists now vs. what to capture with SDP 8.0

**Already in the repo (host-tool evidence, no QNX install needed):** QNX-specific ELF heuristics + Neutrino API table; qcc/mkifs log parsing with SDP fix hints; SDP 8.0 readiness checks; Neutrino starter generation; sample QNX project scoring 100/100; 27 passing tests including synthetic QNX-like ELF fixtures. Under the rules' host-tool evidence clause this already demonstrates a meaningful QNX connection.

**To capture with QNX SDP 8.0 + QEMU (strengthens Technological Implementation; do this — start by Mon 8 Dec, SDP download is large):**

1. **myQNX account + licence:** go to https://qnx.software/en/developers/get-started/qnx-everywhere → log in / create a myQNX account → complete the QNX Everywhere licence form → licence appears in myQNX License Manager (QNX says allow up to 1 hour).
2. **Install SDP 8.0:** install QNX Software Center, sign in, install QNX SDP 8.0 for your host OS. Keep the install path (examples below assume `~/qnx800`; adjust to yours).
3. **Build the sample:** `source ~/qnx800/qnxsdp-env.sh` → `cd examples/sample-qnx-project && make` → produces `./sensorhub` (AArch64). Screenshot the successful qcc build.
4. **Verify with qnxscope:** `python3 -m qnxscope inspect ./sensorhub --expect qnx` → screenshot the `likely-qnx` verdict + signals. (If the verdict surprises, send Muse the full output to tune heuristics honestly — never edit output.)
5. **Boot under QEMU:** `make image` (mkifs) → follow the QNX SDP 8.0 Quick Start Guide's QEMU target steps for AArch64 to boot the IFS → screenshot `sensorhub` listening and a client reply. Note the exact QEMU command used; add it to the repo README evidence section.
6. **Save evidence into the repo:** screenshots under `docs/evidence/` + the inspect output as `docs/evidence/inspect-sensorhub.txt`, then commit before submitting.

**Fallback if SDP/QEMU capture fails:** submit on the host-tool evidence already in the repo; the video then shows host commands + the sample project's 100/100 check, and the Devpost text states plainly that SDP capture was attempted (with the failure reason). Do not claim a QEMU run that didn't happen.

---

## Exact user steps (Abdulhafeez)

| When (Lagos) | Step |
|---|---|
| By Mon 8 Dec | Start the QNX Everywhere licence + SDP 8.0 install (steps 1–2 above) — multi-GB download, don't leave it to deadline week. Muse can walk through screenshots |
| 8–11 Dec | Capture SDP/QEMU evidence (steps 3–6 above); send Muse the screenshots/outputs to file into the repo |
| By Fri 12 Dec | Publish the repo **public** on GitHub (your account — create an empty public repo `qnxscope` and share the URL, or confirm the agent-account route). Confirm the MIT licence shows in the repo About section |
| 12–14 Dec | Record the <3:00 demo video (script above; Muse reviews a draft cut), upload to **YouTube as public**, send Muse the link |
| By Mon 14 Dec | Devpost: create/log in to your Devpost account at https://qnx.devpost.com/ → **Join Hackathon** (registration). Muse never creates accounts in your name |
| **Tue 15 Dec, by 18:00** (hard deadline 20:00 Lagos) | Submit on Devpost: category **Developer Tooling & Host Tools**, public repo URL, YouTube URL, description (paste-ready above), built-with tags. Submit 2 hours early; screenshot the confirmation |
| 15–29 Jan 2027 | Judging + community voting — share the entry link for Community Choice; keep the repo public and unmodified in substance until judging ends |
| ~4 Feb 2027 | Winners announced on Devpost/email |

Optional: **Best Codelab/Tutorial ($3,500)** — only enter if we publish a tutorial page (e.g. GitHub Pages from `docs/`) by 12 Dec; decide with Muse then. The codelab URL goes in the designated Devpost field.
