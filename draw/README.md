# Public draw · PEX v1.13

Before drand mainnet round 6780391, freeze the twelve pairs and selection
function in select_tasks.py. Use https://api.drand.sh/public/6780391
and compare a second public mirror. Verify the signature digest locally.
Use the low bit of successive digest bytes to choose left (0) or right (1)
in each pair. No redraw, replacements or discarded failures.

Freeze hardware, assembler, compiler and ISA at v1.12-submission,
dbb7e2a2e432ab0b0fced0262ba9033e2bbc4f8e. These are new device operations
or interfaces, including relatives of existing protocols. Do not count
them as twelve new families. Test one digital operation each, with
externally varied payloads. Respect the selected device's wire order and
document simplifications, framing by host and actual timing. Exclude analog,
optical and RF stages. No firmware from the example library in the packet.

After selection freeze explicit transaction profiles and a separate grader
before isolated AI programmers receive the profiles, syntax, assembler and
ISA. One first hand-in per target, one optional revision with category-only
feedback. 64 words per engine. No runtime management assistance beyond
loading inputs and collecting outputs. Compare against independent peers
or decoders, include negative controls and preserve first failures. Report
model, SRAM RTL and functional gates separately. No hardware inference.

## Outcome

[Precommit 57f8fcd](https://github.com/shadow30812/tt-pex-jsc/commit/57f8fcdd75b4092c8cfa54a5f3b221f7e5540c2d)
preceded [round 6780391](round.json) by 117 seconds by commit time. Two
public endpoints agreed. The script checks the digest of the supplied
signature, without independently verifying the beacon signature. An
isolated AI grader froze [profiles](profiles.md) and [checks](score.py).
Three AI solvers used separate contexts, with a shared filesystem and model
family. The packet included the v1.12 ISA, tools/human/SYNTAX.md, pexasm
and the profiles. These are bounded digital exercises. The PSX operation
omits ACK, display and printer writes are nibble fixtures and the servo,
IR and encoder profiles run at accelerated speed.

| Exercises | First submission | Final outcome |
|---|---|---|
| 01–02 | Assembly errors. The first solver’s reading of the profiles was truncated. | Passed after category-only feedback and access to the full packet. |
| 03 | Invalid fixture and assembly error. A 24-bit pixel cannot fit one 16-bit TX word. | Separate corrected run passes with upper byte then lower word. |
| 04–06 | All three passed. | Both inputs passed per exercise. |
| 07–12 | All six passed. | Both inputs passed per exercise. |

Nine first submissions passed among eleven scorable tasks. All eleven
eventually passed plus the separate corrected exercise. The
[transport shim](transport.py) only splits the pixel. All final tests
passed in the model, SRAM RTL and functional gates. Each of four batches
of three programs produced byte-identical RTL/gate output records after
aligning the management run command to a falling chip clock edge. The
earlier HT12E start differed by one cycle on both vectors, with identical
pulse widths. Changing reset and observation phase alone did not fix
that difference. Both earlier [RTL](records/unaligned-rtl.json) and
[gate](records/unaligned-gate.json) captures remain available. First-edge
latency was outside the frozen score.

The private AI hand-ins are represented by [source hashes](records/submissions.json).
Run `make wire-challenge` for rescoring the recorded outputs, checking
the old offset and running 96 negative scorer controls. Public records
deduplicate matching simulations. A fresh simulation of the private
answers requires the original files. [Measured rates](rates.md) come
from `python3 draw/rates.py`. The separately authored [physical programs](../fpga/draw/README.md)
and [concurrency example](concurrency/README.md) are public.
