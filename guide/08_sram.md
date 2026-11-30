# 08 SRAM instruction memory

| File | What |
|---|---|
| `src/pex_imem.v` | `IMPL = "FF"` (flip-flops, default) or `IMPL = "SRAM"` (one IHP `RM_IHPSG13_1P_64x16_c2` macro) |
| `src/tt_um_shadow30812_pex.v` | Define `PEX_SRAM` to build both engines with the SRAM; otherwise FF |
| `test/ip/ihp_sram/` | IHP's own Verilog models of the macro (Apache 2.0, unchanged), for simulation only |
| `test/unit/unit_imem.py` | Both implementations against one Python reference |
| CI `pex` workflow | Runs the chip tests and lockstep with the SRAM too, so both builds stay tested |

State: RTL done and verified in simulation. Hardening with the macro (placing it, power
straps, timing libraries) is the next step, below.

---

## Theory

### Why bother

Each engine's IMEM is 64 words of 16 bits: 1024 storage bits. As flip-flops that is
1024 flops plus a 64-to-1 read multiplexer 16 bits wide, per engine. In the hardened FF
build, about 2000 of the chip's 3800 flops are IMEM. They dominate area, the clock tree
(fanout 3812) and, above all, routing congestion: detailed routing took 3 to 4.5 hours and
pushed the build past GitHub's 6-hour job limit (06 / handoff). An SRAM macro stores the same
bits in a dense array that the router treats as one block with a few dozen pins.

### What a macro is

A **macro** is a block someone else already laid out. The flow does not synthesize or place
anything inside it; it only needs:

- **LEF**: the outline and where the pins and blocked layers are, so placement and routing
  can work around it;
- **GDS**: the actual layout, merged into the final chip;
- **Liberty (.lib)**: pin timing per corner, so STA can time paths through it;
- **CDL / SPICE netlist**: for LVS;
- a **Verilog blackbox** (ports only) for synthesis, and a behavioural model for simulation.

IHP has no open SRAM compiler, only a set of fixed macros. `RM_IHPSG13_1P_64x16_c2` is 64 x
16, single port: exactly one engine's IMEM.

### Single port, registered read

The macro has one address bus for both reads and writes. Read data appears the cycle after
the address (a registered read), and holds when no read is enabled. That is the same
contract as the FF IMEM, which the engine already relies on: it addresses the IMEM with the
*next* PC so that IR is always IMEM[PC] with no fetch cycle (03).

Single port means the wrapper has to share the address between the engine's fetch and the
host's program loader:

```
A_ADDR = we ? waddr : raddr      A_WEN = we      A_REN = ~we      A_MEN = 1      A_DLY = 1
```

The host can only write an IMEM while its engine is halted (the caller gates `we`), so a
write never steals a fetch that matters. The one visible difference: in the cycle after a
write, the SRAM's output still holds its previous read, where the FF array would show the
old word at the fetch address. The engine is halted, and the cycle after that both agree
again. The unit test models this difference exactly, and lockstep (which compares every pad
every cycle against the golden model) sees no difference at all.

`A_DLY` selects an internal timing option; IHP's model stops the simulation unless it is 1.
With `IMEM_DEPTH` below 64, the unused high address bits are 0.

---

## Design choices

| Choice | Alternatives | Why | Cost |
|---|---|---|---|
| One 64x16 macro per engine | One shared 128x16 macro (doesn't exist); a dual-port macro (`2P_64x32`, wider than needed) | Exact fit; each engine fetches every cycle, so sharing one port would need arbitration | Two macros to place |
| Share the port: write only while halted | Dual-port macro so the host can write while running | The spec already says the host loads a halted engine (isa.md 2) | None for the spec |
| `A_MEN` tied to 1 | Enable only on access | The engine fetches every cycle anyway | None |
| Select with a define (`PEX_SRAM`), FF default | Change the parameter default | Everything that worked keeps working untouched; the FF build stays the fallback | One more switch |
| Use IHP's own models in simulation | Write our own model | The vendor model is what the macro claims to do, including the `A_DLY` check | None (Apache 2.0) |

## Reproduce

```bash
. ./env.sh
cd test/unit && python -m pytest -q -k imem            # FF and SRAM, depth 64 and 32
cd test && make SRAM=yes                               # chip tests with the SRAM (3/3)
cd test/lockstep && PEX_SRAM=1 SEEDS=6 python -m pytest -q   # lockstep with the SRAM
```

`pytest -s -k imem` prints how many reads were checked and how many write-cycle holds the
SRAM had (about 5900 and 1200 per run). The check was mutation-tested once: with `A_REN` tied
to 1 (write-through, so a write cycle shows the new data) the SRAM tests fail.

## Next: hardening with the macro

Follow [urish/ttihp-sram-test](https://github.com/urish/ttihp-sram-test):

1. `macro/RM_IHPSG13_1P_64x16_c2/`: LEF, GDS, the three `.lib` corners and the CDL from
   IHP-Open-PDK `ihp-sg13g2/libs.ref/sg13g2_sram/{lef,gds,lib,cdl}/` (about 0.9 MB).
2. `src/RM_IHPSG13_1P_64x16_c2.v`: a blackbox with the eight ports, listed in
   `src/config.json` `MACROS.nl`.
3. `src/config.json`: a `MACROS` entry with two instances (the hierarchical names of the two
   `u_sram` cells) with `location` and `orientation`, `PDN_MACRO_CONNECTIONS` for
   `VDD!`/`VSS!` and `VDDARRAY!`, `PDN_CFG` with the template's `pdn_cfg.tcl`,
   `VERILOG_DEFINES: ["PEX_SRAM"]`, and the macro libs mapped per corner.
4. Harden on a branch. Then gate level: the `gl_test` job needs the macro's Verilog model,
   which the template takes from the PDK.
