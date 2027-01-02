# Repository tree

[v1.14](docs/v1.14.md) includes [Pebble](pebble/README.md) and [Reedlink](reed/README.md) with their packets, graders and first submissions. [The concurrency comparison](duel/README.md), [pulse translator](fpga/translate/README.md), [rate survey](rates/README.md) and [certificate mutation test](wire/upsets.py) have separate evidence. Start with `make echo-challenge`.

[v1.13](docs/v1.13.md) adds a wire compiler, standalone binary certificates, three Lean lemmas and a public draw. Run `make wire-challenge` for the quick replay.

See the [v1.11 map](docs/v1.11.md) for the experiment report, evidence and reproduction commands. The compiler search lives in `sw/partition/search.py` and its independent checker in `tools/placement/`.

[Five-minute guide](docs/five-minutes.md) and [offline replay](tools/replay_board.py) cover the physical records, including [variable-address I²C](fpga/i2c/random/README.md).

[formal/lean](formal/lean/README.md) contains the RTL extractor, Lean properties and two negative controls.

[External SPI](fpga/spi/README.md) includes the fixed ID reader, FPGA wrapper, Pi observer and decoder. [Human trial](tools/human/README.md) describes the participant packet and grading procedure.

[The v1.8 evidence guide](docs/after-v17.md) links the seven added replay cases. [fpga/live](fpga/live/README.md) contains the UART loader and both physical sessions. [tools/fresh](tools/fresh/README.md) records the independent AI implementation. [tools/frozen](tools/frozen) contains the mutation records and classification.

[fpga/i2c](fpga/i2c/README.md) includes the two-wire Acorn target, the Raspberry Pi controller and its recorded SDA samples.

[fpga/serial](fpga/serial/README.md) contains the direct LIN and DMX512 transmitter, Pi probe and offline checker.

[fpga/acorn](fpga/acorn/README.md) contains the Acorn harness, builds and physical UART captures. [Recovery](docs/recovery.md) covers the USB and Ethernet benches. The RTL comparison lives in `tools/autonomy/rtl_equiv.py`.

The 48 MHz flow adds `librelane_plugin_drive.py`, `size_long_nor.tcl` and `pad_readback.tcl`.
[Timing records](tools/timing/campaign.md) include the run ledger and [protocol checks](tools/timing/protocol-clocks.md).
`test/test_usb_target.py` covers low-speed deadlines, `test/test_usb_fs_*.py` full-speed exchanges,
and `test/test_manchester*.py` clock selection. The archived netlist workflow runs the
Ethernet and extra pin benches in `sw/bench/rtl_*.py` with `sw/host/pex_eth.py` and the new firmware.

Source, tests, tools and exhibits, grouped by folder. Start from [README.md](README.md);
the short write-up is [docs/summary.md](docs/summary.md).

