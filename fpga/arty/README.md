# Linux to PEX over an Ethernet cable

On 31 December 2026, Pi 7 at the Chicago lab sent 40 diagnostic frames
over its dedicated USB Ethernet adapter. The Arty A7-35T returned all
32 expected replies. Four wrong addresses and four wrong EtherTypes
produced no reply during the 180 ms receive windows. Each rejection
preceded a successful exchange. The [interface counters](evidence/board.log)
recorded 40 transmissions, 32 receptions and zero RX errors. The
[Linux records](evidence/results.jsonl) include every request and reply.

## Where each operation runs

The Linux peer chooses a two-byte token and a payload for each request.
The destination is 02:00:01:00:00:00 and the request type is 88B5.
Seven sizes span 60 to 1,514 bytes before FCS. The independent Linux
NIC and the board PHY handle the cable. The [FPGA adapter](media.v)
buffers one frame, restores the standard preamble after MII reception
and presents Manchester samples to G3 at two PEX clocks per half bit.
It converts the Manchester output on G0 back to MII nibbles. Its
one-frame buffer and idle gap require spaced requests.

The [same firmware as the M6 diagnostic](../../sw/host/pex_eth_variable.py)
runs on the original engines at 40 MHz. It checks the address, length,
type and CRC, swaps the addresses, echoes the token, zero-fills the
remaining payload and generates a fresh FCS. The reply type is 88B6.
The boot ROM stops after loading the two programs. The wrapper initializes
the PHY and handles framing and rate conversion. It has no response table.

Linux normally strips FCS. The [checker](check.py) compares every returned
byte visible to Linux. A separate [RTL test](bench.v) injects a corrupt
FCS, then compares all 144 nibbles of a valid reply including preamble
and FCS. This experiment tests a private Layer 2 exchange. It does not
test ICMP, sustained throughput or a direct twisted-pair ASIC interface.

## Replay

```sh
python3 fpga/arty/check.py fpga/arty/evidence/results.jsonl
PYTHONPATH=sw python3 fpga/arty/boot.py | cmp - fpga/arty/boot.hex
bash fpga/arty/simulate.sh
(cd fpga/arty && sha256sum -c evidence/inputs.sha256 --ignore-missing)
(cd fpga/arty/evidence && sha256sum -c inputs.sha256 --ignore-missing)
root=$PWD
(cd "$(mktemp -d)" && vivado -mode batch -source "$root/fpga/arty/build.tcl")
```

The build uses the f9d1f80 ASIC RTL with FPGA RAMs. Pin assignments
follow [Digilent's Arty A7-35 constraints](https://github.com/Digilent/digilent-xdc/blob/master/Arty-A7-35-Master.xdc).
Vivado rejected a loop in the first XDC and blocked bit generation.
Explicit assignments passed bit generation. The constrained paths show
+7.540 ns setup and +0.048 ns hold. RX, TX and system clocks are
asynchronous. Timing reports do not prove CDC correctness. The DRC
warning on MDIO reflects the write-only configuration sequence.

The [session script](run.sh) is specific to an authorized idle Pi 7.
It isolates eth-fpga in a temporary namespace, leaves the uplink alone,
waits for carrier, then restores the lab counter image and adapter.
The hostname warnings came from sudo on the Pi. Both volatile JTAG
loads completed. No flash programming was used.
