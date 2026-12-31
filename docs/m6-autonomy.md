# Five firmware experiments on M6

[Run 52800226370](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52800226370) at `ff65eec` passed all 99 cases on both
SRAM RTL and M6 functional gates. Each pair of JSON captures matched byte
for byte. All eight local captures below also matched their CI counterparts.
The [CI manifest](evidence/m6-autonomy/ci.json) lists both archive hashes
and the SHA-256 digest of each matching pair. These simulations use digital
cell models without SDF. They cover five extensions to existing protocols.

## Earlier 96-case replay

[Run 52753027789](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52753027789)
at `4af2974` compared 96 pairs of capture files. Each SRAM RTL record
matched its M6 functional gate counterpart byte for byte. The workflow
checked the M6 netlist digest before simulation. The 96 include the
[previous 83 cases](autonomous-transactions.md) and the 13 additions below.
They extend the existing 51 protocol families.

| Experiment | Clock | Added records | What the simulated peer checked |
|---|---:|---:|---|
| [Field placement](#field-placement) | 50 MHz | 3 | Bit order, field deadlines, clock gaps and checksum |
| [Wide reads](#wide-reads) | 50 MHz | 1 | 17 requested bytes, of which 12 issued SPI reads |
| [CAN exchange](#can-exchange) | 50 MHz | 5 | Reception, reply, rejection, retry, passive suspension and bus-off |
| [USB control writes](#usb-control-writes) | 48 MHz | 3 | Address and configuration changes at addresses 1, 7 and 127 |
| [Ethernet diagnostic](#ethernet-diagnostic) | 40 MHz | 1 | 33 different peers, 22 replies and 11 silent rejections |

## Local follow-up on the same netlist

At [ff65eec](https://github.com/shadow30812/tt-pex-jsc/commit/ff65eec968e8ee661f643d425674ce2ed3c744c5),
all seven CAN exchange cases and the combined USB sequence matched
between local SRAM RTL and M6 gates. Five CAN cases replace earlier
captures. Full FIFO, bus-off recovery and the combined USB sequence
add three cases. That gives 99 distinct names across the two runs.
The consolidated run above repeated all 99 on one revision.

The [manifest](evidence/m6-autonomy/manifest.json) lists the netlist,
cell models and both hashes for each pair. The archive stores one copy
of each identical JSON file. The XML reports retain the test results
with checkout paths shortened to repository paths.

| Suite | SRAM RTL | Functional gates | Sample capture |
|---|---|---|---|
| CAN | [7 tests](evidence/m6-autonomy/rtl-can_exchange.xml) | [7 tests](evidence/m6-autonomy/gate-can_exchange.xml) | [Recovery](evidence/m6-autonomy/exchange-recover.json) |
| USB | [1 test](evidence/m6-autonomy/rtl-usb_sequence.xml) | [1 test](evidence/m6-autonomy/gate-usb_sequence.xml) | [Three requests](evidence/m6-autonomy/usb-sequence.json) |

The benches monitor management chip select after setup. The gateway's
peripheral SPI bus remains active. Simulated peers provide the requests,
faults and acknowledgements. The tests use digital cell models without
SDF. The [physical gateway](../fpga/gateway/README.md) read the three
JEDEC identification bytes on Sycamore. No physical memory read was attempted.

## Field placement

The [compiler](../sw/partition/fields.py) accepts one to ten ordered
fields of 1 to 16 bits each. A field supplies either a constant `value`
or `input: true`. Preload one E0 TX word per input, in order, up to four.
The low bits of each word go out most significant bit first. The optional
CRC covers those exact bits, including fields that straddle byte boundaries.

The compiler tries every assignment of literal fields to E0 or E1.
E0 supplies live fields and the optional CRC. E1 drives mode 0 clock,
chip select and data. For a literal on E1, E0 still feeds the CRC if
enabled. The objective minimizes the larger assembled program, then total
words, then completion time. The report lists the chosen engine for each
field, rejected placements and the peak number of queued words.

The origin is the rising trigger on G8 after both engines reach WAIT.
`by` limits the final rising sample edge of one field. `max_edge_cycles`
limits the spacing between consecutive rising edges, including the checksum.
`deadline_cycles` limits chip-select release. The model adds two clocks to
the measured edge and release times. Programs have fixed loop counts and no
branch on input data. These bounds assume a preloaded FIFO, divider one and
no competing host. They do not cover a responder waiting on an external bus.

| Example | E0 / E1 words | Feasible / tried | Bound / observed clocks |
|---|---:|---:|---:|
| [Short](../sw/partition/examples/fields-short.json) | 12 / 17 | 2 / 4 | 69 / 67 |
| [Mixed](../sw/partition/examples/fields.json) | 38 / 41 | 16 / 16 | 283 / 281 |
| [Long](../sw/partition/examples/fields-long.json) | 53 / 55 | 63 / 64 | 468 / 466 |

Each example ran with zero, all-one and seeded random input words.
The [model sweep](../tools/check_fields.py) checked 6,720 transmitted bits
in 160 additional frames across all 16 field widths.

## Wide reads

The [wide example](../sw/partition/examples/wide.json) uses 64 E0 words
and 54 E1 words. Write two address bytes, high byte first, to I²C target
`0x52`. Send a repeated START and read one or more bytes. For each valid
request E1 issues SPI command `03`, the current 16-bit address and eight
data clocks. The selector advances across page boundaries. It stops after
`ffff`. A missing, incomplete, overlong or exhausted selector returns
`ff` without selecting the peripheral. A fresh write restarts selection.
On I²C, that error value is indistinguishable from a stored `ff`.

The [pin test](../sw/bench/rtl_partition.py) crossed `12ff` into `1300`,
read the last two addresses and checked recovery. The longest measured
SCL low interval was 7,703 clocks against a 10,600-clock bound at 250 kHz
maximum SCK. The test controller used 25 kHz I²C.

## CAN exchange

The [original station](https://github.com/shadow30812/tt-pex-jsc/blob/4af2974/sw/host/pex_can_exchange.py) checks standard data frames
with zero through eight data bytes. It acknowledges a valid request,
sends a fixed response in a reserved slot and listens again. The stuffed
response through its CRC must fit 48 bits. Identifier zero with byte
`01` fits exactly. Identifier 16 with byte `ee` needs 49 and is rejected.

The [peer](../sw/tests/can_exchange_ref.py) tests malformed requests,
missing acknowledgements and damaged delimiters. Sixteen counted transmit
errors raise the transmit error counter to 128. A passive sender waits
eight extra bits and stops adding eight for isolated missing ACKs. With
32 counted form errors the counter reaches 256 and the original station stays
silent until reset. It checks the ACK slot and both delimiters. It lacks
a receive error counter, general collision handling and automatic bus-off
recovery. The [arbitrating contender](autonomous-transactions.md#can-arbitration-and-retry)
is a separate program.

### Delivery and re-entry

In the [follow-up image](../sw/host/pex_can_exchange.py), one RX FIFO
word records the last request byte, or `ffff` for a frame without data.
The fifth undrained result is dropped. The [full FIFO case](../sw/bench/rtl_can_exchange.py)
sends eight requests and checks all eight replies before reading four
results. E0 reads just the low two bits of the status word. This prevents
a failed nonblocking FIFO write from contaminating the ACK samples.

E0 also waits for 70,404 consecutive recessive clocks after bus-off.
Any observed dominant level restarts the timer. The [recovery case](../sw/tests/can_exchange_ref.py)
begins with a saved transmit error count of seven. Repeated errors take
it to 263. A dominant bit splits two spans of 62,000 clocks. PEX stays
silent during a probe, waits through a further 73,000 idle clocks and
then responds again. The model checks that the old count clears on re-entry.
The guard requires uninterrupted quiet. It cannot accumulate separate
idle windows, and this firmware still has no receive error counter.

## USB control writes

The [EP0 pair](../sw/host/pex_usb_commit.py) uses 64 words on E0 and
63 on E1. It accepts SET_ADDRESS at zero and SET_CONFIGURATION(1) at the
chosen address. E0 keeps the request pending for a matching status IN retry.
E1 opens a 99-clock window when its transmitter releases the pair. It
forwards a one-byte ACK only during that window and disarms after processing
the next packet. The timer includes the received SYNC, PID and transition
into EOP.

At four clocks per bit, the model accepted ACK starting 26 clocks after
release and rejected it at 27. These points are 30 and 31 clocks after the
end of SE0 in that model. The [model tests](../sw/tests/test_usb_ack_window.py)
check both control writes on each firmware pair. The
[pin tests](../sw/bench/rtl_usb_commit.py) also check malformed packets,
late ACKs, another simulated device's handshakes, fresh retries and the
state pins. The updated SRAM RTL tests
measured 9 clocks for a SETUP ACK and 21 or 22 for the status response.
The archived captures above predate the ACK-window change.

The address is compiled into the program. The [descriptor responder](autonomous-transactions.md#usb-from-setup-through-status)
and the [Linux enumeration test](frozen-challenges.md#linux-as-usb-host)
have different service requirements. The Linux test still uses management
SPI. The control-write test alone does not demonstrate general enumeration.

### Three requests in one load

The [combined program](../sw/host/pex_usb_sequence.py) and its
[pin test](../sw/bench/rtl_usb_sequence.py) use a fixed sequence. At
address zero the device returns the first two descriptor bytes, `12 01`,
then completes SET_ADDRESS(30). At address 30 it accepts configuration
one. Each engine uses 64 words. The host withholds ACK, retries IN and
injects bad PIDs, lengths, addresses and CRCs. The updated SRAM RTL pin
test also rejects late ACKs. The longest response delay in that test is
25 clocks, or 6.25 bit times.

The matcher uses the transmitted CRC to classify the request and checks
the residue across the command tag and packet. Different request contents
can share a CRC. This specialized demonstration cannot safely dispatch
arbitrary control requests. It supplies neither a complete descriptor set
nor a replacement for the Linux enumeration path.

## Ethernet diagnostic

The [diagnostic image](../sw/host/pex_eth_variable.py) accepts untagged
frames of 64 through 1,518 bytes including FCS, addressed to
`02:00:01:00:00:00` with EtherType `88b5`. The reply goes to the sender,
uses EtherType `88b6`, echoes the first two payload bytes and fills the
remaining payload with zeros. It matches the request length and has a fresh FCS.

The [pin bench](../sw/bench/rtl_eth_variable.py) checked the Manchester
samples and measured 456 or 457 clocks before each valid reply. Rejected
traffic included runts, oversized frames, bad addresses, bad checksums
and truncated symbols. A good request followed every rejection.
The [model check](../tools/check_eth_variable.py) exercised 1,503 length
states and 39 FCS states. Only the 33 pin transactions ran in this gate
case. This simulation uses a fixed local address. A separate [Arty cable test](../fpga/arty/README.md) ran the same programs through an external PHY.
