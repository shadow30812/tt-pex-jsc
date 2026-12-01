# The engineering workflow
<!-- summary: The tools around the design that keep a chip project reproducible: git (commits, branches, tags, worktrees), continuous integration with GitHub Actions, artifacts, path filters and skip markers, pinned Python environments, Makefiles, seeds, snapshots of every green layout, and how an AI assistant was used safely. -->

A chip project produces RTL, firmware, models, tests, configuration, layouts and reports, and they
must all agree with each other at every moment. This chapter covers the practices that make that
manageable. None of them is specific to chips, but chips make their absence expensive: a layout run
takes hours, and the result has to be traceable to exactly the source that produced it.

## Version control with git

**git** records the history of a folder (a **repository**) as a chain of **commits**. Each commit is a
snapshot of every file plus a message, identified by a hash such as `0dfbe5e`. Any commit can be
checked out again exactly.

| Concept | What it is | Used for |
|---|---|---|
| **Commit** | A snapshot with a message and a parent | Every meaningful change |
| **Branch** | A movable name pointing at a commit; new commits advance it | Parallel lines of work (an experiment, a variant) |
| **Tag** | A fixed name for one commit | Marking a release or a known-good state |
| **Remote** | Another copy of the repository, e.g. on GitHub | Backup, sharing, CI |
| **Merge** | Combine two branches' histories | Bringing an experiment back to `main` |
| **Worktree** | A second checkout of the same repository in another folder | Running something on one commit while editing another |

Good commit messages say *what* changed and *why*, so that the history explains the design.

> **In PEX** Each layout experiment ran on its own branch (`sram-codec1`, `sram-codec1-corner`,
> `exp-imem32`) so several could build in parallel. Every green layout is kept as a branch *and* a
> tag named `green-<variant>-<date>`, for example `green-codec1-corner-2026-12-01`. The mutation
> script (chapter 12) builds each mutant in a throwaway `git worktree` pinned to one commit, so the
> real source tree is never modified.

## Continuous integration

**Continuous integration** (CI) runs the build and tests automatically on every push, on a clean
machine. It catches the classic failures: a file missing from the commit, a test that only passes on
one laptop, a change that broke a build variant nobody ran.

**GitHub Actions** is GitHub's CI. A **workflow** is a YAML file in `.github/workflows/` that says
when to run (`on: push`) and what to do: **jobs**, each a list of **steps** on a fresh virtual
machine (a **runner**). Jobs can depend on each other (`needs:`). The result of each run is shown
next to the commit as a green tick or a red cross.

> **In PEX** Five workflows:
>
> | Workflow | From | Does |
> |---|---|---|
> | `gds.yaml` | TT template | LibreLane hardening, then `precheck`, `gl_test`, `viewer` (chapters 6, 7) |
> | `test.yaml` | TT template | cocotb chip tests on the RTL |
> | `docs.yaml`, `fpga.yaml` | TT template | Datasheet check; FPGA bitstream |
> | `pex.yaml` | PEX | Lint, generated files up to date, unit tests, model and assembler tests, lockstep, formal, and the SRAM and codec builds |

### Artifacts

A job's output files (layouts, logs, waveforms, reports) disappear with its virtual machine unless
they are uploaded as **artifacts**, which can be downloaded from the run's page for a limited time.

> **In PEX** The `gds` job's artifact holds the whole LibreLane run directory, the GDS and the
> precheck reports. The snapshot folders in `green_snapshots/` (outside the repository) keep a copy
> of each green run's artifacts, so they survive GitHub's retention limit.

### Not running what is not needed

A full hardening run takes hours. Two mechanisms avoid wasting them:

- **path filters**: `gds.yaml` runs only when files that affect the chip change (`src/**`,
  `info.yaml`, `docs/info.md`, `test/**`, the macro files, the workflow itself), and never on tags;
- **skip markers**: a commit message containing `[skip ci]` starts no workflows at all, which PEX
  uses for documentation-only commits.

> **Pitfall** A tag push used to trigger the full `gds` workflow again on an identical commit, for
> another 4 to 6 hours. The workflow now ignores tags. Likewise, when a newer push supersedes a running
> build, the older run is cancelled by hand rather than left to finish.

## Reproducibility

A result is only useful if someone else (or you, in a month) can produce it again.

| Practice | Why |
|---|---|
| **Pinned dependencies** (exact versions in a lock file) | A tool update must not silently change results |
| **Project-local environments** | Each project has its own tool versions |
| **One command per result** | `make`, `./run.sh`, `pytest`: no hidden manual steps |
| **Seeds printed and settable** | Random tests reproduce exactly (chapter 10) |
| **Generated files checked in CI** | Docs and RTL cannot drift from their source (chapter 3) |
| **Documented commands next to numbers** | Every claim says how to check it |

> **In PEX** Python packages live in a project environment `pex/` created with **uv** and pinned
> in `test/requirements-lock.txt` (cocotb 2.1.0 and the bus models). `. ./env.sh` activates it and
> adds the open-source CAD tools to the `PATH`. `docs/verification.md` ends with the command for every
> number it reports, and the theory pages you are reading are rebuilt with one command
> (`python3 theory/build.py`).

### Make

**Make** runs commands described in a `Makefile`: targets, the files they depend on, and the commands
that build them. cocotb uses it to compile the simulation and run the tests. Variables on the command
line (`make SRAM=yes`) select variants (chapter 11).

## Snapshots: never lose a green chip

A layout that passes every check is the most valuable state in the project, and a later change can
break it in ways that take hours to discover. PEX's rule: **when a layout passes, save that exact
commit first** (branch, tag and downloaded artifacts) before any further work. Then the worst a failed
experiment can do is waste time.

> **In PEX** Five green snapshots exist (`green-main`, `green-sram`, `green-sram-corner`,
> `green-codec1`, `green-codec1-corner`, all dated 2026-12-01). The submitted build is
> `green-codec1-corner-2026-12-01`.

## Keeping a fallback

Risky changes (the SRAM macro, the codec) were made as *build options*, not replacements. The
flip-flop build and the no-codec build stay compilable and tested in CI, so the project could always
retreat to a known-good design.

## Working with an AI assistant

PEX was built by one person with an AI coding assistant. The main risk of AI-written hardware is the
independence problem of chapter 10 in a stronger form: one mind writing both the design and its tests
will make them agree. The workflow was built around that:

- **the spec is the only channel**: the golden model was written by a separate session that saw only
  `docs/`, never `src/` or the RTL tests;
- **external answer keys**: third-party bus models and references written from published standards;
- **properties from the spec, never from the RTL** (chapter 13);
- **every claim has a command**, so nothing rests on the assistant's word;
- **a human decides** spec questions, design trade-offs and what gets submitted.

> **In PEX** `docs/ai_use.md` records who did what, the mistakes the assistant made and what caught
> each one; `guide/11_ai_assistant.md` describes the working method.

## Summary

- git keeps every state recoverable; branches run experiments in parallel; tags and snapshots
  protect known-good layouts; worktrees isolate throwaway builds.
- CI runs every check on every push; artifacts keep its outputs; path filters and `[skip ci]` avoid
  wasted hours.
- Pinned environments, one-command results and printed seeds make results reproducible.
- With an AI assistant, independence of the answer key is designed in, not assumed.

Next: [From GDS to silicon](17_silicon.md).
