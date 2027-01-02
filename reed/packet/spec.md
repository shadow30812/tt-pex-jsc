# Reedlink

One invocation processes one message. At entry the transmit FIFO holds a 16-bit length (1, 2 or 3) followed by that many 16-bit words, each in the range 0–255. The receive FIFO has room for one word. All timing below counts engine cycles from entry (cycle 0). Pin levels are observed after each cycle.

The sender drives FRAME, CLK and DATA, all initially low. The peer drives GRANT. Leave all outputs low for at least 8 cycles. Raise FRAME by cycle 128 and keep it high until the transaction ends. With DATA low, generate one arbitration pulse on CLK. Its rising edge must occur 4–128 cycles after FRAME rises. Sample GRANT on this rising edge. The peer holds GRANT stable from FRAME rising through the arbitration falling edge. Ignore GRANT at all other times.

- Low denies the request. Keep DATA low, issue no more pulses and return status 0x0000. Do not retry.
- High grants the request. Send the payload in FIFO order, omitting the length. Before each original byte equal to 0x7D or 0x7E, insert one 0x7D. Send the original byte unchanged. Inserted bytes are never escaped. Return status 0x0001.

Each transmitted byte takes exactly eight CLK rising edges, most significant bit first. The arbitration pulse carries no bit. There are no other wire fields. DATA may change only while CLK is low, including on a falling edge, and must be stable for at least two cycles before each rising edge and throughout CLK high.

Every CLK high lasts 2–64 cycles. Between pulses CLK stays low for 2–64 cycles within a byte or 2–256 cycles after arbitration and between bytes. Lower FRAME 2–128 cycles after the last falling edge, with CLK and DATA low. Keep all outputs low thereafter.

In either outcome consume exactly the length and all its payload words, write exactly one status word to the receive FIFO after FRAME falls, and finish by cycle 8192. Do not consume any subsequent message.
