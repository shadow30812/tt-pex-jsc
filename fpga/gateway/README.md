# From a Pi to a flash chip through PEX

On 29 December 2026 a Raspberry Pi on Welland Sycamore read the Acorn
CLE-215+ configuration flash ID **01 02 19** through PEX. The Pi used
Linux GPIO from Python as an I²C controller. PEX generated the SPI clocks
and sampled the flash. The FPGA boot sequencer stopped after configuration.
The Pi supplied an index, never the reply.

## Follow one byte

1. The controller addresses 0x52 for writing and sends 2. E0 passes the
   selector to E1. The last complete selector wins.
2. A repeated START or STOP followed by START addresses 0x52 for reading.
   E0 holds SCL low, sends a 16-bit FFFF request through the chain and
   blocks on its own TX FIFO. A byte write cannot forge that request.
3. E1 selects the flash and transmits the fixed JEDEC identification
   opcode 0x9F. It clocks in three bytes, retaining the third. For selectors
   0 and 1 it stops after the first and second byte respectively.
4. E1 releases chip select and pushes the selected byte in bits 15 through
   8 of E0's TX FIFO. E0 releases SCL and shifts out 0x19. The controller
   NACKs and issues STOP. E1 invalidates the selector after each reply.

With no selector or an index above 2 the response is FF. No SPI operation
is required. FF can also be a real data byte, so this interface provides
no separate error flag. A write without a following read leaves a selector,
never a queued reply. A new selection replaces it. Mid-bit aborts, arbitrary
flash addresses and electrical I²C compliance remain untested.

## What was measured

The [Pi log](evidence/results.jsonl) contains one rejected address and 32
reads. The first eight check missing, overwritten, consumed and invalid
selectors as well as each ID byte. The other 24 use a seeded order. The Pi
observed clock stretching on all 23 valid reads. Nine invalid or missing
selections returned FF. The software observed holds of 0.636 to 1.456 ms.
Linux scheduling affects those intervals. They are unsuitable for measuring
pad timing. The [checker](check.py) decodes the sampled ACK and data bits
and checks subsequent reads against the first three valid bytes.

The Pi observed SDA and SCL. It had no probes on the four SPI wires.
The [simulation](bench.v) varies the flash contents and checks the opcode,
clock counts, return data and absence of management traffic. The board
uses open-drain SDA on H5 (GPIO4) and SCL on J5 (GPIO3). The separate
[UART experiment](../spi/README.md) used those pins as mirrors instead.

## Reproduce without a board

Run from the repository root with Python and Icarus Verilog installed.

```sh
python3 fpga/gateway/check.py fpga/gateway/evidence/results.jsonl
PYTHONPATH=sw python3 fpga/gateway/boot.py | cmp - fpga/gateway/boot.hex
bash fpga/gateway/simulate.sh
(cd fpga/gateway && sha256sum -c evidence/inputs.sha256 --ignore-missing)
(cd fpga/gateway/evidence && sha256sum -c inputs.sha256 --ignore-missing)
```

The physical image used source e86a591. The [compiler](../../docs/partition.md)
regenerates the 284 boot records byte for byte. The boot ROM selects
dividers 50 and 500 at 50 MHz, qualifies both I²C inputs and transfers
pin ownership after the lines are released. The two instruction memories
use separate FPGA RAMs. Vivado 2026.1 targeted xc7a200tfbg484-3.
[Timing](evidence/timing.rpt) reports +7.091 ns setup and +0.080 ns hold.
The XDC excludes asynchronous board paths. See [routing](evidence/route.rpt),
[resources](evidence/resources.rpt), [DRC](evidence/drc.rpt) and the
[bitstream digest](evidence/inputs.sha256).

```sh
root=$PWD
work=$(mktemp -d)
(cd "$work" && vivado -mode batch -source "$root/fpga/gateway/build.tcl")
```

The [board transcript](evidence/board.log) records the idle check, PCIe
detachment, volatile JTAG load and restoration of the stock PCIe image.
The test never enables writes or accepts a flash command from the controller.
The [lab script](run-board.sh) is specific to Sycamore and its wiring.
Use only with authorization and exclusive access to an idle board.
