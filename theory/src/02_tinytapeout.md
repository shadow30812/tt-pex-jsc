# Tiny Tapeout and the competition
<!-- summary: How a hobby or student design gets onto real silicon cheaply: multi-project shuttles, Tiny Tapeout's tiles and fixed pin interface, the template repository, info.yaml, the demo board, and the rules of the competition PEX was built for. -->

Chapter 1 ended with the cost of the first chip: a full mask set for even an old process costs
far more than an individual can pay. This chapter explains how Tiny Tapeout makes that cost
small, and what it asks of a design in return. Almost every constraint PEX lives with (8 inputs,
8 outputs, 8 bidirectional pins, a fixed area, a fixed toolchain) comes from here.

## Tape-out, masks and shuttles

**Tape-out** is the moment a finished layout is sent to the factory. The word survives from
the days when the layout went on magnetic tape. After tape-out nothing can be changed: the
next step is making masks.

A **foundry** (the factory; for PEX, **IHP** in Frankfurt (Oder), Germany) makes chips for
other people's designs. One set of masks can print many copies of a die across a wafer, and
the masks are the expensive part. So foundries and organisers run **multi-project wafers**
(MPW), also called **shuttles**: many unrelated designs share one mask set, each getting a
small rectangle, and the cost is split between them.

| Way to get a chip | Who pays for masks | Typical cost | Typical area |
|---|---|---|---|
| Own mask set | You, alone | Very high | Whole reticle |
| MPW shuttle | Shared between dozens of projects | A fraction of that | A few mm² |
| Tiny Tapeout | Shared between hundreds of projects | Small, priced per tile | Tiles of about 0.03 mm² each |

> **Note** A **reticle** is the largest area a lithography machine exposes in one shot (a few
> cm²). Shuttles carve the reticle into slots; Tiny Tapeout carves one slot further into tiles.

## Tiny Tapeout in one picture

**Tiny Tapeout** (TT) is a project that puts hundreds of small designs on one die. Each design
gets one or more **tiles** in a grid. In the middle of the die sits shared logic: a **mux**
(multiplexer) that connects exactly one design at a time to the chip's real pins, and a small
controller that selects which one.

<figure>
<svg viewBox="0 0 560 250" width="560" xmlns="http://www.w3.org/2000/svg" fill="none" stroke="currentColor" stroke-width="1.5">
<rect x="20" y="20" width="520" height="210" rx="6"/>
<text x="30" y="40" fill="currentColor" stroke="none" font-size="13">Tiny Tapeout die</text>
<g font-size="10" fill="currentColor" stroke="none">
<text x="40" y="70">project</text><text x="110" y="70">project</text><text x="180" y="70">project</text>
<text x="330" y="70">project</text><text x="400" y="70">project</text><text x="470" y="70">project</text>
</g>
<rect x="35" y="55" width="60" height="25"/><rect x="105" y="55" width="60" height="25"/><rect x="175" y="55" width="60" height="25"/>
<rect x="325" y="55" width="60" height="25"/><rect x="395" y="55" width="60" height="25"/><rect x="465" y="55" width="60" height="25"/>
<rect x="35" y="150" width="200" height="60" stroke-width="2.5"/>
<text x="45" y="175" fill="currentColor" stroke="none" font-size="12">one 8x4-tile project (PEX)</text>
<text x="45" y="195" fill="currentColor" stroke="none" font-size="10">tt_um_shadow30812_pex</text>
<rect x="325" y="150" width="60" height="25"/><rect x="395" y="150" width="60" height="25"/><rect x="465" y="150" width="60" height="25"/>
<line x1="35" y1="115" x2="525" y2="115" stroke-width="3"/>
<text x="250" y="108" fill="currentColor" stroke="none" font-size="11">shared mux bus</text>
<line x1="135" y1="115" x2="135" y2="150"/><line x1="65" y1="80" x2="65" y2="115"/><line x1="355" y1="80" x2="355" y2="115"/>
<line x1="355" y1="115" x2="355" y2="150"/>
<rect x="250" y="190" width="60" height="30"/><text x="256" y="209" fill="currentColor" stroke="none" font-size="10">controller</text>
<line x1="280" y1="190" x2="280" y2="115"/>
<line x1="280" y1="230" x2="280" y2="245"/><text x="290" y="244" fill="currentColor" stroke="none" font-size="10">to the chip's pads</text>
</svg>
<figcaption>Many projects share one die. The controller selects one project; the mux connects that project's ports to the real pads. Not to scale.</figcaption>
</figure>

