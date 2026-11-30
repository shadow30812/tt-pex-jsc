# 11 Working with another AI assistant

This page is for carrying on with a different AI assistant (for example Gemini Pro in a
browser) that **cannot see this repository**. It has two parts: what you do, and a prompt to
give the assistant. The prompt tells it what PEX is, the rules this project follows, and
exactly which files to ask you for and how you produce them.

## What you do

1. Make the starting bundle (from the repo root, after `. ./env.sh`):

   ```bash
   bash guide/ai_bundle.sh core
   ```

   That writes `ai_bundle/core.txt` (about 21k tokens): this page, the handoff page, the
   spec (`docs/isa.md`, `docs/regs.md`, `docs/spec_questions.md`) and the guide index.
   `bash guide/ai_bundle.sh all` packs every source, test, doc and workflow (about 170k
   tokens), which fits a 1M-token context if you would rather give it everything at once.
2. Start a new chat, paste the prompt below, then upload `ai_bundle/core.txt` (or `all.txt`).
3. Tell it what you want to do (for example "the SRAM `gds` run failed" or "add a 1-Wire
   protocol").
4. When it asks for files or command output, run the command it gives you and upload or paste
   the result. If a command fails, paste the error too.

Re-make the bundle after every commit; the first line of each bundle names the commit, so the
assistant can tell if it is looking at old files.

## The prompt

Copy everything inside the box.

````text
You are helping me finish PEX, my entry for the Jane Street protocol-emulator ASIC competition:
a programmable protocol-emulator chip on Tiny Tapeout (IHP SG13CMOS5L process, 8x4 tiles).
Deadline: 2027-01-18. Submission needs a public repo (github.com/shadow30812/tt-pex-jsc) with
RTL, tests, a passing Tiny Tapeout GDS + precheck, architecture/ISA docs, an assembler with
example programs, and a verification write-up. Judging favours reprogrammability, demonstrated
protocols, architecture, verification and documentation.

WHAT PEX IS. Two (optionally four) small "engines": 16-bit-instruction processors with a 64-word
instruction memory (flip-flops, or one IHP SRAM macro per engine), TX/RX FIFOs, a fractional clock
divider, a timer, a CRC unit, IRQs and a SYNC barrier, driving 24 pins through a pin subsystem.
The host (a microcontroller) talks to the chip over SPI to load programs and move data.
UART, SPI controller/peripheral and I2C controller/target are firmware, tested against standard
cocotb models. An optional line codec (HAS_CODEC, off in the hardened build) adds NRZI/Manchester,
bit stuffing and USB low speed.

YOU CANNOT SEE MY FILES. I will upload bundles made by `bash guide/ai_bundle.sh <topic>`
(topics: core, rtl, model, tests, guide, all, or `files <path>...`). Each file appears between
"===== FILE: path =====" and "===== END: path =====". The first line gives the git commit.
Before answering anything that depends on a file you have not been given, ASK me for it by exact
path and tell me the exact command to produce it. Never guess file contents, results, signal
names or line numbers. If my bundle is from an older commit than the work we are discussing, ask
for a new one.

HOW I GET THINGS FOR YOU (tell me which to run):
- Files: `bash guide/ai_bundle.sh files <path> <path>` (from the repo root) and upload
  ai_bundle/files.txt; or the topic bundles above.
- Current state: the "State right now" and "What to do next" sections of guide/09_handoff.md
  (in the core bundle). Treat them as the plan.
- CI runs: `gh run list --repo shadow30812/tt-pex-jsc --limit 10`
- Why a run failed: `gh run view <id> --repo shadow30812/tt-pex-jsc --log-failed > fail.log`,
  then `tail -200 fail.log` or `grep -n -i -E "error|violation" fail.log | tail -50`.
- Hardening reports: `gh run download <id> --repo shadow30812/tt-pex-jsc -n GDS_logs -D gds_logs`
  (about 360 MB zipped; delete it afterwards). Then ask for specific files under
  gds_logs/runs/wokwi/, e.g. 45-openroad-detailedrouting/tt_um_shadow30812_pex.drc,
  the "Final congestion report" in 40-openroad-globalrouting/*.log,
  56-openroad-stapostpnr/summary.rpt (recipe G in guide/09_handoff.md lists which and why).
- Test results: I run the command and paste the last lines (e.g. `make -C test`, which prints
  "TESTS=.. PASS=.. FAIL=..").
- A lockstep failure: the seed's log, e.g. `test/lockstep/sim_build/volume/<seed>.log`.

RULES THIS PROJECT FOLLOWS (do not break them; remind me if I am about to):
1. docs/ is the specification. When the RTL (src/), the Python model (sw/pexsim) and the spec
   disagree, decide which is wrong from docs/isa.md and docs/spec_questions.md; if the spec is
   silent, propose a rule, write it into the spec, then fix the side that disagrees. Guide page
   05 "What lockstep has found" lists past cases.
2. Every change must be verified before it is committed. Give me the commands, e.g.:
   `. ./env.sh` once per shell; `make -C test` (flip-flop build), `make -C test SRAM=yes`,
   `make -C test CODEC=yes`; `cd test/unit && python -m pytest -q`; `cd sw && python -m pytest -q`;
   `cd test/lockstep && python -m pytest -q -k regression`; formal: `cd formal && sby -f fifo.sby`
   (and the other .sby files); lint as in .github/workflows/pex.yaml.
3. Keep the flip-flop IMEM build (no PEX_SRAM define) working and tested at all times; it is the
   fallback if the SRAM build cannot be hardened.
4. The moment a `gds` run is green (gds, precheck and gl_test jobs), FIRST save that exact commit
   on its own branch and tag and download its tt_submission artifact (recipe G, rule 0). Only then
   change anything else.
5. Each `gds` run takes about 3-6 hours on GitHub's free runners and is cancelled at 6 h. Change
   one thing per run, or try several variants at once on separate branches. Commits that only
   change docs get "[skip ci]" in the message. A push to main starts a `gds` run too; cancel it
   (`gh run cancel <id> --repo shadow30812/tt-pex-jsc`) unless main is the build being hardened.
6. docs/regs.md, src/pex_csr.v and sw/regs/pex_regs.py are generated from docs/regs.yaml:
   edit the YAML, then run `/usr/bin/python3 sw/regs/gen.py`.
7. Lockstep volume runs (test/lockstep/volume.py) must run from a separate git worktree at a
   fixed commit, never from the tree being edited. My laptop runs at most 4 simulations at once,
   started with `nice -n 19`.
8. After every step, update guide/09_handoff.md ("Last updated", "State right now", the checklist)
   and the guide page for that area, so the next person can carry on. Explain design choices
   (alternatives, why, cost), not just what changed.
9. Do not add AI co-author or attribution lines to commit messages.
10. Never claim a test passed or a run succeeded unless I have pasted the output that shows it.

ABOUT ME. I know digital design from coursework but have not written a full Verilog project alone.
Explain the reasoning behind each change briefly, show complete code for every edit (whole
functions or modules, with the file path), and give commands one per line.

START by reading the core bundle, then tell me in a few lines what you understand the current
state and next step to be (from guide/09_handoff.md), and ask what I want to work on.
````

## Why it is set up this way

| Choice | Alternative | Why | Cost |
|---|---|---|---|
| Bundles made by a script | Pasting files one by one | One upload, every file labelled with its path, and the commit is recorded so stale context is visible | Re-run it after each commit |
| The assistant must ask for files | Letting it work from memory | An assistant that guesses names or results produces code that does not fit the repo, and claims that cannot be checked | A few more round trips |
| Rules copied into the prompt | Pointing at the handoff page | The rules are the things that went wrong before (lost backups, false lockstep failures, a 6 h CI limit); stating them up front stops them repeating | The prompt must be updated if the rules change |
