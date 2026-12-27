# Delayed gate replay

The [sdf workflow](../../.github/workflows/sdf.yaml) reads the 50 MHz
[release artifacts](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52060174204).
It checks the netlist, SDF and IHP model hashes before writing scratch files.
Use Icarus 13 with the packages in `test/requirements.txt`. Extract each artifact
under its own name in `archive/` and fetch the two model files as in the workflow.

```sh
for corner in fast slow; do
  for suite in core usb ethernet; do
    bash tools/sdf/run.sh archive models "$corner" "out/$corner/$suite" "$suite"
  done
done
```

| Suite | Clock period | Checks at each corner |
| --- | --- | --- |
| core | 20 ns | UART transmit, SPI controller, I²C write with ACK and NACK |
| usb | 20.832 ns | Full-speed control read and enumeration with host SPI service |
| ethernet | 25 ns | Two digital Manchester transmit frames and one receive phase |

Icarus crashed on the original INTERCONNECT section. The adapter applies
98,810 standard-cell IOPATH entries through `$sdf_annotate`. It translates
64,093 interconnect entries into sink delays, leaving zero-delay connections
intact. The two behavioral SRAMs use 32 output delays from their A_CLK paths.
The scratch cell models use 1 ps precision. Fast selects the minimum column,
slow the maximum. The original files stay unchanged.

The checker reads the simulation log and XML. It rejects SDF warnings, missing
tests and mismatched delays on both clock edges at the first buffer. The
measured rising edge took 116 ps on the wire and 90 ps through the cell at
the fast corner, and 231 ps plus 209 ps at the slow corner. This spot check
does not establish that every conditional path fired.

Icarus does not enforce the 1,802 TIMINGCHECK blocks. The adapter omits them.
Continuous assignments model inertial delay and the SRAM model does not
simulate internal timing failures. Use [extracted STA](../../docs/hardening.md)
for setup and hold. These simulations exercise selected traffic only.
