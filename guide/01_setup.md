# 01 Setup

## What you need

| Tool | Version used | Why | Where it comes from |
|---|---|---|---|
| Icarus Verilog | 13.0 | Simulator for cocotb tests (same as the template CI) | distro package (`dnf`/`apt install iverilog`) |
| Verilator | 5.030 | Lint now, fast long random runs later | distro package |
| Yosys | 0.68 (OSS CAD Suite) | Lint read, quick synthesis, formal front end | YosysHQ OSS CAD Suite, unpacked in `~/eda/oss-cad-suite` |
| Python | 3.12 | cocotb, the model, the assembler, generators | system |
| uv | 0.12 | Creates the pinned Python env | <https://docs.astral.sh/uv/> |
| cocotb | 2.1.0 | Testbench framework (the template pinned 2.0.1; updated 2026-12-01, all suites re-run) | PyPI via `test/requirements-lock.txt` |
| cocotbext-uart / -spi / -i2c | 0.1.4 / 0.6.2 / 0.1.2 | Third-party protocol models for the protocol tests | PyPI |
| gh | 2.97 | Read CI results from the terminal | <https://cli.github.com/> |
| PyYAML | 6.0 | Only for `sw/regs/gen.py` (system Python has it) | system / PyPI |

Hardening (LibreLane + IHP PDK) runs in GitHub Actions, so nothing for it is installed locally.

## From scratch

1. On GitHub, create a repository from `TinyTapeout/ttihp-verilog-template` ("Use this
   template"). This project's is `shadow30812/tt-pex-jsc`. In Settings → Actions allow
   workflows; in Settings → Pages set the source to "GitHub Actions".
2. Clone it and create the Python env inside it (the env folder `pex/` is git-ignored):

```bash
git clone https://github.com/shadow30812/tt-pex-jsc.git pex && cd pex
uv venv pex --python 3.12
UV_LINK_MODE=copy uv pip install --python pex -r test/requirements-lock.txt
```

   `UV_LINK_MODE=copy` avoids a warning when the repo is on a different filesystem from
   uv's cache. A venv records absolute paths: if you move the repo, delete `pex/` and rerun
   the two `uv` lines.

3. Every session: `. ./env.sh` from the repo root.
4. Check: `cd test && make` should end with `TESTS=1 PASS=1`.

## CI

Three workflows run on every push:

| Workflow | What it does |
|---|---|
| `pex` (ours) | regs.yaml generated files up to date, Verilator/Yosys lint, unit tests |
| `test` (template) | `test/test.py` on RTL with Icarus |
| `gds` (template) | LibreLane hardening, Tiny Tapeout precheck, gate-level test, layout viewer |

Read results from the terminal:

```bash
gh run list --repo shadow30812/tt-pex-jsc --limit 5
gh run view <run-id> --repo shadow30812/tt-pex-jsc --log-failed
gh run download <run-id> --repo shadow30812/tt-pex-jsc -n unit-results
```

## Next

[02 Infrastructure blocks](02_blocks.md).
