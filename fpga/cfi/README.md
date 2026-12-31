# Reading the flash identification table through PEX

On 31 December 2026 the Raspberry Pi on Welland Sycamore requested 30
reads over I²C. The controller chose the starting offset and ended each read
with a NACK after 1 to 32 bytes. PEX returned 117 bytes from the read-only
ID-CFI table and seven error bytes. The Pi also tried a wrong device
address and saw a NACK. The [wire samples](evidence/results.jsonl) include
the first 32 bytes in order. Offsets 0 through 2 contain 01 02 19 and
offsets 16 through 18 spell QRY.

## Contract and partition

Write a byte to I²C address 0x52, then read with a repeated START or
a separate transaction. Each completed selector replaces the previous
one. The pointer increments after a valid byte. Missing, exhausted and
out-of-range pointers return FF until a new write. FF can also be data.
No address, count or payload supplied by Linux can change the SPI opcode.

E0 holds SCL low while E1 issues 9F and clocks through the requested
byte, starting from offset zero each time. This is a sequential index
into the manufacturer's identification and parameter space. There is
no array read, write, erase or OTP operation. Each returned byte costs
a separate SPI transaction. The controller must tolerate stretching.
The command is described in the [Infineon FL-S data sheet](https://www.infineon.com/assets/row/public/documents/10/49/infineon-s25fl128s-s25fl256s-128-mb-16-mb-256-mb-32-mb-fl-s-flash-spi-multi-io-3-v-datasheet-en.pdf).

| Placement | E0 words | E1 words | Conservative per-byte budget at 50 MHz |
|---|---:|---:|---:|
| Inline fragments | 71 | 0 | Does not fit |
| Align after FIFO pull | 63 | 29 | 121,050 clocks |
| Align before FIFO push, used on Sycamore | 62 | 32 | 121,300 clocks |

The [budget checker](../../tools/check_cfi.py) assembles 58 I²C words
after removing the handoff and 13 SPI clocking words. Their sum omits
register saves and pin changes. It describes these fragments only.
It cannot rule out a smaller single-engine rewrite.

The compiler fixes the two bus roles and searches where to align the byte.
At the [125,000-clock deadline](../../sw/partition/examples/cfi.json)
both placements fit. Minimizing the larger program selects 62/32.
A budget of 121,050 clocks forces 63/29. The bound allows 35 reader ticks
per byte, 80 fixed ticks and the placement-specific shift. E0 gets 20
ticks plus one if it shifts. Assume empty queues, one selector and one
request token, a running clock and no competing host. The bound ends
at clock release and excludes time the controller spends clocking data.

## What the Pi observed

The [checker](check.py) independently decodes SDA samples and ACKs.
It compares subsequent reads against the first complete table, including
a read across the boundary and a valid read after an invalid selector.
The Pi measured I²C only. The [simulation](bench.v) uses synthetic
data, counts selects, checks every opcode and observes management SPI.
The FPGA uses the same ASIC sources as f9d1f80 with separate FPGA RAMs.
Vivado reported +6.549 ns setup and +0.118 ns hold for the constrained
FPGA paths. Asynchronous pins are excluded.

The first preflight stopped before detaching PCIe because the released
GPIOs were inputs without internal pulls. The [successful run](evidence/board.log)
checked those inputs high, used open drain and restored their initial state.
The stock PCIe device returned after volatile JTAG programming. No flash
contents changed.

## Replay from the repository root

```sh
python3 fpga/cfi/check.py fpga/cfi/evidence/results.jsonl
PYTHONPATH=sw python3 tools/check_cfi.py | cmp - fpga/cfi/evidence/placements.json
PYTHONPATH=sw python3 fpga/cfi/boot.py | cmp - fpga/cfi/boot.hex
bash fpga/cfi/simulate.sh
(cd fpga/cfi && sha256sum -c evidence/inputs.sha256 --ignore-missing)
(cd fpga/cfi/evidence && sha256sum -c inputs.sha256 --ignore-missing)
root=$PWD
(cd "$(mktemp -d)" && vivado -mode batch -source "$root/fpga/cfi/build.tcl")
```

The [alternate placement](evidence/alternate.log) passed the same eight
transactions with a 121,050-clock deadline. The [functional M6 replay](evidence/gates.log)
used the default placement and the same peer as the FPGA simulation.
Run `bash fpga/cfi/gates.sh /absolute/path/to/tt_um_shadow30812_pex.v /absolute/path/to/models`
with the submitted M6 netlist and the directory containing udp.v and stdcell.v.
The script checks the netlist SHA-256 before compiling. It applies no SDF.
