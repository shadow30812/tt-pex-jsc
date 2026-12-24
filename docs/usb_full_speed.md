# USB full-speed control read at 48 MHz

This experiment uses the SRAM and single-codec design from 948fc43 unchanged.
Its worst extracted setup slack was +0.48546 ns, 14.54 ps short of the
campaign target. The test clock is 20.832 ns, or four clocks per USB bit.

Engine 1 runs `usb_fs_dev` on G2 (D+) and G3 (D−). It rearms the receiver
before decoding each token so DATA0 can follow SETUP after eight clocks.
Engine 0 runs `usb_fs_crc`, checks the length and CRC-16, and signals the
result through G19 and IRQ 4. Reserve G19 for this handshake. The SPI host
must drain speculative SETUP words even on rejection. A truncated packet
can leave a partial record. FIFO contents alone do not establish acceptance.

The test requests four descriptor bytes at address 0, endpoint 0. The device
ACKs SETUP, returns NAK until the SPI host queues DATA1 with its CRC, sends
the four bytes and ACKs a valid empty status packet. In RTL, ACK took 28
clocks and IN responses took 14 clocks from the end of SE0. The test also
checks rejected tokens, invalid data packets and a stuffed reply.

The host model uses synchronous bit timing. This demo lacks enumeration,
address assignment, general transfer state, automatic retransmission and
electrical validation. The four-word transmit FIFO limits preloaded replies
to four payload bytes. No physical USB host was tested.

Run from the repository root with the simulation environment active.

```sh
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20.832 COCOTB_TEST_MODULES=test_usb_fs_line,test_usb_fs_device
```