```
pex/
├── README.md                     overview, the PIO comparison, where to look, how to run the tests
├── TREE.md                       this file
├── AGENTS.md                     documentation and style rules for work on PEX
├── LICENSE                       Apache-2.0
├── info.yaml                     Tiny Tapeout project description: title, pinout, 8x4 tiles, clock
├── env.sh                        activates the Python env and adds the formal tools; . ./env.sh in every shell
├── librelane_plugin_sram_pdn.py  LibreLane plugin: power stripes over the SRAM macros
├── odb_stripes.py                the OpenROAD step that plugin runs (from Ken Pettit's PRISM entry)
│
├── src/                          the chip (Verilog 2005)
│   ├── tt_um_shadow30812_pex.v   top level: host bridge, two engines, pin subsystem
│   ├── pex_engine.v              one engine: issue, delay, side-set, shift registers, timer, ALU
│   ├── pex_imem.v                64-word program memory: SRAM macro or flip-flops
│   ├── pex_fifo.v                4-word TX/RX FIFOs
│   ├── pex_clkdiv.v              fractional clock divider (16.8)
│   ├── pex_crc.v                 serial CRC unit (engine 0)
│   ├── pex_codec.v               line codec: NRZI, Manchester, bit stuffing, SYNC hunt (engine 1)
│   ├── pex_pins.v                pin ownership, open drain, synchronizers, glitch filters
│   ├── pex_host_spi.v            SPI bridge from the host
│   ├── pex_csr.v                 register file, generated from docs/regs.yaml
│   ├── pex_reset_sync.v          reset synchronizer
│   ├── sram_bb.v                 black-box declaration of the IHP SRAM macro for synthesis
│   ├── config.json               LibreLane configuration of the submitted build
│   └── pdn_cfg.tcl               power grid script without the per-macro grid
│
├── macro/RM_IHPSG13_1P_64x16_c2/ IHP's 64x16 SRAM macro: GDS, LEF, timing libraries
├── configs/                      other LibreLane configs: flip-flop memory, SRAM without the codec
│
├── docs/                         specification and records
│   ├── summary.md                the design in four pages
│   ├── writeup.md                the full design story, with a waveform per protocol
│   ├── isa.md                    instruction set and timing (the spec everything is checked against)
│   ├── regs.yaml, regs.md        register map (source and generated page)
│   ├── spec_questions.md         39 places where the spec had to choose
│   ├── case_study.md             NEC infrared added after the freeze
│   ├── verification.md           how it was checked, and what that found
│   ├── tests.md, model.md        the test suites; the golden model
│   ├── formal.md                 the formal proofs
│   ├── blocks.md, engine.md      the RTL block by block
│   ├── hardening.md, sram.md     the layout runs; the SRAM program memory
│   ├── codec.md                  the line codec
│   ├── bringup.md                plan for the first silicon
│   ├── setup.md                  tools and versions
│   ├── ai_use.md                 how AI was used
│   ├── info.md                   Tiny Tapeout datasheet page
│   └── figures/                  layout picture and protocol waveforms
│
├── sw/                           software around the chip
│   ├── README.md                 the firmware list and how to add a protocol
│   ├── pexasm/                   assembler: .pex -> program words, register settings, timing listing
│   ├── pexsim/                   golden model, cycle exact, written from docs/ only
│   ├── firmware/                 *.pex programs. Selected examples include .hex and _config.py outputs
│   ├── host/                     host drivers: pex_host.py (RP2350 or PC), board_tt.py (demo
│   │                             board), pex_jtag.py (JTAG scans)
│   ├── regs/                     gen.py (regs.yaml -> pex_csr.v, regs.md, pex_regs.py)
│   ├── tools/figures.py          draws the waveforms in docs/figures
│   ├── bench/                    USB reference host and model cable shared by tests and playground
│   └── tests/                    616 software tests: test_*.py, and *_ref.py reference models
│                                 written from each protocol's standard
│
├── test/                         tests of the RTL and the gate-level netlist (cocotb)
│   ├── Makefile, tb.v            `make -C test` (options SRAM=yes CODEC1=yes GATES=yes)
│   ├── test.py                   chip-level protocol tests
│   ├── test_pairs.py             both ends of a bus on one chip, bridges, arbitration
│   ├── test_spi_modes.py         both SPI roles in modes 0–3 against independent bus models
│   ├── test_uart_spi_bridge.py   UART-to-SPI bridge in modes 1–3 with host traffic counted
│   ├── test_usb_turnaround.py    USB reply deadlines on submitted RTL
│   ├── chip_timing.py            clock period and divider calculations for chip benches
│   ├── test_host.py              host bridge errors
│   ├── test_reset.py             reset and reload
│   ├── pexhost.py, spi_host.py   host driver and SPI bus model used by the tests
│   ├── unit/                     unit tests of single blocks
│   ├── lockstep/                 RTL against the golden model every cycle (random and directed)
│   ├── mutation/                 mutation testing script and results
│   ├── coverage/                 Verilator coverage summary
│   └── ip/ihp_sram/              IHP's behavioural SRAM model for simulation
│
├── formal/                       SymbiYosys proofs: *.sby with check_*.sv, run.sh runs six block checks, with separate CRC and retirement jobs
├── playground/                   the golden model in the browser (Pyodide); build.sh, driver.py
├── tour/                         the die tour page (three.js), see tour/README.md; tools/ export its data
│
├── signal-detective/             five mystery captures, answers and capture exporter
├── after-the-freeze/             interactive NEC case study, die geometry and timing experiments
├── two-engines-one-bridge/       byte-by-byte UART-to-SPI replay and capture exporter
├── tapeout-assets/               shared styles, local fonts, waveform renderer and offline builder
├── Signal Detective.html         standalone game with embedded captures, scripts and fonts
├── Two Engines, One Bridge.html  standalone bridge replay
│
├── .github/workflows/
│   ├── gds.yaml                  hardening, precheck, gate-level tests, layout viewer
│   ├── test.yaml                 chip tests on the RTL
│   ├── pex.yaml                  lint, unit and model tests, lockstep, SRAM and codec chip tests, formal
│   ├── docs.yaml                 Tiny Tapeout datasheet build
│   ├── pages.yaml                playground, die tour, three exhibits and layout viewer on GitHub Pages
│   └── fpga.yaml                 FPGA bitstream (from the Tiny Tapeout template)
├── .devcontainer/                container setup from the Tiny Tapeout template
└── .vscode/                      editor settings
```