Three consequences:

- **Only one project runs at a time.** The selected project's `ena` input is 1; every other
  project sees `ena` = 0 and has its outputs disconnected. A project may ignore `ena`, but it
  must not depend on being the only design powered.
- **Your design never touches a real pad directly.** TT owns the pad ring, the electrostatic
  protection, the level shifting and the mux. You get plain logic ports.
- **The clock and reset come from the shared logic** (driven by the demo board), so your
  design must work with whatever clock frequency the user chooses, up to what you declared.

## The fixed interface

Every TT project is a Verilog module whose name starts with `tt_um_` and that has exactly
these ports:

| Port | Width | Direction | Meaning |
|---|---|---|---|
| `ui_in` | 8 | in | Dedicated inputs |
| `uo_out` | 8 | out | Dedicated outputs |
| `uio_in` | 8 | in | Bidirectional pins, the value seen on the pad |
| `uio_out` | 8 | out | Bidirectional pins, the value to drive |
| `uio_oe` | 8 | out | Bidirectional pins, output enable (1 = drive `uio_out`, 0 = high impedance, input) |
| `ena` | 1 | in | 1 when this project is selected |
| `clk` | 1 | in | The clock |
| `rst_n` | 1 | in | Reset, active low (the `_n` suffix means active low) |

The bidirectional pins work like any **tri-state** pad: when `uio_oe[i]` is 0, the output
driver is switched off (high impedance, written **Z**), the pad floats or is driven by
something outside, and you read it on `uio_in[i]`. When `uio_oe[i]` is 1 the chip drives
`uio_out[i]` onto the pad, and `uio_in[i]` simply reads back your own value.

> **Note** Inside an ASIC there are no tri-state wires; `inout` ports and `assign x = oe ? d : 1'bz`
> belong only at the pad. Tiny Tapeout already split the pad into `in`, `out` and `oe` for you,
> which is why the template has three separate `uio_*` buses.

> **In PEX** `src/tt_um_shadow30812_pex.v` is the top module. The host link uses
> `ui_in[0]` SCK, `ui_in[1]` CS_N, `ui_in[2]` MOSI, and `uo_out[0]` MISO, `uo_out[1]` IRQ. The
> other 19 pins plus the 8 `uio` pins become protocol pins G0–G18 (G0–G7 bidirectional on
> `uio`, G8–G12 inputs on `ui_in[7:3]`, G13–G18 outputs on `uo_out[7:2]`). The engines see 24
> pin indices G0–G23; G19–G23 exist only internally (chapter 9).

## Tiles and area

A tile is the unit of area. The template's `info.yaml` lists the allowed shapes (1x1, 1x2,
2x2 and so on up to 8x4). The competition page gives about 202 × 155 µm of nominal area per
tile; a multi-tile project also gets the routing channels between tiles, so PEX's 8x4 area
comes out at **1724 × 711 µm** (1.23 mm²). Its rule of thumb: budget about **1000 logic
cells per tile**, so roughly 32,000 cells for 8x4. PEX uses 30,285 standard cells, close to
that limit, which is why chapters 6 and 8 are mostly about fitting.

Area is not only logic. It must also hold:

- the wiring between cells (chapter 6: **routing**), which needs free space;
- the **power grid** that delivers VDD and VSS to every cell (chapter 6);
- extra cells the tools add: clock buffers, timing-repair buffers, antenna diodes and
  filler (chapter 6).

A design that "fits" after synthesis (chapter 6) can still fail to route. The competition page
warns of exactly that, and PEX hit it (chapter 6, "PEX's layout history").

## The template repository

TT gives each project a GitHub **template repository**: a ready-made folder structure plus
GitHub Actions workflows (chapter 16) that run the whole ASIC flow in the cloud on every push.
You do not need any chip tools installed to get a layout; you need a GitHub account.

| Path | What it holds |
|---|---|
| `src/` | Your Verilog, plus `config.json` (settings for the layout flow) |
| `info.yaml` | Project metadata: title, author, top module, source list, clock, tiles, pinout |
| `docs/info.md` | The datasheet page TT publishes for your project |
| `test/` | A cocotb testbench (chapter 11) with a Makefile |
| `.github/workflows/` | `gds.yaml` (build the layout and check it), `test.yaml`, `docs.yaml`, `fpga.yaml` |

