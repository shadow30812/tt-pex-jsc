# Changing I²C addresses on a frozen FPGA image

The Pi on [Sycamore](https://welland.fpgas.online/fpgas/pi-sw2-p43.html) loaded the existing [61-word target](../../../sw/firmware/i2c_target.pex) through the [live UART adapter](../../live/README.md). All eight target addresses used the same bitstream, SHA-256 `0243e77e78b082ded5cd0b95f263d0a515ff82e3679c3599623e789277c0ef57`. This is the same image used for the five earlier live loads. Only the program and register transactions changed.

## Procedure

The [seeded plan](plan.json) uses seed 0x50455819. Each load selects one seven-bit address. Before each transfer the Pi sends a different address and expects a NACK. The very next request uses the correct address without resetting the engine. Each group uses lengths one through four in shuffled order, two repeated STARTs and two STOP/START pairs.

The Pi acts as both the external open-drain controller and the application host. At the read address it releases SCL and samples it low with the TX FIFO empty. Over UART it reads the RX words, checks the data and samples SCL low again. It supplies the bytes XOR 0xA5, checks that SCL has risen, then clocks the reply. The target firmware handles addressing, ACKs, stretching and shifting. The Pi computes the application response.

The records include every data and ACK sample, FIFO bytes and the observed service window. This window includes host work after the first reply byte might already have released SCL. It is not an exact stretch duration. The controller recorded the samples itself. START and STOP edges were not probed separately.

## Lab state and attempts

The idle check found no attached clients on Sycamore and no PCIe endpoint. One authorized [lab reset](evidence/reset.log) on 29 December cleared volatile state and temporary files. The lab reported a successful boot at 05:57:44 UTC. The [preflight](evidence/preflight.log) confirmed the stock PCIe ID, GPIO pull-ups and no active clients. All subsequent loads used volatile JTAG, with no further lab reset or flash writes. The loader's zero-length command resets PEX internally between addresses.

1. [First attempt](evidence/attempt1/results.jsonl), 5802672. The FIFO had 7D 86 5D. The controller saw D8 23 F1 instead of D8 23 F8.
2. [Second attempt](evidence/attempt2/results.jsonl), 00abb2a. The controller avoided redundant GPIO writes and sampled twice during each high phase. The earlier request passed, but a later write saw an unexpected SDA level.
3. [Filtered trial](evidence/attempt3/results.jsonl), 8ca1761. PIN_FILT0 = 0x000F qualifies both inputs for seven samples. CLKDIV_INT = 50 gives E0 a 1 MHz tick on the 50 MHz FPGA. All 32 wrong addresses were rejected. All 32 following exchanges succeeded, transferring 80 bytes each way. Service windows ranged from 8.142 to 23.820 ms.

4. [Independent reload](evidence/repeat/results.jsonl) of the same image and seed. All 64 checks passed again. The service window ranged from 8.166 to 24.596 ms. The repeat adds no distinct test cases.

The two settings changed together, so the experiment cannot isolate their effects or identify the original fault. The plan exercises one address at a time and stops at the four-word FIFO capacity. It does not establish a maximum bus rate or recovery after arbitrary bus faults.

## Replay

From the checkout root use Python 3.10 or newer. Icarus is needed only for the final command. The simulation uses accelerated UART timing. It checks the same transactions without reproducing physical rise times.

```sh
python3 fpga/i2c/random/generate.py | cmp - fpga/i2c/random/plan.json
python3 fpga/i2c/random/check.py fpga/i2c/random/evidence/attempt3/results.jsonl
python3 fpga/i2c/random/check.py fpga/i2c/random/evidence/repeat/results.jsonl
python3 fpga/i2c/random/simulate.py
```

The board run used [the live loader script](../../live/run-board.sh) with this folder's probe.py, check.py and plan.json, plus the separately archived live pex47.bit. Verify all five files against inputs.sha256 before use. Follow the lab's idle checks and PCIe procedure. Each attempt directory includes the raw results and restoration record.
