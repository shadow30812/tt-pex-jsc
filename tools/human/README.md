# Independent human implementation trial

The [participant packet](packet.py) contains the task, license, ISA and assembler. Give only the ZIP to the participant. Record prior familiarity with the ISA and assembly programming, active time, attempts and any help received. Independence here means the participant implemented the task unaided from the packet. The trial measures whether the supplied materials suffice for the task. The earlier [independent AI trial](../fresh/README.md) used a different task.

The original packet SHA-256 is `6625074bac575995de0985cdd0e713741e0100ea174a2b2390a30cef86082bec`. The v1.10 assembler adds a divider rounding check in `pexasm/asm.py`. Building the packet on 4fa0331 with Python 3.12.16 and zlib-ng 1.3.1 yielded `19944e9d0b369e9b75645f3bc0da9d501ee723ee0ff0ba67f89ebbd8f1ba9f92`. Only that assembler file differed in the extracted contents. Freeze the actual ZIP and its hash before the participant begins. Record the edition used and preserve the original archive. No independent human pass has been published. Keep attempts private until permission to share them is explicit.

## Examiner instructions

Run from the repository root. Keep the first attempt and final source separately. Do not run submitted scripts. Grade the assembly text and preserve the JSON output and failures for each attempt. Record any help, total active time and assembly failures. Never repair an attempt before scoring it.

```sh
d=$(mktemp -d)
python3 tools/human/packet.py "$d/task.zip"
sha256sum "$d/task.zip"
CCACHE_DISABLE=1 bash tools/fresh/build.sh "$d/driver"
PYTHONPATH=sw python3 tools/human/grade.py "$d/driver/Vtt_um_shadow30812_pex" answer.pex 100
PYTHONPATH=sw python3 tools/human/grade.py "$d/driver/Vtt_um_shadow30812_pex" answer.pex 1
```

The first run accelerates the divider and stimulus by 100. It sweeps the byte space and interruption cases. The full-rate check retains the original divider for valid commands, near misses, interruptions and recovery. Both use the existing external-pin driver on SRAM RTL. A passing test covers those patterns, without establishing a universal timing guarantee. Apply the same rules to every participant.

## Guided edition

For a first encounter with assembly, run
`python3 tools/human/packet.py --guided guided.zip`.
The [warm-up](START-HERE.md) includes a one-pin exercise, a clock
diagram and an assembler reference. It uses the same task and grader.
Record the packet digest, prior experience, warm-up time, task time
and any outside help. Report this edition separately from the original
because it supplies more instruction. A trial with outside assistance
can inform documentation but does not meet the unaided condition.
Keep the participant's identity and work private unless they consent.
