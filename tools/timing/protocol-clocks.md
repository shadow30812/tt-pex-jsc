# Protocol clock tests

Use 50 MHz to test 10 Mbit/s Manchester and 48 MHz to test USB full-speed line coding. These are RTL experiments. The verified 46 MHz physical build can also run the 40 MHz Manchester fixture.

| Clock | Manchester TX divider | Nominal RX source | Correct 64-bit receives |
|---|---|---|---|
| 40 MHz | 64/16 | 10 Mbit/s | 16/16 |
| 48 MHz target, 20.832 ns | 77/16 | 10 Mbit/s | 0/16 with matching divider, 16/16 with RX set to 64/16 |
| 50 MHz | 80/16 | 10 Mbit/s | 16/16 |

Each test preloads four words, checks the TX levels against the programmed divider and then receives an independent 100 ns bit stream. The 16 start phases span one chip clock. At 50 MHz the bit lasts 100 ns. The middle transition falls on the third clock, giving 60 ns and 40 ns halves. At 40 MHz each half lasts 50 ns. At exactly 48 MHz the nearest divider gives about 9.974 Mbit/s. Its TX pattern passed the divider check, but its average rate differs from 10 Mbit/s.

The Manchester receiver qualifies edges using the previous accumulator value. Four clocks after the preceding accepted edge that value is 48. A divider of 77 sets the threshold to 57, so a four-clock interval is missed. Setting the receive divider to 64 sets the threshold to 48. This experiment reconfigures the codec between TX and RX. It does not validate a live direction change.

For USB the 20.832 ns RTL test transmitted 80 C3 FF 7E with EOP and received C3 FF 7E after SYNC. This exercises polarity, stuffing and line coding. Full-speed enumeration, transaction deadlines, continuous FIFO servicing, clock tolerance and electrical compliance remain unverified. The USB low-speed device tests exercise different firmware timing.

Run from this evidence worktree. The second command reproduces the receive failure.

```sh
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20 COCOTB_TEST_MODULES=test_manchester_phase
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20.832 COCOTB_TEST_MODULES=test_manchester_phase
PEX_MANCHESTER_RX_DIV=64 make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20.832 COCOTB_TEST_MODULES=test_manchester_phase
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=25 COCOTB_TEST_MODULES=test_manchester_phase
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20.832 COCOTB_TEST_MODULES=test_usb_fs_line
```