`info.yaml` is the contract between you and TT. The flow reads `top_module` and
`source_files` from it to know what to build, `tiles` to know the area, and `clock_hz` to
know the target frequency. The `pinout:` section feeds the published datasheet.

> **In PEX** `info.yaml` sets `tiles: "8x4"`, `clock_hz: 37000000` (37 MHz) and
> `top_module: "tt_um_shadow30812_pex"`, and lists 12 source files including `sram_bb.v` (the
> SRAM black box, chapter 8). PEX keeps the template's workflows and adds its own
> (`.github/workflows/pex.yaml`) for the model and lockstep tests (chapter 16).

> **Pitfall** Any file in `src/` that is not listed in `info.yaml` is silently not built. A new
> module that works in your local simulation can be missing from the layout. Keep the list
> and `test/Makefile`'s `PROJECT_SOURCES` in step.

## The flow TT runs for you

The `gds` workflow runs **LibreLane** (an open-source RTL-to-layout flow, chapter 6) on your
Verilog with the IHP PDK (chapter 1). It then runs TT's **precheck** (chapter 7): design-rule
checks, a check that the layout is exactly the size of your tiles, that the pins are where TT
expects, and that your top-level ports match the fixed interface. Finally it runs your cocotb
test against the **gate-level netlist** (chapter 11): the actual cells the layout contains,
not your RTL. All three must pass for the build to be green.

The outputs (the **GDS** layout file, timing reports, a rendered picture) are stored as
workflow **artifacts** you can download (chapter 16).

## The demo board

TT chips arrive soldered on a **demo board**. The board carries a microcontroller (an
**RP2350**, running MicroPython) that powers the chip, generates its clock, selects your project
through the controller, drives `rst_n`, and can read and write your `ui_in`, `uo_out` and
`uio` pins. It also has headers (PMOD connectors) so you can wire real devices to your pins.

> **In PEX** PEX needs that microcontroller as its **host**: after reset nothing runs until
> the host loads programs over SPI (chapter 9). `sw/host/pex_host.py` is the host driver and
> `sw/host/board_tt.py` the demo-board glue; `docs/bringup.md` is the plan for the first
> power-up.

## The competition

PEX was built for a Jane Street competition announced in September 2026: design an
open-source, general-purpose **protocol emulator** ASIC, a small processor that can bit-bang
protocols with exact timing and learn new protocols after fabrication. The rules relevant to
this book:

| Rule | Consequence for PEX |
|---|---|
| IHP SG13CMOS5L 130 nm, via the TT IHP template | The PDK, cells and SRAM of chapters 1 and 8 |
| At most 8x4 tiles | About 32,000 cells; four engines did not fit (chapter 6) |
| Start with UART, SPI, I2C; stretch goals USB low speed and 10 Mbit Ethernet | Chapters 14 and 15 |
| Reprogrammable for new protocols after fabrication | Programs loaded by the host (chapter 9); a frozen-hardware case study |
| Open source | Public GitHub repository |
| Interest in verification: formal, constrained random, AI-assisted | Chapters 10 to 13 |
| Deadline 18 January 2027; about four designs taped out on the March 2027 shuttle | Snapshots of every green layout (chapter 16) |

The page also points at two existing designs for inspiration: the **PIO** state machines of
the Raspberry Pi RP2040 and the **PRU** cores of TI's Sitara processors. PEX's engines follow
the PIO model closely (chapter 9).

## Summary

- Masks are expensive, so shuttles share them; Tiny Tapeout shares one die between hundreds of
  projects, with a mux that connects one at a time to the real pads.
- Every TT project has the same ports: 8 in, 8 out, 8 bidirectional (in/out/oe), `ena`, `clk`,
  `rst_n`.
- Area is in tiles; budget about 1000 cells per tile, and remember that routing, power and
  inserted cells need room too.
- The template repository's GitHub workflow runs the whole flow, the precheck and a
  gate-level test on every push.
- The chip arrives on a demo board whose RP2350 microcontroller acts as PEX's host.

Next: [Writing RTL for a chip](03_rtl.md).
