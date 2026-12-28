# First-use trial

The [participant packet](packet.py) contains the task, license, ISA and assembler. Give only the ZIP to the participant. Record prior experience with the project, ISA and assembly programming, and whether the participant is the project owner. A first-time programmer who owns the project can report a learnability trial. Independent third-party replication requires another person. The earlier [independent AI trial](../fresh/README.md) used a different task.

The source is frozen at 43296d7. Generate the packet before the participant begins. The ZIP SHA-256 in this checkout is `6625074bac575995de0985cdd0e713741e0100ea174a2b2390a30cef86082bec`. No human result has been recorded. Keep attempts private until permission to share them is explicit.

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
