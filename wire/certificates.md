# Wire binary timing certificate

From the repository root, use a fresh output directory.

```sh
PYTHONPATH=sw python -m partition sw/partition/examples/wire.json OUT
python -I wire/certify.py OUT --spec sw/partition/examples/wire.json
```

The standalone checker reads the two JSON images. It uses only the claimed
bound and deadline from report.json, requiring computed bound ≤ claim <
deadline. Pass the original trusted declaration with `--spec` to compare
every recovered field and the deadline. Without it, a valid alternative
program or changed deadline may pass. Assembly text, report metadata and
the actual loading process are outside the check.

## Argument under [ISA v1](../docs/isa.md)

* Both configurations and all 63 E0 words must match the gateway profile.
  Assume reset state, enabled engines at 50 MHz, zero timer prescale,
  G0–1 filtered with PIN_FILT0=15, E0 open drain on G0–1, G2–7 stable, E1 owning
  G13–15, no codec override, debug stops or host traffic. E0 has consumed
  its initial address 0x52. Start each [specified exchange](language.md)
  with both queues empty, E1 idle, and a master respecting gateway timing
  and clock stretching.
* E0 PC 53 pushes the selector. At read ACK falling SCL, E0 waits at
  PC 22. Allow fifteen cycles including seven for filtering, for two synchronization stages, WAIT retirement,
  MOV, chain PUSH and FIFO visibility with slack. PC 25 consumes the reply.
  At most two words queue toward E1 and one toward E0, both below depth
  four. Charge even the selector preparation after token visibility.
* The checker consumes the entire E1 image, matching opcode, operands,
  side-set, delays and branch destinations. Only G13 command writes and
  G14–15 clock/select side-set are allowed. All 256 selector values give
  the recovered command with bit 15 clear. Only BUSY can return to the
  attempt header, after testing then setting bit 15. The unchanged Y then
  supplies the same low bits and prevents another retry.
* Each SET X plus decrement loop executes X+1 bodies. Each phase sums
  decoded instruction costs including padding before taken branches.
  WAIT on G9 immediately follows a nonzero timer start and costs at most
  the reload even if READY never arrives. The checker charges this on
  every path, then follows timeout, G10 BUSY or reply processing through
  exactly one blocking chain push. Path totals include that push and
  exclude the return jump and subsequent I²C transmission.

For the example the largest charge is 446 cycles on retry then success.
These are conservative architectural bounds. The checker recognizes a
restricted code shape and does not prove external peer behavior, physical
timing, or equivalence of RTL and silicon to the ISA.
