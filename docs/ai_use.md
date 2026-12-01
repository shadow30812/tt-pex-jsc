# How AI was used

PEX was built by one person with an AI assistant (Anthropic's Claude, through Claude Code),
which the competition allows. The interesting part is not the tool but the flow around it:
AI makes code cheap and confident, so the flow was designed to catch the assistant's mistakes
rather than trust its output. This page describes that flow first, then who did what, then
where the assistant went wrong and which part of the flow caught it.

## The method: keeping AI output checkable

The risk with AI-written hardware is a design and its tests that agree with each
other because the same mind wrote both. The method was built around that risk:

1. **Spec first, and the spec is the only channel.** The RTL and the golden model were written
   in separate sessions. The model session saw only `docs/`, never `src/` or the RTL tests.
   When the two disagreed (10 times, see [verification.md](verification.md)), the question
   was settled in the spec, then the wrong side was fixed. Five of those were spec gaps that a
   single author would likely have filled the same way on both sides, and so never noticed.
2. **Independent answer keys** for protocols: third-party cocotb bus models, and reference
   models written from the standards (USB 2.0, NEC), not from the firmware.
3. **Nothing is claimed without a command.** Every number in the README and `docs/` has a
   command next to it, and results are taken from tool output, not from the assistant's
   summary.
4. **Snapshots before changes.** When a layout passed, that exact commit was saved on its own
   branch and tag, with its artifacts downloaded, before any further work.
5. **A written state kept current after every step**, so the work never depended on one chat
   session.

Measured by what it found: the separation in point 1 exposed 5 RTL bugs and 5 spec gaps
([verification.md](verification.md)). The mistakes in the table at the end of this page were
each caught by an outside check (a test, a reference model, a rerun, the CI run list), not by
the assistant reviewing its own work.

## Who did what

| | Author | AI assistant |
|---|---|---|
| Goal, scope, plan | Owned the plan (architecture choice, tiers, verification levels, the case-study rule); chose between alternatives at every decision point | Drafted options with costs; explained theory |
| Specification (`docs/`) | Approved every ISA decision (D1-D15) and spec answer before code relied on it | Drafted the ISA, register map and the 39 spec questions |
| RTL, model, assembler, firmware, tests, formal, CI | Reviewed, ran, asked for changes and corrected some parts| Wrote most of the code |
| Usability check of the ISA: PS/2 receiver (`ps2_rx.pex`) | Wrote a new protocol's firmware without help, from the PS/2 frame format and `docs/isa.md` alone, as a test that someone other than the ISA's drafter can program the chip. It was correct on the first run and matched an answer key written separately | Wrote the answer key and the keyboard model before seeing the firmware (`ps2_ref.py`), then the tests, a timeout variant and the playground scenario |
| Hardening | Chose the SRAM IMEM, the codec in one engine, which layout to submit | Ran and diagnosed the LibreLane campaigns on GitHub Actions; read the logs |
| Verification verdicts | Final say when the RTL, model and spec disagreed | Proposed the verdict with evidence from the spec |

The author came to PEX with digital design coursework and RTL projects of their own. The
detailed records in `docs/` were written alongside the work, so every result can be reproduced
and the project continued without the assistant.

## Where the AI went wrong, and what caught it

| What happened | Caught by | Lesson kept |
|---|---|---|
| A formal property for the host bridge was written to match the RTL's behaviour, not the register spec; it proved a bug correct | an L4 concurrency test lost a byte 1 run in 10 | properties are written from `docs/` only |
| Editing files while a long lockstep run used them produced 45 false failures | the failures did not reproduce | volume runs only from a frozen git worktree |
| Pushing snapshot tags started 16 duplicate 3-6 h layout runs | the CI run list | the layout workflow now ignores tags and runs only when chip inputs change |
| An early NEC receiver sampled a 1 T-wide window with one fixed-time sample (+-2.5 % margin) | the reference model's timing sweep | sample in the middle of the window that separates the cases, or poll |
| The case-study selection rule used the short commit hash without saying so | writing it up | recorded in [case_study.md](case_study.md) rather than hidden |

## What it changed

The assistant made it possible for one person to build a chip with a cycle-exact golden
model, random lockstep, formal proofs and a hardened SRAM layout in days. It did not remove
the need for judgment: most of the author's time went into decisions (what to build, what to
cut, which result to trust) and into checking. The commit history and `docs/` record both.
